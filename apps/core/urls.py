from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("configuracion/", views.configuracion, name="configuracion"),
    path("respaldos/", views.respaldos_lista, name="respaldos"),
    path("respaldos/ahora/", views.respaldar_ahora, name="respaldar_ahora"),
    path("respaldos/<int:pk>/probar/", views.probar_respaldo, name="probar_respaldo"),
]
