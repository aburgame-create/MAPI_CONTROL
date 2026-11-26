from datetime import datetime

from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from apps.catalogo.models import Producto
from apps.core.exportar import respuesta_excel
from apps.core.texto import sin_tildes
from apps.cuentas.models import Rol
from apps.cuentas.permisos import rol_requerido

from . import kardex as svc
from .models import Bodega

VEN_KARDEX = (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.CONSULTA)


def _fecha(texto):
    try:
        return datetime.strptime(texto, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _bodega(request):
    codigo = request.GET.get("bodega") or "01"
    return Bodega.objects.filter(codigo=codigo).first() or Bodega.objects.first()


@rol_requerido(*VEN_KARDEX)
def kardex(request):
    bodegas = Bodega.objects.all()
    bodega = _bodega(request)
    q = request.GET.get("q", "").strip()
    producto = None
    if request.GET.get("producto", "").isdigit():
        producto = get_object_or_404(Producto, pk=int(request.GET["producto"]))
        if q and q != producto.codigo:
            producto = None  # escribió otro producto en el buscador
    candidatos = []
    if q and producto is None:
        candidatos = Producto.objects.all()
        for palabra in sin_tildes(q).split():
            candidatos = candidatos.filter(busqueda__contains=palabra)
        candidatos = list(candidatos[:30])
        if len(candidatos) == 1:
            producto = candidatos[0]
    desde, hasta = _fecha(request.GET.get("desde")), _fecha(request.GET.get("hasta"))
    datos = None
    if producto:
        datos = svc.kardex(producto, bodega, desde, hasta)
        for f in datos["filas"]:
            f["desglose"] = producto.desglose(f["saldo_real"]) if f["saldo_real"] is not None else None
        if request.GET.get("exportar") == "excel":
            filas = ((f["fecha"], f["documento"], f["tipo_texto"], float(f["entrada"]), float(f["salida"]),
                      float(f["bonificacion"]), float(f["saldo_icon"]), float(f["saldo_real"]), f["nota"])
                     for f in datos["filas"])
            return respuesta_excel(f"kardex_{producto.codigo}_{bodega.codigo}.xlsx", "Kardex",
                                   ["Fecha", "Documento", "Tipo", "Entrada", "Salida", "Bonificación entregada",
                                    "Saldo ICON", "Saldo con bonificación", "Nota"], filas)
    consulta = request.GET.copy()
    consulta.pop("exportar", None)
    return render(request, "inventario/kardex.html", {
        "bodegas": bodegas, "bodega": bodega, "q": q, "producto": producto, "candidatos": candidatos,
        "datos": datos, "desde": request.GET.get("desde", ""), "hasta": request.GET.get("hasta", ""),
        "consulta": consulta.urlencode(),
    })


@rol_requerido(*VEN_KARDEX)
def resumen(request):
    meses = svc.meses_con_movimientos()
    bodega = _bodega(request)
    try:
        anio, mes = (int(x) for x in request.GET.get("mes", "").split("-"))
    except ValueError:
        anio, mes = meses[0] if meses else (timezone.localdate().year, timezone.localdate().month)
    solo = request.GET.get("solo", "diferencias")
    datos = svc.resumen_mensual(anio, mes, bodega)
    filas = datos["filas"]
    total_diferencias = sum(1 for f in filas if f["dif_con_bonif"] not in (None, 0))
    if solo == "diferencias":
        filas = [f for f in filas if f["dif_con_bonif"] not in (None, 0)]
    q = request.GET.get("q", "").strip()
    if q:
        palabras = sin_tildes(q).split()
        filas = [f for f in filas if all(p in f["p"].busqueda for p in palabras)]
    if request.GET.get("exportar") == "excel":
        def num(v):
            return float(v) if v is not None else None
        return respuesta_excel(
            f"resumen_{anio}-{mes:02d}_{bodega.codigo}.xlsx", "Resumen mensual",
            ["Código", "Producto", "Saldo inicial", "Compras", "Ventas", "Devoluciones", "Egresos", "Traslados entran",
             "Traslados salen", "Bonificación entregada", "Saldo final (con bonificación)", "Stock ICON",
             "Diferencia sin bonificación", "Diferencia con bonificación"],
            ([f["p"].codigo, f["p"].nombre, num(f["inicial"]), num(f["compra"]), num(f["venta"]), num(f["devolucion"]),
              num(f["egreso"]), num(f["traslado_entra"]), num(f["traslado_sale"]), num(f["bonificacion"]),
              num(f["saldo_final_real"]), num(f["stock_icon"]), num(f["dif_sin_bonif"]), num(f["dif_con_bonif"])]
             for f in filas))
    consulta = request.GET.copy()
    consulta.pop("exportar", None)
    return render(request, "inventario/resumen.html", {
        "datos": datos, "filas": filas, "meses": meses, "anio": anio, "mes": mes, "bodega": bodega,
        "bodegas": Bodega.objects.all(), "solo": solo, "q": q, "total_diferencias": total_diferencias,
        "total": len(datos["filas"]), "consulta": consulta.urlencode(),
    })
