from decimal import Decimal

from django.core.cache import cache
from django.core.validators import MinValueValidator
from django.db import models

from apps.core.texto import sin_tildes

CLAVE_CACHE = "mapi:glosario"


class TerminoGlosario(models.Model):
    """Abreviaturas que se ven en pantalla y su significado (RNF-16)."""

    abreviatura = models.CharField(max_length=30, unique=True,
                                   error_messages={"unique": "Esa abreviatura ya está en el glosario."})
    significado = models.CharField(max_length=200)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["abreviatura"]
        verbose_name = "término del glosario"
        verbose_name_plural = "glosario"

    def __str__(self):
        return f"{self.abreviatura}: {self.significado}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        cache.delete(CLAVE_CACHE)

    def datos_auditables(self):
        return {"abreviatura": self.abreviatura, "significado": self.significado}

    @classmethod
    def diccionario(cls):
        """{abreviatura en mayúsculas: significado}, guardado en memoria."""
        datos = cache.get(CLAVE_CACHE)
        if datos is None:
            datos = {t.abreviatura.upper(): t.significado for t in cls.objects.all()}
            cache.set(CLAVE_CACHE, datos, 600)
        return datos


class Marca(models.Model):
    """Marca general de Mapi (por ejemplo «MIMASKOT»), que agrupa varias marcas de ICON."""

    nombre = models.CharField(max_length=60, unique=True,
                              error_messages={"unique": "Ya existe esa marca."})

    class Meta:
        ordering = ["nombre"]
        verbose_name = "marca"
        verbose_name_plural = "marcas"

    def __str__(self):
        return self.nombre


class GrupoMarcaICON(models.Model):
    """La «Marca articulo» del stock de ICON (por ejemplo «120 - MIMASKOT GATOS»).
    Se asocia una sola vez a su marca general y los productos la heredan (RF-30)."""

    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=120)
    marca = models.ForeignKey(Marca, null=True, blank=True, on_delete=models.PROTECT, related_name="grupos_icon")

    class Meta:
        ordering = ["nombre"]
        verbose_name = "marca de ICON"
        verbose_name_plural = "marcas de ICON"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"


class OrigenDato(models.TextChoices):
    ICON = "icon", "Calculado del stock de ICON"
    NOMBRE = "nombre", "Leído del nombre"
    MANUAL = "manual", "Escrito a mano"
    GRUPO = "grupo", "Heredado de la marca de ICON"


class Producto(models.Model):
    """Producto de ICON. Se crea y actualiza solo desde los Excel (RF-11);
    en Mapi solo se editan marca, peso, factor, inactivo y notas (RF-12)."""

    # --- Datos que vienen de ICON ---
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=200)
    division = models.CharField("división", max_length=80, blank=True)
    familia = models.CharField(max_length=80, blank=True)
    grupo_icon = models.ForeignKey(GrupoMarcaICON, null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="productos", verbose_name="marca de ICON")

    # --- Datos propios de Mapi ---
    marca = models.ForeignKey(Marca, null=True, blank=True, on_delete=models.PROTECT, related_name="productos")
    marca_origen = models.CharField(max_length=10, choices=OrigenDato.choices, blank=True)
    peso_unitario_kg = models.DecimalField("peso por unidad (kg)", max_digits=10, decimal_places=4,
                                           null=True, blank=True, validators=[MinValueValidator(Decimal("0.0001"))])
    peso_origen = models.CharField(max_length=10, choices=OrigenDato.choices, blank=True)
    factor_caja = models.PositiveIntegerField("factor de empaque (unidades por caja)", null=True, blank=True,
                                              validators=[MinValueValidator(1)])
    factor_origen = models.CharField(max_length=10, choices=OrigenDato.choices, blank=True)
    factor_revisar = models.BooleanField("factor por revisar", default=True)
    inactivo_mapi = models.BooleanField("inactivo en Mapi", default=False)
    notas = models.TextField(blank=True, max_length=1000)

    # --- Control ---
    busqueda = models.CharField(max_length=400, blank=True, db_index=True, editable=False)
    creado = models.DateTimeField(auto_now_add=True)
    creado_en_carga = models.ForeignKey("cargas.Carga", null=True, blank=True, on_delete=models.PROTECT,
                                        related_name="productos_creados")
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "producto"
        verbose_name_plural = "productos"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"

    def save(self, *args, **kwargs):
        self.busqueda = sin_tildes(" ".join(filter(None, [
            self.codigo, self.nombre, self.marca.nombre if self.marca_id else "",
            self.grupo_icon.nombre if self.grupo_icon_id else "",
        ])))
        super().save(*args, **kwargs)

    # --- Cajas + picos (RF-28) ---
    def desglose(self, unidades):
        """(cajas, picos) para unas unidades, o None si el factor está por revisar."""
        if unidades is None or not self.factor_caja or self.factor_revisar:
            return None
        unidades = int(unidades)
        signo = -1 if unidades < 0 else 1
        cajas, picos = divmod(abs(unidades), self.factor_caja)
        return signo * cajas, signo * picos

    def datos_auditables(self):
        return {
            "marca": self.marca.nombre if self.marca_id else None,
            "peso por unidad (kg)": str(self.peso_unitario_kg) if self.peso_unitario_kg is not None else None,
            "factor de empaque": self.factor_caja,
            "factor por revisar": self.factor_revisar,
            "inactivo en Mapi": self.inactivo_mapi,
            "notas": self.notas,
        }
