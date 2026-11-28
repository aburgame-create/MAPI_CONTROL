from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.auditoria.models import Accion
from apps.auditoria.servicios import registrar
from apps.catalogo.models import OrigenDato, Producto
from apps.core import filtros
from apps.core.exportar import respuesta_excel
from apps.cuentas.models import Rol
from apps.cuentas.permisos import rol_requerido

from . import servicios

VEN_PESO = (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS)


def _mes(request, meses):
    try:
        anio, mes = (int(x) for x in request.GET.get("mes", "").split("-"))
        return date(anio, mes, 1)
    except ValueError:
        return meses[0] if meses else None


@rol_requerido(*VEN_PESO)
def peso_vendido(request):
    meses = servicios.meses_con_ventas()
    mes = _mes(request, meses)
    fp = filtros.leer(request)
    datos = servicios.peso_vendido(mes, fp) if mes else None
    if datos and request.GET.get("exportar") == "productos":
        return respuesta_excel(
            f"peso_vendido_{mes:%Y-%m}.xlsx", "Peso por producto",
            ["Código", "Producto", "División", "Unidades vendidas", "Peso por unidad (kg)", "Peso vendido (kg)", "Importe (S/)"],
            ([d["p"].codigo, d["p"].nombre, d["division"], float(d["unidades"]),
              float(d["p"].peso_unitario_kg) if d["p"].peso_unitario_kg is not None else None,
              float(d["kg"]) if d["kg"] is not None else None, float(d["importe"])] for d in datos["productos"]))
    return render(request, "ventas/peso_vendido.html", {"meses": meses, "mes": mes, "datos": datos, "fp": fp,
                                                        "filtrado": filtros.activos(fp), **filtros.opciones()})


@rol_requerido(*VEN_PESO)
def excel_para_ana(request):
    meses = servicios.meses_con_ventas()
    mes = _mes(request, meses)
    contenido, nombre, sin_peso = servicios.excel_para_ana(mes) if mes else (None, None, 0)
    if contenido is None:
        messages.error(request, "No hay ventas cargadas para ese mes.")
        return redirect("ventas:peso")
    respuesta = HttpResponse(contenido,
                             content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


@require_POST
@rol_requerido(*VEN_PESO)
def guardar_peso(request):
    """RF-19: completar a mano el peso de los productos que no se pueden leer del nombre."""
    producto = get_object_or_404(Producto, pk=request.POST.get("producto") or 0)
    destino = reverse("ventas:peso") + (f"?mes={request.POST['mes']}" if request.POST.get("mes") else "")
    try:
        peso = Decimal(request.POST.get("peso", "").replace(",", "."))
    except InvalidOperation:
        peso = None
    if peso is None or peso <= 0 or peso > 5000:
        messages.error(request, f"El peso de {producto.codigo} debe ser un número mayor que 0 (en kilos).")
        return redirect(destino)
    antes = str(producto.peso_unitario_kg) if producto.peso_unitario_kg is not None else None
    producto.peso_unitario_kg = peso.quantize(Decimal("0.0001"))
    producto.peso_origen = OrigenDato.MANUAL
    producto.save()
    registrar(Accion.PRODUCTO, f"Completó el peso del producto {producto.codigo} - {producto.nombre}", request=request,
              objeto=producto, antes={"peso por unidad (kg)": antes},
              despues={"peso por unidad (kg)": str(producto.peso_unitario_kg)})
    messages.success(request, f"Peso de {producto.codigo} guardado: {producto.peso_unitario_kg} kg.")
    return redirect(destino)
