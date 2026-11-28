"""Precios (RF-23 a RF-25 y RF-08).

- La lista que rige en una fecha es, para cada código, el precio de la vigencia más
  reciente que no pase de esa fecha (las listas llegan en varios archivos).
- Variación: contra el precio anterior del mismo código, por unidad y con IGV.
- Verificación: el importe de ventas de ICON viene sin IGV; se le suma el IGV y se
  compara por unidad con el precio de referencia elegido en Configuración (sugerido de la
  lista, o precio DIM + margen) y con el precio DIM, que es
  lo que paga el distribuidor: vender por debajo de ese precio es vender a pérdida).
"""

import calendar
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Max, Sum

from apps.catalogo.models import Producto
from apps.core.models import Configuracion

from .models import PrecioLista

CERO = Decimal(0)
CENT = Decimal("0.01")


def vigencias():
    return list(PrecioLista.objects.vigentes().values_list("vigencia", flat=True).distinct().order_by("-vigencia"))


def precios_al(fecha, codigos=None):
    """{código: PrecioLista} con la lista que rige en esa fecha."""
    qs = PrecioLista.objects.vigentes().filter(vigencia__lte=fecha)
    if codigos is not None:
        qs = qs.filter(codigo__in=codigos)
    ultimas = dict(qs.values("codigo").annotate(v=Max("vigencia")).values_list("codigo", "v"))
    resultado = {}
    for p in qs.filter(vigencia__in=set(ultimas.values())).order_by("vigencia", "carga_id"):
        if ultimas.get(p.codigo) == p.vigencia:
            resultado[p.codigo] = p
    return resultado


def _pct(nuevo, viejo):
    if not viejo:
        return None
    return ((nuevo - viejo) / viejo * 100).quantize(CENT, ROUND_HALF_UP)


def lista(fecha):
    """Filas de la lista que rige en `fecha`, con su variación frente al precio anterior."""
    igv = Configuracion.actual().igv_pct
    actuales = precios_al(fecha)
    productos = Producto.objects.in_bulk(list(actuales), field_name="codigo")
    historia = defaultdict(list)
    for h in PrecioLista.objects.vigentes().filter(codigo__in=list(actuales)).order_by("vigencia", "carga_id"):
        historia[h.codigo].append(h)
    filas = []
    for codigo, p in actuales.items():
        anterior = next((h for h in reversed(historia[codigo]) if h.vigencia < p.vigencia), None)
        unitario = p.unitario(igv)
        previo = anterior.unitario(igv) if anterior else None
        filas.append({
            "p": p, "producto": productos.get(codigo), "unitario": unitario,
            "unitario_sin_igv": p.unitario(igv, con_igv=False), "sugerido": p.sugerido_unitario(igv),
            "anterior": previo, "anterior_vigencia": anterior.vigencia if anterior else None,
            "variacion": (unitario - previo) if previo is not None else None,
            "variacion_pct": _pct(unitario, previo) if previo is not None else None,
        })
    filas.sort(key=lambda f: (f["p"].categoria, f["p"].descripcion))
    return filas


def resumen_variacion(fecha):
    """RF-08: cuántos subieron, cuántos bajaron y las 5 variaciones más grandes."""
    filas = [f for f in lista(fecha) if f["variacion"] is not None and f["p"].vigencia == fecha]
    subieron = [f for f in filas if f["variacion"] > 0]
    bajaron = [f for f in filas if f["variacion"] < 0]
    mayores = sorted((f for f in filas if f["variacion"]), key=lambda f: -abs(f["variacion_pct"]))[:5]
    return {"subieron": len(subieron), "bajaron": len(bajaron), "iguales": len(filas) - len(subieron) - len(bajaron),
            "mayores": mayores}


class Estado:
    OK = "ok"
    SIN_PRECIO = "sin_precio"
    BAJO_COSTO = "bajo_costo"
    BAJO = "bajo"
    ALTO = "alto"

    TEXTOS = {
        OK: "Dentro de la tolerancia",
        SIN_PRECIO: "Sin precio en la lista del mes",
        BAJO_COSTO: "Debajo del precio DIM (a pérdida)",
        BAJO: "Debajo del precio de referencia",
        ALTO: "Encima del precio de referencia",
    }
    COLOR = {OK: "verde", SIN_PRECIO: "ambar", BAJO_COSTO: "rojo", BAJO: "rojo", ALTO: "ambar"}
    GRAVEDAD = {BAJO_COSTO: 0, SIN_PRECIO: 1, BAJO: 2, ALTO: 3, OK: 4}


