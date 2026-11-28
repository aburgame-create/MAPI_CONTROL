"""Función única para dejar constancia de una acción en la auditoría."""

from .models import RegistroAuditoria


def _ip(request):
    if request is None:
        return None
    return request.META.get("REMOTE_ADDR") or None


def registrar(accion, descripcion, *, request=None, usuario=None, nombre_usuario="",
              objeto=None, antes=None, despues=None):
    """Guarda un registro de auditoría.

    - accion: un valor de ``Accion``.
    - usuario: quién hizo la acción (si no se pasa, se toma de ``request``).
    - objeto: el registro afectado (usuario, término del glosario, etc.).
    - antes / despues: diccionarios con los valores anterior y nuevo.
    """
    if usuario is None and request is not None and getattr(request, "user", None) is not None:
        if request.user.is_authenticated:
            usuario = request.user
    if usuario is not None and not nombre_usuario:
        nombre_usuario = usuario.get_username()
    return RegistroAuditoria.objects.create(
        usuario=usuario,
        nombre_usuario=nombre_usuario[:150],
        accion=accion,
        descripcion=descripcion[:500],
        objeto_tipo=objeto._meta.verbose_name if objeto is not None else "",
        objeto_id=str(objeto.pk) if objeto is not None else "",
        valor_anterior=antes,
        valor_nuevo=despues,
        ip=_ip(request),
    )


def diferencias(antes: dict, despues: dict):
    """Devuelve solo los campos que cambiaron, como (antes, despues)."""
    claves = [k for k in despues if antes.get(k) != despues.get(k)]
    return {k: antes.get(k) for k in claves}, {k: despues.get(k) for k in claves}
