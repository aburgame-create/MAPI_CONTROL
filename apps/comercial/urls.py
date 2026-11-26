from django.urls import path

from . import views

app_name = "comercial"

urlpatterns = [
    path("precios/", views.precios, name="precios"),
    path("precios/verificacion/", views.verificacion, name="verificacion"),
]
