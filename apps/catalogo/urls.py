from django.urls import path

from . import views

app_name = "catalogo"

urlpatterns = [
    path("", views.glosario, name="glosario"),
    path("nuevo/", views.termino_editar, name="termino_nuevo"),
    path("<int:pk>/", views.termino_editar, name="termino_editar"),
]
