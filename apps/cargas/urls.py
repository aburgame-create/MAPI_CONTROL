from django.urls import path

from . import views

app_name = "cargas"

urlpatterns = [
    path("subir/", views.subir, name="subir"),
    path("<int:pk>/vista-previa/", views.vista_previa, name="vista_previa"),
    path("<int:pk>/descartar/", views.descartar, name="descartar"),
    path("historial/", views.historial, name="historial"),
    path("<int:pk>/", views.detalle, name="detalle"),
    path("<int:pk>/original/", views.descargar, name="descargar"),
    path("<int:pk>/anular/", views.anular, name="anular"),
    path("diccionario/", views.diccionario, name="diccionario"),
]
