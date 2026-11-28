from django.urls import include, path

urlpatterns = [
    path("", include("apps.core.urls")),
    path("cuentas/", include("apps.cuentas.urls")),
    path("auditoria/", include("apps.auditoria.urls")),
    path("glosario/", include("apps.catalogo.urls")),
    path("productos/", include("apps.catalogo.urls_productos")),
    path("cargas/", include("apps.cargas.urls")),
    path("inventario/", include("apps.inventario.urls")),
    path("ventas/", include("apps.ventas.urls")),
    path("comercial/", include("apps.comercial.urls")),
    path("indicadores/", include("apps.tablero.urls")),
]

handler403 = "apps.core.views.error_403"
handler404 = "apps.core.views.error_404"
