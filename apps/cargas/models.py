from django.conf import settings
from django.db import models


class EstadoCarga(models.TextChoices):
    BORRADOR = "borrador", "En vista previa (sin guardar)"
    VIGENTE = "vigente", "Vigente"
    REEMPLAZADA = "reemplazada", "Reemplazada por otra carga"
    ANULADA = "anulada", "Anulada"


def ruta_archivo(instancia, nombre):
    return f"cargas/{instancia.tipo}/{instancia.huella[:2]}/{instancia.huella}_{nombre}"


class Carga(models.Model):
    """Cada archivo subido (RF-33). Guarda quién, cuándo, qué periodo, la huella
    del archivo y el Excel original. Los datos de la carga nunca se borran: si se
    anula, la carga que reemplazó vuelve a estar vigente."""

    tipo = models.CharField(max_length=30, db_index=True)
    estado = models.CharField(max_length=15, choices=EstadoCarga.choices, default=EstadoCarga.BORRADOR,
                              db_index=True)
    archivo = models.FileField(upload_to=ruta_archivo, max_length=400)
    nombre_archivo = models.CharField(max_length=255)
    huella = models.CharField("huella (SHA-256)", max_length=64, db_index=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cargas")
    creada = models.DateTimeField(auto_now_add=True)
    confirmada = models.DateTimeField(null=True, blank=True)

    # Periodo de los datos (no la fecha de carga)
    periodo_desde = models.DateField(null=True, blank=True)
    periodo_hasta = models.DateField(null=True, blank=True)
    periodo_origen = models.CharField(max_length=120, blank=True)

    filas_leidas = models.PositiveIntegerField(default=0)
    filas_nuevas = models.PositiveIntegerField(default=0)
    filas_reemplazadas = models.PositiveIntegerField(default=0)
    filas_rechazadas = models.PositiveIntegerField(default=0)
    productos_nuevos = models.PositiveIntegerField(default=0)
    vista_previa = models.JSONField(default=dict, blank=True)
    avisos = models.JSONField(default=list, blank=True)

    reemplaza = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="reemplazada_por")

    motivo_anulacion = models.CharField(max_length=300, blank=True)
    anulada_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                    related_name="+")
    anulada = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-creada"]
        verbose_name = "carga"
        verbose_name_plural = "cargas"

    def __str__(self):
        return f"Carga {self.pk} · {self.nombre_tipo} · {self.nombre_archivo}"

    @property
    def definicion(self):
        from .tipos import TIPOS

        return TIPOS.get(self.tipo)

    @property
    def nombre_tipo(self):
        d = self.definicion
        return d.nombre if d else self.tipo

    @property
    def periodo_texto(self):
        if not self.periodo_desde:
            return "—"
        if self.periodo_hasta and self.periodo_hasta != self.periodo_desde:
            return f"{self.periodo_desde:%d/%m/%Y} al {self.periodo_hasta:%d/%m/%Y}"
        return f"{self.periodo_desde:%d/%m/%Y}"


class SinonimoColumna(models.Model):
    """Nombre alternativo de una columna, agregado por el administrador desde la
    pantalla cuando ICON o Molitalia renombran una columna (tarea 2.2)."""

    tipo = models.CharField(max_length=30)
    campo = models.CharField(max_length=40)
    nombre = models.CharField("nombre en el Excel", max_length=80)
    creado = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        verbose_name = "sinónimo de columna"
        verbose_name_plural = "diccionario de columnas"
        constraints = [models.UniqueConstraint(fields=["tipo", "nombre"], name="sinonimo_unico")]

    def __str__(self):
        return f"{self.nombre} → {self.campo}"
