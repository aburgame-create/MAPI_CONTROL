"""Permisos por rol, verificados en el servidor (RNF-04).

Uso en una vista:

    @rol_requerido(Rol.ADMINISTRADOR)
    def mi_vista(request): ...

Aunque alguien escriba la dirección a mano, si su rol no está en la lista recibe
la página «No tienes permiso» y el intento queda en la auditoría.
"""

from functools import wraps

from django.core.exceptions import PermissionDenied

from apps.auditoria.models import Accion
from apps.auditoria.servicios import registrar

from .models import Rol

TODOS = tuple(Rol.values)


def tiene_rol(usuario, *roles):
    return bool(usuario and usuario.is_authenticated and usuario.is_active and usuario.rol in roles)


def rol_requerido(*roles):
    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not tiene_rol(request.user, *roles):
                registrar(
                    Accion.ACCESO_DENEGADO,
                    f"Intentó abrir {request.path}",
                    request=request,
                )
                raise PermissionDenied
            return vista(request, *args, **kwargs)

        envoltura.roles_permitidos = roles
        return envoltura

    return decorador
