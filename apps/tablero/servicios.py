"""Inicio (RF-04 a RF-09) e indicadores por producto (RF-26, RF-27).

Todo se calcula con el periodo de los datos (no con la fecha en que se subió el archivo)."""

import calendar
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Max, Min, Q, Sum
from django.utils import timezone

from apps.cargas.models import Carga, EstadoCarga
from apps.cargas.tipos import TIPOS
from apps.catalogo.models import Producto
from apps.core.models import Configuracion
from apps.inventario.models import MovimientoFila, StockFila, TipoMovimiento

CERO = Decimal(0)
DOS = Decimal("0.01")


def fin_de_mes(mes):
    return date(mes.year, mes.month, calendar.monthrange(mes.year, mes.month)[1])


def mes_anterior(mes):
    return (mes.replace(day=1) - timedelta(days=1)).replace(day=1)


def _pct(nuevo, viejo):
    if not viejo:
        return None
    return ((nuevo - viejo) / viejo * 100).quantize(Decimal("0.1"), ROUND_HALF_UP)


# --- RF-04 Estado de cargas -------------------------------------------------------

def estado_cargas(hoy=None):
    """Última carga vigente de cada tipo y si falta subir algo este mes."""
    hoy = hoy or timezone.localdate()
    inicio_mes = hoy.replace(day=1)
    filas = []
    for tipo in TIPOS.values():
        if not tipo.disponible:
            continue
        ultima = (Carga.objects.filter(tipo=tipo.clave, estado=EstadoCarga.VIGENTE)
                  .order_by("-periodo_hasta", "-confirmada").select_related("usuario").first())
        hasta = ultima.periodo_hasta or ultima.periodo_desde if ultima else None
        if tipo.clave == "ventas":
            # El informe de ventas se baja al cerrar el mes: basta con el del mes anterior.
            al_dia = hasta is not None and hasta >= mes_anterior(inicio_mes)
            falta = f"Ventas de {mes_anterior(inicio_mes):%m/%Y}"
        elif tipo.clave == "precios":
            al_dia = hasta is not None and hasta >= hoy - timedelta(days=62)
            falta = "Una lista de precios de los últimos 2 meses"
        elif tipo.clave == "malla":
            al_dia = hasta is not None and hasta >= hoy
            falta = "La malla vigente de este mes"
        else:
            al_dia = hasta is not None and hasta >= inicio_mes
            falta = f"Datos de {hoy:%m/%Y}"
        filas.append({"tipo": tipo, "ultima": ultima, "al_dia": al_dia, "falta": None if al_dia else falta})
    return {"filas": filas, "faltan": sum(1 for f in filas if not f["al_dia"])}


# --- RF-06 Ventas del mes -----------------------------------------------------------

def ventas_del_mes():
    from apps.ventas.servicios import meses_con_ventas, peso_vendido

    meses = meses_con_ventas()
    if not meses:
        return None
    mes = meses[0]
    actual = peso_vendido(mes)
    previo = peso_vendido(mes_anterior(mes)) if mes_anterior(mes) in meses else None
    t, p = actual["total"], (previo["total"] if previo else None)
    productos = sorted(actual["productos"], key=lambda d: -d["importe"])[:5]
    return {
        "mes": mes, "importe": t["importe"], "kg": t["kg"],
        "importe_pct": _pct(t["importe"], p["importe"]) if p else None,
        "kg_pct": _pct(t["kg"], p["kg"]) if p else None,
        "mes_anterior": mes_anterior(mes) if p else None,
        "productos": productos, "divisiones": sorted(actual["divisiones"], key=lambda x: -x[1]["importe"])[:5],
        "sin_peso": len(actual["pendientes"]),
    }


# --- RF-05 Discrepancias ------------------------------------------------------------

