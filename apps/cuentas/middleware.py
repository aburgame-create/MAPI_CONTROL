from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse


class LoginObligatorioMiddleware:
    """Toda pantalla pide sesión iniciada, salvo el login y los archivos estáticos.

    Si el administrador restableció la contraseña, el usuario debe cambiarla
    antes de seguir.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        ruta = request.path
        login = reverse(settings.LOGIN_URL)
        libres = (login, settings.STATIC_URL if settings.STATIC_URL.startswith("/") else "/" + settings.STATIC_URL)
        if not ruta.startswith(libres):
            if not request.user.is_authenticated:
                return redirect(f"{login}?next={ruta}")
            cambiar = reverse("cuentas:cambiar_clave")
            salir = reverse("cuentas:logout")
            if request.user.debe_cambiar_clave and ruta not in (cambiar, salir):
                return redirect(cambiar)
        return self.get_response(request)
