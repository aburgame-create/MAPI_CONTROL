from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser, UserManager
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone


class Rol(models.TextChoices):
    """Los cuatro roles fijos de la V1 (sección 2 de los requerimientos)."""

    ADMINISTRADOR = "admin", "Administrador"
    OPERACIONES = "operaciones", "Operaciones"
    VENTAS = "ventas", "Ventas y peso"
    CONSULTA = "consulta", "Consulta"


validar_usuario = RegexValidator(
    r"^[A-Za-z0-9.]+$",
    "El usuario solo puede tener letras, números y punto (sin espacios ni tildes).",
)


class UsuarioManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra):
        extra.setdefault("rol", Rol.ADMINISTRADOR)
        return super().create_superuser(username, email, password, **extra)


class Usuario(AbstractUser):
    username = models.CharField(
        "usuario", max_length=30, unique=True, validators=[validar_usuario],
        error_messages={"unique": "Ya existe un usuario con ese nombre."},
    )
    rol = models.CharField(max_length=20, choices=Rol.choices, default=Rol.CONSULTA)
    intentos_fallidos = models.PositiveSmallIntegerField(default=0)
    bloqueado_hasta = models.DateTimeField(null=True, blank=True)
    debe_cambiar_clave = models.BooleanField(
        "debe cambiar su contraseña", default=False,
        help_text="Se activa cuando el administrador restablece la contraseña.",
    )

    objects = UsuarioManager()

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        ordering = ["username"]

    def __str__(self):
        return self.nombre_visible

    @property
    def nombre_visible(self):
        return self.get_full_name() or self.username

    @property
    def es_admin(self):
        return self.rol == Rol.ADMINISTRADOR

    # --- Bloqueo por intentos fallidos (RNF-02) ---
    def esta_bloqueado(self, ahora=None):
        ahora = ahora or timezone.now()
        return self.bloqueado_hasta is not None and self.bloqueado_hasta > ahora

    def registrar_intento_fallido(self):
        """Suma un intento. Devuelve True si con este intento la cuenta quedó bloqueada."""
        self.intentos_fallidos += 1
        bloqueada = False
        if self.intentos_fallidos >= settings.MAPI_INTENTOS_MAXIMOS:
            self.bloqueado_hasta = timezone.now() + timedelta(minutes=settings.MAPI_MINUTOS_BLOQUEO)
            self.intentos_fallidos = 0
            bloqueada = True
        self.save(update_fields=["intentos_fallidos", "bloqueado_hasta"])
        return bloqueada

    def limpiar_intentos(self):
        if self.intentos_fallidos or self.bloqueado_hasta:
            self.intentos_fallidos = 0
            self.bloqueado_hasta = None
            self.save(update_fields=["intentos_fallidos", "bloqueado_hasta"])

    def datos_auditables(self):
        return {
            "usuario": self.username,
            "nombre": self.first_name,
            "apellido": self.last_name,
            "rol": self.get_rol_display(),
            "activo": self.is_active,
        }