def discrepancias():
    from apps.comercial.servicios import Estado, verificar_ventas
    from apps.inventario.kardex import meses_con_movimientos, resumen_mensual
    from apps.ventas.servicios import meses_con_ventas, peso_vendido

    bloques = []
    meses = meses_con_ventas()
    if meses:
        mes = meses[0]
        datos = verificar_ventas(mes)
        c = datos["conteo"]
        if datos["hay_lista"]:
            bloques.append({"texto": f"Precios vendidos que no cuadran con la lista ({mes:%m/%Y})",
                            "cantidad": c.get(Estado.BAJO_COSTO, 0) + c.get(Estado.BAJO, 0) + c.get(Estado.ALTO, 0),
                            "grave": c.get(Estado.BAJO_COSTO, 0), "url": "comercial:verificacion",
                            "query": f"mes={mes:%Y-%m}"})
        bloques.append({"texto": f"Productos vendidos sin precio en la lista del mes ({mes:%m/%Y})",
                        "cantidad": c.get(Estado.SIN_PRECIO, 0), "url": "comercial:verificacion",
                        "query": f"mes={mes:%Y-%m}&estado={Estado.SIN_PRECIO}"})
        bloques.append({"texto": f"Productos vendidos sin peso por unidad ({mes:%m/%Y})",
                        "cantidad": len(peso_vendido(mes)["pendientes"]), "url": "ventas:peso",
                        "query": f"mes={mes:%Y-%m}"})
    sin_peso = Producto.objects.filter(inactivo_mapi=False, peso_unitario_kg__isnull=True).count()
    bloques.append({"texto": "Productos activos sin peso por unidad", "cantidad": sin_peso,
                    "url": "productos:lista", "query": "estado=sin_peso"})
    revisar = Producto.objects.filter(inactivo_mapi=False, factor_revisar=True).count()
    bloques.append({"texto": "Productos con factor de empaque por revisar", "cantidad": revisar,
                    "url": "productos:lista", "query": "estado=revisar"})
    movs = meses_con_movimientos()
    if movs:
        anio, m = movs[0]
        from apps.inventario.models import Bodega

        principal = Bodega.objects.filter(codigo="01").first()
        r = resumen_mensual(anio, m, principal) if principal else {"fecha_stock": None}
        if r["fecha_stock"]:
            bloques.append({"texto": f"Productos cuyo kardex no cuadra con el stock de ICON ({m:02d}/{anio}, "
                                     "bodega principal)",
                            "cantidad": sum(1 for f in r["filas"] if f["dif_con_bonif"] not in (None, 0)),
                            "url": "inventario:resumen", "query": f"mes={anio}-{m}&bodega=01"})
    return {"bloques": bloques, "total": sum(b["cantidad"] for b in bloques)}


# --- RF-07 Bonificaciones -----------------------------------------------------------

def bonificaciones_resumen(hoy=None):
    from apps.comercial.bonificaciones import Estado, cruce_mecanicas, periodo_sugerido
    from apps.comercial.models import Mecanica

    hoy = hoy or timezone.localdate()
    vigentes = [m for m in Mecanica.objects.vigentes().filter(inicio__lte=hoy, fin__gte=hoy) if m.aplica_a_lima]
    desde, hasta = periodo_sugerido()
    cruce = cruce_mecanicas(desde, hasta) if desde else None
    return {"vigentes_hoy": len(vigentes), "desde": desde, "hasta": hasta,
            "de_mas": cruce["conteo"].get(Estado.DE_MAS, 0) if cruce else 0,
            "sin_entregas": cruce["conteo"].get(Estado.SIN_ENTREGAS, 0) if cruce else 0,
            "ok": cruce["conteo"].get(Estado.OK, 0) if cruce else 0}


# --- RF-08 Precios ------------------------------------------------------------------

def precios_resumen():
    from apps.comercial.servicios import resumen_variacion, vigencias

    v = vigencias()
    if not v:
        return None
    return {"vigencia": v[0], **resumen_variacion(v[0])}


# --- RF-26 / RF-27 Indicadores por producto ----------------------------------------

def _stock_al(fecha, bodega=None):
    """(fecha del stock usado, {producto_id: (unidades, valor)})."""
    qs = StockFila.objects.vigentes().filter(fecha__lte=fecha)
    ultima = qs.aggregate(f=Max("fecha"))["f"]
    if ultima is None:
        return None, {}
    qs = qs.filter(fecha=ultima)
    if bodega:
        qs = qs.filter(bodega__codigo=bodega)
    datos = {}
    for pid, u, v in qs.values("producto_id").annotate(u=Sum("unidades"), v=Sum("valor")).values_list(
            "producto_id", "u", "v"):
        datos[pid] = (u or CERO, v)
    return ultima, datos


