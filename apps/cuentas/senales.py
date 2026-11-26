from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver

from apps.auditoria.models import Accion
from apps.auditoria.servicios import registrar


@receiver(user_logged_in)
def al_iniciar_sesion(sender, request, user, **kwargs):
    user.limpiar_intentos()
    registrar(Accion.LOGIN, "Inició sesión", request=request, usuario=user)


@receiver(user_logged_out)
def al_cerrar_sesion(sender, request, user, **kwargs):
    if user is not None:
        registrar(Accion.LOGOUT, "Cerró sesión", request=request, usuario=user)
