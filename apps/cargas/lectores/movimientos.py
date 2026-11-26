"""Lector del reporte de movimientos de inventario de ICON (tarea 3.1).

Aunque termina en .xls, es una página HTML. Columnas: Producto, Nombre, Nº Documento,
Bodega, Nombre Bodega, Fecha, Ingresos, Egresos, Translados, Tipo Detalle, Salidas,
Tipo Detalle, Devolucion, Tipo Detalle y el saldo acumulado al final (sin título).
Clasificación (RF-16):
- SALDO INI → saldo inicial
- Ingresos → compra (casi siempre con documento «0» o la factura del proveedor)
- Egresos → egreso (ajuste o merma)
- Translados → traslado (+ entra, − sale)
- Salidas (FACTURACION / VENTA) → venta
- Devolucion (NOTA CREDITO) → devolución
Entre producto y producto hay filas de subtotal sin código: se ignoran.
"""

from datetime import date, datetime
from decimal import Decimal

from apps.core.texto import a_decimal, codigo_limpio
from apps.inventario.models import Bodega, MovimientoFila, TipoMovimiento

from .base import Analisis, celda, texto
from .rango import aplicar_reemplazo, rango_de_filas, vista_previa_rango

CERO = Decimal(0)


def _fecha(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    s = texto(valor)[:10]
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, formato).date()
        except ValueError:
            continue
    raise ValueError(f"«{valor}» no es una fecha")


def analizar(tabla, fila_encabezado, mapa, nombre_archivo) -> Analisis:
    res = Analisis(periodo_editable=False)
    bodegas = set(Bodega.objects.values_list("codigo", flat=True))
    # La columna del saldo no tiene título: es la última columna del encabezado.
    col_saldo = tabla.shape[1] - 1
    for i in range(fila_encabezado + 1, len(tabla)):
        valores = tabla.iloc[i].tolist()
        codigo = codigo_limpio(celda(valores, mapa, "codigo"))
        if not codigo:
            continue  # subtotales y filas vacías
        res.filas_leidas += 1
        fila_excel = i + 1
        if not codigo.isdigit():
            res.rechazadas.append({"fila": fila_excel, "motivo": f"El código «{codigo}» no es solo dígitos."})
            continue
        bodega = codigo_limpio(celda(valores, mapa, "bodega"))
        if bodega not in bodegas:
            res.rechazadas.append({"fila": fila_excel, "motivo": f"La bodega «{bodega}» no es una de las 3 bodegas de Mapi."})
            continue
        try:
            fecha = _fecha(celda(valores, mapa, "fecha"))
            ingresos = a_decimal(celda(valores, mapa, "ingresos")) or CERO
            egresos = a_decimal(celda(valores, mapa, "egresos")) or CERO
            traslados = a_decimal(celda(valores, mapa, "traslados")) or CERO
            salidas = a_decimal(celda(valores, mapa, "salidas")) or CERO
            devolucion = a_decimal(celda(valores, mapa, "devolucion")) or CERO
            saldo = a_decimal(valores[col_saldo]) if col_saldo < len(valores) else None
        except ValueError as error:
            res.rechazadas.append({"fila": fila_excel, "motivo": str(error).capitalize() + "."})
            continue
        documento = texto(celda(valores, mapa, "documento"))
        detalles = [texto(valores[j]) for j in mapa.get("_detalles", []) if j < len(valores)]
        base = {"fila": fila_excel, "codigo": codigo, "nombre": texto(celda(valores, mapa, "nombre")),
                "bodega": bodega, "fecha": fecha, "documento": documento, "saldo": saldo}
        movimientos = []
        if documento.upper().startswith("SALDO INI"):
            movimientos.append((TipoMovimiento.SALDO_INICIAL, ingresos, CERO, "SALDO INI"))
        else:
            if ingresos:
                movimientos.append((TipoMovimiento.COMPRA, ingresos, CERO, "MOV. INVENTARIO"))
            if egresos:
                movimientos.append((TipoMovimiento.EGRESO, CERO, egresos, "MOV. INVENTARIO"))
            if traslados:
                movimientos.append((TipoMovimiento.TRASLADO, max(traslados, CERO), max(-traslados, CERO), "TRASLADO"))
            if salidas:
                movimientos.append((TipoMovimiento.VENTA, CERO, salidas, "FACTURACION"))
            if devolucion:
                movimientos.append((TipoMovimiento.DEVOLUCION, devolucion, CERO, "NOTA CREDITO"))
        if not movimientos:
            # Filas en 0 (por ejemplo un movimiento anulado): se guardan como egreso de 0 para no perderlas.
            movimientos.append((TipoMovimiento.EGRESO, CERO, CERO, " ".join(d for d in detalles if d)[:40]))
        for n, (tipo, entrada, salida, detalle) in enumerate(movimientos):
            res.filas.append({**base, "tipo": tipo, "entrada": entrada, "salida": salida, "detalle": detalle,
                              "saldo": saldo if n == len(movimientos) - 1 else None})
    res.periodo_desde, res.periodo_hasta = rango_de_filas(res.filas)
    res.periodo_origen = "Fechas de las filas del archivo"
    if not res.filas:
        res.periodo_obligatorio = True
    return res


def preparar_mapa(tabla, fila, mapa):
    """Las tres columnas «Tipo Detalle» se repiten: se guardan sus posiciones."""
    from ..lectura import normalizar_columna

    mapa = dict(mapa)
    mapa["_detalles"] = [j for j, v in enumerate(tabla.iloc[fila].tolist()) if normalizar_columna(v) == "tipo detalle"]
    return mapa


def vista_previa(carga, analisis, desde, hasta):
    return vista_previa_rango(carga, analisis, MovimientoFila, desde, hasta)


def aplicar(carga, analisis, desde, hasta, previa):
    from apps.catalogo.servicios import asegurar_productos

    productos = asegurar_productos({f["codigo"]: f["nombre"] for f in analisis.filas}, carga)
    aplicar_reemplazo(carga, MovimientoFila, desde, hasta, previa["bodegas"], previa["anteriores"])
    bodegas = {b.codigo: b for b in Bodega.objects.all()}
    MovimientoFila.objects.bulk_create([
        MovimientoFila(carga=carga, producto=productos[f["codigo"]], bodega=bodegas[f["bodega"]], fecha=f["fecha"],
                       documento=f["documento"][:40], tipo=f["tipo"], detalle_icon=f["detalle"][:40],
                       entrada=f["entrada"], salida=f["salida"], saldo_icon=f["saldo"], fila_excel=f["fila"])
        for f in analisis.filas
    ], batch_size=2000)
    return previa["anteriores"], []