def indicadores(mes, bodega=None, division="", familia="", marca=None):
    """Indicadores por producto para el mes (o hasta el último movimiento cargado del mes)."""
    from apps.ventas.models import VentaFila

    config = Configuracion.actual()
    inicio, fin = mes.replace(day=1), fin_de_mes(mes)
    movs = MovimientoFila.objects.vigentes()
    if bodega:
        movs = movs.filter(bodega__codigo=bodega)
    ultimo_mov = movs.filter(fecha__lte=fin).aggregate(f=Max("fecha"))["f"]
    referencia = min(fin, ultimo_mov) if ultimo_mov else fin
    fecha_stock, stock = _stock_al(fin, bodega)  # el último stock del mes

    del_mes = (movs.filter(fecha__range=(inicio, fin)).values("producto_id")
               .annotate(vendido=Sum("salida", filter=Q(tipo=TipoMovimiento.VENTA)),
                         devuelto=Sum("entrada", filter=Q(tipo=TipoMovimiento.DEVOLUCION)),
                         comprado=Sum("entrada", filter=Q(tipo=TipoMovimiento.COMPRA))))
    mov_mes = {f["producto_id"]: f for f in del_mes}
    dias_mes = (min(fin, ultimo_mov) - inicio).days + 1 if ultimo_mov and ultimo_mov >= inicio else None
    ultimos = dict(movs.filter(fecha__lte=referencia).exclude(tipo=TipoMovimiento.SALDO_INICIAL)
                   .exclude(entrada=0, salida=0).values("producto_id").annotate(f=Max("fecha"))
                   .values_list("producto_id", "f"))
    primer_mov = movs.aggregate(i=Min("fecha"))["i"]

    ventas = {v["producto_id"]: v for v in VentaFila.objects.vigentes().filter(mes=inicio)
              .values("producto_id").annotate(importe=Sum("importe"), unidades=Sum("unidades"))}

    productos = Producto.objects.filter(inactivo_mapi=False).select_related("marca")
    if division:
        productos = productos.filter(division=division)
    if familia:
        productos = productos.filter(familia=familia)
    if marca:
        productos = productos.filter(marca_id=marca)
    filas = []
    for p in productos:
        st = stock.get(p.pk)
        m = mov_mes.get(p.pk, {})
        v = ventas.get(p.pk)
        if not st and not m and not v:
            continue
        unidades_stock = st[0] if st else CERO
        valor = st[1] if st else None
        vendido_mov = (m.get("vendido") or CERO) - (m.get("devuelto") or CERO)
        vendido = v["unidades"] if v else vendido_mov
        importe = v["importe"] if v else None
        diario = (vendido_mov / dias_mes) if dias_mes and vendido_mov > 0 else None
        dias_inv = (unidades_stock / diario).quantize(Decimal("0.1")) if diario else None
        ultimo = ultimos.get(p.pk)
        sin_mov = (referencia - ultimo).days if ultimo else None
        costo_u = (valor / unidades_stock) if valor and unidades_stock > 0 else None
        precio_u = (importe / vendido) if importe and vendido else None
        margen = ((precio_u - costo_u) / precio_u * 100).quantize(DOS) if precio_u and costo_u else None
        filas.append({
            "p": p, "stock": unidades_stock, "valor": valor, "vendido": vendido, "importe": importe,
            "kg": (vendido * p.peso_unitario_kg).quantize(Decimal("0.001")) if p.peso_unitario_kg is not None else None,
            "devuelto": m.get("devuelto") or CERO, "comprado": m.get("comprado") or CERO,
            "diario": diario.quantize(DOS) if diario else None, "dias_inventario": dias_inv,
            "rotacion": (vendido_mov / unidades_stock).quantize(DOS) if unidades_stock > 0 and vendido_mov > 0 else None,
            "ultimo_mov": ultimo, "dias_sin_mov": sin_mov,
            "sin_mov_desde_inicio": ultimo is None and primer_mov is not None,
            "margen": margen,
            "sin_movimiento": (sin_mov is not None and sin_mov >= config.dias_sin_movimiento)
            or (ultimo is None and unidades_stock > 0 and primer_mov is not None
                and (referencia - primer_mov).days >= config.dias_sin_movimiento),
            "pocos_dias": dias_inv is not None and dias_inv < config.dias_pocos_inventario,
        })
    return {"filas": filas, "referencia": referencia, "fecha_stock": fecha_stock, "dias_mes": dias_mes,
            "ultimo_mov": ultimo_mov, "config": config, "inicio": inicio, "fin": fin}


def stock_que_preocupa():
    """RF-09: sin movimiento en N días y con menos de M días de inventario (mes del último movimiento)."""
    ultimo = MovimientoFila.objects.vigentes().aggregate(f=Max("fecha"))["f"]
    if ultimo is None:
        return None
    datos = indicadores(ultimo.replace(day=1))
    sin_mov = [f for f in datos["filas"] if f["sin_movimiento"] and f["stock"] > 0]
    pocos = sorted((f for f in datos["filas"] if f["pocos_dias"]), key=lambda f: f["dias_inventario"])
    return {"sin_movimiento": len(sin_mov), "pocos_dias": len(pocos), "peores": pocos[:5],
            "mes": ultimo.replace(day=1), "config": datos["config"], "referencia": datos["referencia"]}


def meses_disponibles():
    from apps.ventas.servicios import meses_con_ventas

    meses = set(meses_con_ventas())
    meses |= {d.replace(day=1) for d in MovimientoFila.objects.vigentes().dates("fecha", "month")}
    return sorted(meses, reverse=True)


__all__ = ["estado_cargas", "ventas_del_mes", "discrepancias", "bonificaciones_resumen", "precios_resumen",
           "indicadores", "stock_que_preocupa", "meses_disponibles"]
