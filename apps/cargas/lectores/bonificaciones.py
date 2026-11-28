"""Lector del informe de bonificaciones entregadas (tarea 3.2).

Lo envía Molitalia a Ana; no sale de ICON. Es una página HTML con extensión .xls.
Arriba trae «FECHA INICIAL:: / FECHA FINAL::» y luego una fila por factura y producto
regalado. La mecánica (DTS…) viene en la columna «Descripcion DTS».
Llave de cada fila: factura + código de producto + mecánica.
"""

import re
from decimal import Decimal

from apps.core.texto import a_decimal, codigo_limpio
from apps.inventario.models import BonificacionEntregada, Bodega

from .base import Analisis, celda, texto
from .movimientos import _fecha
from .rango import aplicar_reemplazo, rango_de_filas, vista_previa_rango


def _fechas_encabezado(tabla, fila_encabezado):
    desde = hasta = None
    for i in range(fila_encabezado):
        valores = [texto(v) for v in tabla.iloc[i].tolist()]
        for j, v in enumerate(valores):
            etiqueta = v.upper()
            siguiente = next((x for x in valores[j + 1:] if x), "")
            try:
                if etiqueta.startswith("FECHA INICIAL"):
                    desde = _fecha(siguiente)
                elif etiqueta.startswith("FECHA FINAL"):
                    hasta = _fecha(siguiente)
            except ValueError:
                continue
    return desde, hasta


def analizar(tabla, fila_encabezado, mapa, nombre_archivo) -> Analisis:
    res = Analisis(periodo_editable=False)
    bodegas = set(Bodega.objects.values_list("codigo", flat=True))
    vistos = set()
    for i in range(fila_encabezado + 1, len(tabla)):
        valores = tabla.iloc[i].tolist()
        codigo = codigo_limpio(celda(valores, mapa, "codigo"))
        factura = texto(celda(valores, mapa, "factura"))
        if not codigo and not factura:
            continue
        res.filas_leidas += 1
        fila_excel = i + 1
        if not codigo.isdigit():
            res.rechazadas.append({"fila": fila_excel, "motivo": f"El código de producto «{codigo}» no es solo dígitos."})
            continue
        bodega = re.split(r"\s*-\s*", texto(celda(valores, mapa, "bodega")), maxsplit=1)[0].strip()
        if bodega not in bodegas:
            res.rechazadas.append({"fila": fila_excel, "motivo": f"La bodega «{bodega}» no es una de las 3 bodegas de Mapi."})
            continue
        mecanica = texto(celda(valores, mapa, "mecanica")).upper()
        if not re.fullmatch(r"DTS\d+", mecanica):
            res.rechazadas.append({"fila": fila_excel, "motivo": f"La mecánica «{mecanica}» no tiene la forma DTS0000."})
            continue
        try:
            fecha = _fecha(celda(valores, mapa, "fecha"))
            unidades = a_decimal(celda(valores, mapa, "unidades")) or Decimal(0)
        except ValueError as error:
            res.rechazadas.append({"fila": fila_excel, "motivo": str(error).capitalize() + "."})
            continue
        llave = (factura, codigo, mecanica)
        if llave in vistos:
            res.rechazadas.append({"fila": fila_excel, "motivo": f"Repetida: factura {factura}, producto {codigo}, {mecanica}."})
            continue
        vistos.add(llave)
        res.filas.append({
            "fila": fila_excel, "codigo": codigo, "nombre": texto(celda(valores, mapa, "nombre")), "bodega": bodega,
            "fecha": fecha, "factura": factura, "mecanica": mecanica, "unidades": unidades,
            "ruta": texto(celda(valores, mapa, "ruta")), "vendedor": texto(celda(valores, mapa, "vendedor")),
            "cliente_codigo": texto(celda(valores, mapa, "cliente_codigo")), "cliente": texto(celda(valores, mapa, "cliente")),
        })
    desde, hasta = _fechas_encabezado(tabla, fila_encabezado)
    if desde and hasta:
        res.periodo_desde, res.periodo_hasta = desde, hasta
        res.periodo_origen = "Encabezado «FECHA INICIAL / FECHA FINAL»"
        fuera = [f["fila"] for f in res.filas if not (desde <= f["fecha"] <= hasta)]
        if fuera:
            res.avisos.append(f"{len(fuera)} fila(s) tienen fecha fuera del rango del encabezado.")
    else:
        res.periodo_desde, res.periodo_hasta = rango_de_filas(res.filas)
        res.periodo_origen = "Fechas de las filas (el archivo no trae encabezado de fechas)"
    return res


def vista_previa(carga, analisis, desde, hasta):
    return vista_previa_rango(carga, analisis, BonificacionEntregada, desde, hasta)


def aplicar(carga, analisis, desde, hasta, previa):
    from apps.catalogo.servicios import asegurar_productos

    productos = asegurar_productos({f["codigo"]: f["nombre"] for f in analisis.filas}, carga)
    aplicar_reemplazo(carga, BonificacionEntregada, desde, hasta, previa["bodegas"], previa["anteriores"])
    bodegas = {b.codigo: b for b in Bodega.objects.all()}
    BonificacionEntregada.objects.bulk_create([
        BonificacionEntregada(carga=carga, producto=productos[f["codigo"]], bodega=bodegas[f["bodega"]],
                              fecha=f["fecha"], factura=f["factura"][:40], mecanica=f["mecanica"],
                              ruta=f["ruta"][:40], vendedor=f["vendedor"][:120],
                              cliente_codigo=f["cliente_codigo"][:40], cliente=f["cliente"][:200],
                              unidades=f["unidades"], fila_excel=f["fila"])
        for f in analisis.filas
    ], batch_size=1000)
    return previa["anteriores"], []
