"""Cruce de bonificaciones (RF-22).

1. Por mecánica: con lo vendido de los códigos que activan la promoción, cuánto es lo
   MÁXIMO que se pudo regalar, contra lo que el informe de Molitalia dice que se regaló.
   Es un máximo porque la promoción se cumple factura por factura y Mapi solo tiene el
   total vendido: regalar menos es normal; regalar más que el máximo es una alerta.
2. Por producto de regalo: lo que salió de la bodega de bonificaciones (004) según los
   movimientos de ICON, contra lo entregado según el informe.
"""

from collections import defaultdict
from datetime import date
from decimal import ROUND_FLOOR, Decimal

from django.db.models import Q, Sum

from apps.cargas.lectores.precios import unidades_por_presentacion
from apps.catalogo.models import Producto
from apps.inventario.models import BonificacionEntregada, MovimientoFila, TipoMovimiento

from .models import Mecanica

CERO = Decimal(0)
BODEGA_BONIFICACION = "004"


class Estado:
    OK = "ok"
    DE_MAS = "de_mas"
    SIN_ENTREGAS = "sin_entregas"
    SIN_VENTAS = "sin_ventas"
    TEXTOS = {
        DE_MAS: "Se regaló más de lo posible",
        SIN_ENTREGAS: "Correspondía regalar y no hay entregas",
        SIN_VENTAS: "Sin ventas de los productos de compra",
        OK: "Dentro de lo posible",
    }
    COLOR = {DE_MAS: "rojo", SIN_ENTREGAS: "ambar", SIN_VENTAS: "", OK: "verde"}


def mecanicas_del_periodo(desde, hasta):
    return (Mecanica.objects.vigentes().filter(inicio__lte=hasta, fin__gte=desde)
            .prefetch_related("productos").order_by("codigo", "inicio"))


def _vendido_por_codigo(codigos, desde, hasta):
    """Unidades vendidas (ventas − devoluciones) por código, según los movimientos de ICON,
    sin contar la bodega de bonificaciones."""
    filas = (MovimientoFila.objects.vigentes()
             .filter(producto__codigo__in=codigos, fecha__range=(desde, hasta))
             .exclude(bodega__codigo=BODEGA_BONIFICACION)
             .values("producto__codigo")
             .annotate(v=Sum("salida", filter=Q(tipo=TipoMovimiento.VENTA)),
                       d=Sum("entrada", filter=Q(tipo=TipoMovimiento.DEVOLUCION))))
    return {f["producto__codigo"]: (f["v"] or CERO) - (f["d"] or CERO) for f in filas}


def cobertura_movimientos(desde, hasta):
    """(primera fecha, última fecha) con movimientos de ventas cargados en el periodo."""
    from django.db.models import Max, Min

    r = (MovimientoFila.objects.vigentes().filter(fecha__range=(desde, hasta), tipo=TipoMovimiento.VENTA)
         .aggregate(a=Min("fecha"), b=Max("fecha")))
    return r["a"], r["b"]


