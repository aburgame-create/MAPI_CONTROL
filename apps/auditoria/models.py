from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import models


class Accion(models.TextChoices):
    LOGIN = "login", "Inicio de sesión"
    LOGIN_FALLIDO = "login_fallido", "Intento fallido de inicio de sesión"
    BLOQUEO = "bloqueo", "Cuenta bloqueada por intentos"
    DESBLOQUEO = "desbloqueo", "Cuenta desbloqueada"
    LOGOUT = "logout", "Cierre de sesión"
    USUARIO_CREADO = "usuario_creado", "Usuario creado"
    USUARIO_EDITADO = "usuario_editado", "Usuario editado"
    CLAVE_CAMBIADA = "clave_cambiada", "Contraseña cambiada por el usuario"
    CLAVE_RESTABLECIDA = "clave_restablecida", "Contraseña restablecida por el administrador"
    CONFIGURACION = "configuracion", "Configuración cambiada"
    GLOSARIO = "glosario", "Glosario cambiado"
    RESPALDO = "respaldo", "Respaldo de la base de datos"
    ACCESO_DENEGADO = "acceso_denegado", "Acceso denegado a una pantalla"
    CARGA = "carga", "Carga de archivo confirmada"
    CARGA_ANULADA = "carga_anulada", "Carga anulada"
    PRODUCTO = "producto", "Producto editado"
    MARCA = "marca", "Marcas asignadas"
    DICCIONARIO = "diccionario", "Diccionario de columnas cambiado"


class RegistroAuditoria(models.Model):
    """Una fila por acción importante. No se puede editar ni borrar (RNF-05)."""

    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    # Se guarda también el nombre de usuario escrito (sirve para intentos fallidos
    # con un usuario que no existe).
    nombre_usuario = models.CharField(max_length=150, blank=True)
    accion = models.CharField(max_length=30, choices=Accion.choices, db_index=True)
    descripcion = models.CharField(max_length=500)
    objeto_tipo = models.CharField(max_length=60, blank=True)
    objeto_id = models.CharField(max_length=60, blank=True)
    valor_anterior = models.JSONField(null=True, blank=True)
    valor_nuevo = models.JSONField(null=True, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "registro de auditoría"
        verbose_name_plural = "auditoría"

    def __str__(self):
        return f"{self.fecha:%d/%m/%Y %H:%M} {self.nombre_usuario} {self.get_accion_display()}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionDenied("Los registros de auditoría no se pueden modificar.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("Los registros de auditoría no se pueden borrar.")
