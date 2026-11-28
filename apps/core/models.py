from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Configuracion(models.Model):
    """Ajustes del sistema que cambia el administrador (RF-35). Hay una sola fila."""

    tolerancia_precio_pct = models.DecimalField(
        "tolerancia de precios (%)", max_digits=5, decimal_places=2, default=Decimal("2.00"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("50"))],
        help_text="Diferencia aceptada entre el precio vendido y la lista Molitalia + IGV.",
    )
    precio_referencia = models.CharField(
        "precio de referencia para verificar ventas", max_length=10, default="sugerido",
        choices=[("sugerido", "Precio sugerido de la lista"), ("dim", "Precio DIM (lo que paga MAPI) + margen")],
        help_text="Por confirmar con la empresa. Con «Precio DIM + margen» se usa el margen de abajo.",
    )
    margen_sobre_dim_pct = models.DecimalField(
        "margen sobre el precio DIM (%)", max_digits=5, decimal_places=2, default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
        help_text="Solo se usa si el precio de referencia es «Precio DIM + margen».",
    )
    unidad_peso_excel = models.CharField(
        "unidad de la columna PESO del Excel para Ana", max_length=2, default="kg",
        choices=[("kg", "Kilos"), ("g", "Gramos")],
        help_text="Por confirmar con Ana. En pantalla el peso siempre se muestra en kilos.",
    )
    igv_pct = models.DecimalField(
        "IGV (%)", max_digits=5, decimal_places=2, default=Decimal("18.00"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("50"))],
    )
    dias_sin_movimiento = models.PositiveSmallIntegerField(
        "días para «sin movimiento»", default=60,
        validators=[MinValueValidator(1), MaxValueValidator(730)],
    )
    dias_pocos_inventario = models.PositiveSmallIntegerField(
        "días para «pocos días de inventario»", default=7,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
    )
    dias_sugerir_inactivo = models.PositiveSmallIntegerField(
        "días sin movimiento para sugerir «inactivo»", default=90,
        validators=[MinValueValidator(1), MaxValueValidator(730)],
    )
    carpeta_respaldos = models.CharField(
        "carpeta de respaldos", max_length=400, blank=True,
        help_text="Ruta completa, idealmente sincronizada con Drive o en un disco externo. "
                  "Vacío = carpeta «respaldos» dentro de la carpeta de datos (C:\\MapiControl\\datos).",
    )
    dias_conservar_respaldos = models.PositiveSmallIntegerField(
        "días que se conservan los respaldos", default=30,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
    )
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "configuración"
        verbose_name_plural = "configuración"

    def __str__(self):
        return "Configuración del sistema"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def actual(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def ruta_respaldos(self):
        from pathlib import Path

        return Path(self.carpeta_respaldos) if self.carpeta_respaldos.strip() else Path(settings.MAPI_CARPETA_RESPALDOS)

    def datos_auditables(self):
        datos = {}
        for campo in self._meta.fields:
            if campo.name in ("id", "actualizado"):
                continue
            valor = getattr(self, campo.name)
            datos[str(campo.verbose_name)] = str(valor) if isinstance(valor, Decimal) else valor
        return datos


class HojaPrecios(models.Model):
    """Cada hoja de las listas de Molitalia y si su precio ya incluye IGV (RF-35)."""

    nombre = models.CharField("hoja", max_length=60, unique=True)
    incluye_igv = models.BooleanField("la lista incluye IGV", default=True)
    usar = models.BooleanField("es la hoja que aplica a Mapi", default=False)

    class Meta:
        verbose_name = "hoja de precios"
        verbose_name_plural = "hojas de precios"
        ordering = ["-usar", "nombre"]

    def __str__(self):
        return self.nombre


class RegistroRespaldo(models.Model):
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    correcto = models.BooleanField(default=False)
    archivo = models.CharField(max_length=500, blank=True)
    tamano_bytes = models.BigIntegerField(default=0)
    mensaje = models.CharField(max_length=500, blank=True)
    manual = models.BooleanField(default=False)
    restauracion_probada = models.BooleanField(default=False)
    restauracion_probada_el = models.DateTimeField("restauración probada el", null=True, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "respaldo"
        verbose_name_plural = "respaldos"

    def __str__(self):
        return f"Respaldo {self.fecha:%d/%m/%Y %H:%M} {'OK' if self.correcto else 'FALLÓ'}"