def cruce_mecanicas(desde, hasta):
    mecanicas = list(mecanicas_del_periodo(desde, hasta))
    todos = {p.codigo for m in mecanicas for p in m.productos.all()}
    productos = Producto.objects.in_bulk(list(todos), field_name="codigo")
    entregado = defaultdict(lambda: CERO)
    for dts, inicio_fila, unidades in (BonificacionEntregada.objects.vigentes()
                                       .filter(fecha__range=(desde, hasta))
                                       .values_list("mecanica", "fecha", "unidades")):
        entregado[(dts.upper(), inicio_fila)] += unidades
    filas = []
    for m in mecanicas:
        ini, fin = max(m.inicio, desde), min(m.fin, hasta)
        compra, regalo = m.codigos_compra, m.codigos_regalo
        vendido = _vendido_por_codigo(compra, ini, fin)
        veces = CERO
        detalle = []
        for c in compra:
            p = productos.get(c)
            por_unidad, origen = unidades_por_presentacion(m.unidad, p.nombre if p else "", p)
            umbral = m.cantidad * por_unidad
            v = vendido.get(c, CERO)
            if v > 0:
                veces += v / umbral
            detalle.append({"codigo": c, "producto": p, "vendido": v, "umbral": umbral, "origen": origen})
        p_regalo = next((productos[c] for c in regalo if c in productos), None)
        por_regalo, origen_regalo = unidades_por_presentacion(m.unidad_regalo, p_regalo.nombre if p_regalo else "",
                                                              p_regalo)
        maximo = veces.to_integral_value(ROUND_FLOOR) * m.cantidad_regalo * por_regalo
        dado = sum((u for (dts, f), u in entregado.items() if dts == m.codigo and ini <= f <= fin), CERO)
        total_vendido = sum((d["vendido"] for d in detalle), CERO)
        if dado > maximo:
            estado = Estado.DE_MAS
        elif total_vendido <= 0:
            estado = Estado.SIN_VENTAS
        elif maximo > 0 and dado == 0:
            estado = Estado.SIN_ENTREGAS
        else:
            estado = Estado.OK
        filas.append({
            "m": m, "desde": ini, "hasta": fin, "detalle": detalle, "vendido": total_vendido,
            "maximo": maximo, "entregado": dado, "diferencia": dado - maximo, "regalo_por_unidad": por_regalo,
            "regalo_origen": origen_regalo, "producto_regalo": p_regalo, "estado": estado,
            "estado_texto": Estado.TEXTOS[estado], "color": Estado.COLOR[estado],
            "aplica": m.aplica_a_lima and m.estado in ("VIGENTE", ""),
        })
    orden = {Estado.DE_MAS: 0, Estado.SIN_ENTREGAS: 1, Estado.OK: 2, Estado.SIN_VENTAS: 3}
    filas.sort(key=lambda f: (not f["aplica"], orden[f["estado"]], f["m"].codigo))
    conteo = defaultdict(int)
    for f in filas:
        if f["aplica"]:
            conteo[f["estado"]] += 1
    mov_desde, mov_hasta = cobertura_movimientos(desde, hasta)
    return {"filas": filas, "conteo": dict(conteo), "hay_movimientos": mov_desde is not None,
            "mov_desde": mov_desde, "mov_hasta": mov_hasta,
            "cobertura_parcial": mov_desde is not None and (mov_desde > desde or mov_hasta < hasta),
            "hay_informe": BonificacionEntregada.objects.vigentes().filter(fecha__range=(desde, hasta)).exists()}


def cruce_bodega(desde, hasta):
    """Por producto: salió de la bodega de bonificaciones (ICON) contra entregado (informe)."""
    salido = dict(MovimientoFila.objects.vigentes()
                  .filter(bodega__codigo=BODEGA_BONIFICACION, fecha__range=(desde, hasta))
                  .exclude(tipo__in=[TipoMovimiento.TRASLADO, TipoMovimiento.SALDO_INICIAL])
                  .values("producto").annotate(s=Sum("salida")).values_list("producto", "s"))
    entregado = dict(BonificacionEntregada.objects.vigentes().filter(fecha__range=(desde, hasta))
                     .values("producto").annotate(u=Sum("unidades")).values_list("producto", "u"))
    productos = Producto.objects.in_bulk(set(salido) | set(entregado))
    filas = []
    for pk, p in productos.items():
        s, e = salido.get(pk) or CERO, entregado.get(pk) or CERO
        filas.append({"producto": p, "salido": s, "entregado": e, "diferencia": s - e})
    filas.sort(key=lambda f: (-abs(f["diferencia"]), f["producto"].codigo))
    return {"filas": filas, "con_diferencia": sum(1 for f in filas if f["diferencia"]),
            "hay_movimientos_004": MovimientoFila.objects.vigentes()
            .filter(bodega__codigo=BODEGA_BONIFICACION, fecha__range=(desde, hasta)).exists()}


def periodo_sugerido():
    """El mes del último informe de bonificaciones cargado; si no hay, el de la última malla."""
    ultima = (BonificacionEntregada.objects.vigentes().order_by("-fecha").values_list("fecha", flat=True).first()
              or Mecanica.objects.vigentes().order_by("-inicio").values_list("inicio", flat=True).first())
    if not ultima:
        return None, None
    import calendar

    return date(ultima.year, ultima.month, 1), date(ultima.year, ultima.month,
                                                    calendar.monthrange(ultima.year, ultima.month)[1])
