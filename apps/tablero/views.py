from datetime import date

from django.shortcuts import render

from apps.catalogo.models import Marca, Producto
from apps.core.exportar import respuesta_excel
from apps.core.texto import sin_tildes
from apps.cuentas.models import Rol
from apps.cuentas.permisos import rol_requerido
from apps.inventario.models import Bodega

from . import servicios

ORDENES = {
    "importe": ("Más vendidos en soles", lambda f: -(f["importe"] or 0)),
    "kg": ("Más vendidos en kg", lambda f: -(f["kg"] or 0)),
    "unidades": ("Más vendidos en unidades", lambda f: -(f["vendido"] or 0)),
    "dias_inventario": ("Menos días de inventario", lambda f: (f["dias_inventario"] is None, f["dias_inventario"] or 0)),
    "sin_mov": ("Más días sin movimiento", lambda f: -(f["dias_sin_mov"] if f["dias_sin_mov"] is not None else 99999)),
    "rotacion": ("Mayor rotación", lambda f: -(f["rotacion"] or 0)),
    "margen": ("Menor margen", lambda f: (f["margen"] is None, f["margen"] or 0)),
    "devuelto": ("Más devoluciones", lambda f: -(f["devuelto"] or 0)),
}


def _f(v):
    return float(v) if v is not None else None


@rol_requerido(*Rol.values)
def indicadores(request):
    """RF-26 y RF-27: indicadores por producto, con filtros y exportación."""
    meses = servicios.meses_disponibles()
    try:
        anio, mes = (int(x) for x in request.GET.get("mes", "").split("-")[:2])
        mes = date(anio, mes, 1)
    except ValueError:
        mes = meses[0] if meses else None
    f = {k: request.GET.get(k, "").strip() for k in ("bodega", "division", "familia", "marca", "q", "solo", "orden")}
    datos = servicios.indicadores(mes, bodega=f["bodega"] or None, division=f["division"], familia=f["familia"],
                                  marca=int(f["marca"]) if f["marca"].isdigit() else None) if mes else None
    filas = datos["filas"] if datos else []
    if f["orden"] not in ORDENES:
        # Sin informe de ventas del mes no hay importe: se ordena por unidades.
        f["orden"] = "importe" if any(x["importe"] for x in filas) else "unidades"
    if f["q"]:
        palabras = sin_tildes(f["q"]).split()
        filas = [x for x in filas if all(p in sin_tildes(f"{x['p'].codigo} {x['p'].nombre}") for p in palabras)]
    if f["solo"] == "sin_movimiento":
        filas = [x for x in filas if x["sin_movimiento"] and x["stock"] > 0]
    elif f["solo"] == "pocos_dias":
        filas = [x for x in filas if x["pocos_dias"]]
    elif f["solo"] == "devoluciones":
        filas = [x for x in filas if x["devuelto"]]
    filas.sort(key=ORDENES[f["orden"]][1])
    if datos and request.GET.get("exportar"):
        def fila_excel(x):
            desglose = x["p"].desglose(x["stock"]) if x["stock"] else None
            return [x["p"].codigo, x["p"].nombre, x["p"].division, x["p"].familia,
                    x["p"].marca.nombre if x["p"].marca else "",
                    desglose[0] if desglose else None, desglose[1] if desglose else None, _f(x["stock"]),
                    _f(x["valor"]), _f(x["vendido"]), _f(x["importe"]), _f(x["kg"]), _f(x["devuelto"]),
                    _f(x["diario"]), _f(x["dias_inventario"]), _f(x["rotacion"]), x["dias_sin_mov"], _f(x["margen"])]
        return respuesta_excel(
            f"indicadores_{mes:%Y-%m}.xlsx", "Indicadores",
            ["Código", "Producto", "División", "Familia", "Marca", "Stock CAJ", "Stock PIC", "Stock total UN",
             "Valor al costo (S/)", "Vendido (UN)", "Vendido (S/)", "Vendido (kg)", "Devuelto (UN)",
             "Venta diaria (UN)", "Días de inventario", "Rotación del mes", "Días sin movimiento", "Margen (%)"],
            (fila_excel(x) for x in filas))
    for x in filas[:1000]:
        x["d"] = x["p"].desglose(x["stock"]) if x["stock"] else None
    productos = Producto.objects.filter(inactivo_mapi=False)
    return render(request, "tablero/indicadores.html", {
        "meses": meses, "mes": mes, "datos": datos, "filas": filas[:1000], "total": len(filas), "f": f,
        "ordenes": [(k, v[0]) for k, v in ORDENES.items()], "bodegas": Bodega.objects.all(),
        "divisiones": productos.exclude(division="").values_list("division", flat=True).distinct().order_by("division"),
        "familias": productos.exclude(familia="").values_list("familia", flat=True).distinct().order_by("familia"),
        "marcas": Marca.objects.all(),
    })
