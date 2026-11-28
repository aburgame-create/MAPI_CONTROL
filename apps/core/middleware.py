from django.conf import settings

from . import respaldos


class RespaldoDiarioMiddleware:
    """Con la primera visita del día se lanza el respaldo en segundo plano.
    Así no depende de programar tareas en Windows."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        if getattr(settings, "MAPI_RESPALDO_AUTOMATICO", False) and request.user.is_authenticated:
            try:
                respaldos.lanzar_si_toca()
            except Exception:  # un problema con el respaldo nunca debe tumbar la pantalla
                pass
        return respuesta
