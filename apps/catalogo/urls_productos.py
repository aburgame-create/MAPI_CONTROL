from django.urls import path

from . import views_productos as v

app_name = "productos"

urlpatterns = [
    path("", v.lista, name="lista"),
    path("<int:pk>/", v.detalle, name="detalle"),
    path("inactivos/", v.marcar_inactivos, name="marcar_inactivos"),
    path("marcas/", v.marcas, name="marcas"),
]