def fin_de_mes(mes):
    return date(mes.year, mes.month, calendar.monthrange(mes.year, mes.month)[1])


def verificar_ventas(mes):
    """RF-25: precio vendido (con IGV) contra la lista del mes, producto por producto."""
    from apps.ventas.models import VentaFila

    config = Configuracion.actual()
    igv, tolerancia = config.igv_pct, config.tolerancia_precio_pct
    factor_igv = 1 + igv / 100
    usar_dim = config.precio_referencia == "dim"
    factor_margen = 1 + config.margen_sobre_dim_pct / 100
    ventas = (VentaFila.objects.vigentes().filter(mes=mes, unidades__gt=0)
              .values("producto").annotate(importe=Sum("importe"), unidades=Sum("unidades")))
    productos = Producto.objects.in_bulk([v["producto"] for v in ventas])
    lista_mes = precios_al(fin_de_mes(mes), [p.codigo for p in productos.values()])
    por_vendedor = defaultdict(list)
    for v in (VentaFila.objects.vigentes().filter(mes=mes, unidades__gt=0)
              .values_list("producto", "vendedor", "importe", "unidades")):
        por_vendedor[v[0]].append(v[1:])
    filas = []
    for v in ventas:
        producto = productos[v["producto"]]
        vendido = (v["importe"] / v["unidades"] * factor_igv).quantize(Decimal("0.0001"), ROUND_HALF_UP)
        p = lista_mes.get(producto.codigo)
        fila = {"producto": producto, "unidades": v["unidades"], "importe": v["importe"], "vendido": vendido,
                "lista": p, "dim": None, "sugerido": None, "referencia": None, "diferencia_pct": None,
                "vendedores_bajo": 0}
        if p is None:
            fila["estado"] = Estado.SIN_PRECIO
        else:
            fila["dim"] = p.unitario(igv)
            fila["sugerido"] = p.sugerido_unitario(igv)
            if usar_dim or not fila["sugerido"]:
                referencia = (fila["dim"] * factor_margen).quantize(Decimal("0.0001"), ROUND_HALF_UP)
            else:
                referencia = fila["sugerido"]
            fila["referencia"] = referencia
            fila["diferencia_pct"] = _pct(vendido, referencia)
            if vendido < fila["dim"] * (1 - tolerancia / 100):
                fila["estado"] = Estado.BAJO_COSTO
            elif fila["diferencia_pct"] < -tolerancia:
                fila["estado"] = Estado.BAJO
            elif fila["diferencia_pct"] > tolerancia:
                fila["estado"] = Estado.ALTO
            else:
                fila["estado"] = Estado.OK
            limite = referencia * (1 - tolerancia / 100)
            fila["vendedores_bajo"] = sum(1 for _, imp, un in por_vendedor[producto.pk]
                                          if imp / un * factor_igv < limite)
        fila["estado_texto"] = Estado.TEXTOS[fila["estado"]]
        fila["color"] = Estado.COLOR[fila["estado"]]
        filas.append(fila)
    filas.sort(key=lambda f: (Estado.GRAVEDAD[f["estado"]], f["diferencia_pct"] or CERO, -f["importe"]))
    conteo = defaultdict(int)
    for f in filas:
        conteo[f["estado"]] += 1
    nombre_ref = (f"precio DIM + {config.margen_sobre_dim_pct.normalize():f}% de margen" if usar_dim
                  else "precio sugerido")
    return {"filas": filas, "conteo": dict(conteo), "tolerancia": tolerancia, "igv": igv,
            "referencia_nombre": nombre_ref,
            "lista_al": fin_de_mes(mes), "hay_lista": bool(lista_mes)}


def detalle_vendedores(mes, producto):
    """Precio vendido por cada vendedor de un producto en el mes (con IGV)."""
    from apps.ventas.models import VentaFila

    factor_igv = 1 + Configuracion.actual().igv_pct / 100
    filas = (VentaFila.objects.vigentes().filter(mes=mes, producto=producto, unidades__gt=0)
             .values("vendedor").annotate(importe=Sum("importe"), unidades=Sum("unidades")).order_by("vendedor"))
    return [{**f, "vendido": (f["importe"] / f["unidades"] * factor_igv).quantize(Decimal("0.0001"))} for f in filas]
