"""Kardex por producto y bodega (RF-15) y resumen mensual cruzado con el stock (RF-17).

Saldo ICON  = saldo inicial + compras + devoluciones + traslados que entran
              − ventas − egresos − traslados que salen  (igual que el reporte de ICON)
Saldo real  = Saldo ICON − bonificaciones entregadas (que ICON no registra).
Lo que siga sin cuadrar con el stock de ICON es una discrepancia.
"""

from calendar import monthrange
from collections import defaultdict
from datetime import date
from decimal import Decimal

from django.db.models import Max

from .models import BonificacionEntregada, MovimientoFila, StockFila, TipoMovimiento

CERO = Decimal(0)


def _eventos(producto, bodega, hasta=None):
    movs = MovimientoFila.objects.vigentes().filter(producto=producto, bodega=bodega)
    bonis = BonificacionEntregada.objects.vigentes().filter(producto=producto, bodega=bodega)
    if hasta:
        movs, bonis = movs.filter(fecha__lte=hasta), bonis.filter(fecha__lte=hasta)
    eventos = [{
        "fecha": m.fecha, "orden": (0 if m.tipo == TipoMovimiento.SALDO_INICIAL else 1, m.carga_id, m.fila_excel),
        "documento": m.documento, "tipo": m.tipo, "tipo_texto": m.get_tipo_display(), "entrada": m.entrada,
        "salida": m.salida, "bonificacion": CERO, "saldo_reportado": m.saldo_icon, "carga_id": m.carga_id,
    } for m in movs]
    eventos += [{
        "fecha": b.fecha, "orden": (2, b.carga_id, b.fila_excel), "documento": b.factura, "tipo": "bonificacion",
        "tipo_texto": f"Bonificación entregada ({b.mecanica})", "entrada": CERO, "salida": CERO,
        "bonificacion": b.unidades, "saldo_reportado": None, "carga_id": b.carga_id,
    } for b in bonis]
    eventos.sort(key=lambda e: (e["fecha"], e["orden"]))
    return eventos


def kardex(producto, bodega, desde=None, hasta=None):
    """Filas del kardex con saldo día por día. Antes de «desde» se acumula sin mostrar."""
    saldo_icon = saldo_real = None
    filas = []
    inicial = None
    for e in _eventos(producto, bodega, hasta):
        if e["tipo"] == TipoMovimiento.SALDO_INICIAL:
            if saldo_icon is None:
                saldo_icon = saldo_real = e["entrada"]
                e["nota"] = ""
            else:
                # Saldo inicial de otro reporte posterior: sirve de control, no se suma.
                e["nota"] = "" if e["entrada"] == saldo_icon else f"ICON dice {e['entrada']:,.0f}"
            e["entrada_mostrar"] = e["entrada"]
        else:
            if saldo_icon is None:
                saldo_icon = saldo_real = CERO
            saldo_icon += e["entrada"] - e["salida"]
            saldo_real += e["entrada"] - e["salida"] - e["bonificacion"]
            e["nota"] = ""
            if e["saldo_reportado"] is not None and e["saldo_reportado"] != saldo_icon:
                e["nota"] = f"ICON dice {e['saldo_reportado']:,.0f}"
        e["saldo_icon"], e["saldo_real"] = saldo_icon, saldo_real
        if desde and e["fecha"] < desde:
            inicial = (saldo_icon, saldo_real)
            continue
        filas.append(e)
    return {"filas": filas, "inicial": inicial, "saldo_icon": saldo_icon, "saldo_real": saldo_real}


def rango_mes(anio, mes):
    return date(anio, mes, 1), date(anio, mes, monthrange(anio, mes)[1])


def resumen_mensual(anio, mes, bodega):
    """Por producto: saldo inicial, totales por tipo, bonificaciones, saldo final y
    cruce con el stock de ICON del último día del mes que tenga stock cargado."""
    inicio, fin = rango_mes(anio, mes)
    fecha_stock = (StockFila.objects.vigentes().filter(bodega=bodega, fecha__range=(inicio, fin))
                   .aggregate(f=Max("fecha"))["f"])
    corte = fecha_stock or fin
    datos = defaultdict(lambda: {"inicial": None, "compra": CERO, "venta": CERO, "devolucion": CERO,
                                 "egreso": CERO, "traslado_entra": CERO, "traslado_sale": CERO,
                                 "bonificacion": CERO, "saldo_icon": None, "saldo_corte": None,
                                 "bonif_corte": CERO, "con_movimiento": False})
    movs = (MovimientoFila.objects.vigentes().filter(bodega=bodega, fecha__lte=fin)
            .order_by("fecha", "carga_id", "fila_excel")
            .values_list("producto_id", "fecha", "tipo", "entrada", "salida"))
    for pid, fecha, tipo, entrada, salida in movs:
        d = datos[pid]
        if tipo == TipoMovimiento.SALDO_INICIAL:
            if d["saldo_icon"] is None:
                d["saldo_icon"] = entrada  # el primero manda; los siguientes son solo control
        else:
            if d["saldo_icon"] is None:
                d["saldo_icon"] = CERO
            if fecha >= inicio:
                if d["inicial"] is None:
                    d["inicial"] = d["saldo_icon"]
                d["con_movimiento"] = True
                if tipo == TipoMovimiento.TRASLADO:
                    d["traslado_entra"] += entrada
                    d["traslado_sale"] += salida
                else:
                    d[tipo] += entrada + salida
            d["saldo_icon"] += entrada - salida
        if fecha <= corte:
            d["saldo_corte"] = d["saldo_icon"]
    for d in datos.values():
        if d["inicial"] is None:
            d["inicial"] = d["saldo_icon"]
    for pid, fecha, uds in (BonificacionEntregada.objects.vigentes().filter(bodega=bodega, fecha__range=(inicio, fin))
                            .values_list("producto_id", "fecha", "unidades")):
        datos[pid]["bonificacion"] += uds
        if fecha <= corte:
            datos[pid]["bonif_corte"] += uds
    stock = {}
    if fecha_stock:
        stock = dict(StockFila.objects.vigentes().filter(bodega=bodega, fecha=fecha_stock)
                     .values_list("producto_id", "unidades"))
    from apps.catalogo.models import Producto

    ids = set(datos) | set(stock)
    productos = {p.pk: p for p in Producto.objects.filter(pk__in=ids).select_related("marca")}
    filas = []
    for pid in ids:
        d = datos[pid]
        stock_icon = stock.get(pid)
        saldo_corte = d["saldo_corte"]
        dif_sin = dif_con = None
        if fecha_stock and saldo_corte is not None:
            s, c = stock_icon or CERO, saldo_corte or CERO
            dif_sin = s - c
            dif_con = s - (c - d["bonif_corte"])
        filas.append({
            "p": productos[pid], **d,
            "saldo_final_real": (d["saldo_icon"] or CERO) - d["bonificacion"],
            "stock_icon": stock_icon, "dif_sin_bonif": dif_sin, "dif_con_bonif": dif_con,
            "cuadra": dif_con == 0 if dif_con is not None else None,
            "sin_movimientos": saldo_corte is None,
            "explica_bonif": dif_sin not in (None, CERO) and dif_con == 0,
        })
    filas.sort(key=lambda f: f["p"].nombre)
    return {"filas": filas, "fecha_stock": fecha_stock, "inicio": inicio, "fin": fin}


def meses_con_movimientos():
    fechas = MovimientoFila.objects.vigentes().dates("fecha", "month", order="DESC")
    return [(f.year, f.month) for f in fechas]
