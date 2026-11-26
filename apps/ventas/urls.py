from django.urls import path

from . import views

app_name = "ventas"

urlpatterns = [
    path("peso/", views.peso_vendido, name="peso"),
    path("peso/excel/", views.excel_para_ana, name="excel_ana"),
    path("peso/guardar/", views.guardar_peso, name="guardar_peso"),
]
