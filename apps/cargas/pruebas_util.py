"""Excel de prueba con datos inventados (nunca datos reales de la empresa)."""

import io

from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook

ENCABEZADO_STOCK = ["Codigo articulo", "Nombre articulo", "Marca articulo", "Codigo bodega", "Nombre bodega",
                    "Unidades", "Caja", "Picos", "Valor", "Kg", "und x display"]

FILAS_STOCK = [
    # Igual que ICON: números como texto con comas, Kg en gramos.
    [900001, "CARAMELOS PRUEBA 25 X 252 GR", "0185 - DULCERA", "01", "BODEGA PRINCIPAL", "278.00", 11, "3.00", "1,214.86", 70056, None],
    [900001, "CARAMELOS PRUEBA 25 X 252 GR", "0185 - DULCERA", "0003", "BODEGA - MERMAS", "14.00", "0", "14.00", "0.00", 3528, None],
    [900002, "GALLETA ENSAYO FRESA 16X6X32GR", "103 - GALLETERA", "01", "BODEGA PRINCIPAL", "1,250.00", 13, "2.00", "3,100.50", 240000, None],
    [900003, "FIDEO MUESTRA 12X1 KG", "107 - PASTAS DEMO", "01", "BODEGA PRINCIPAL", "1.00", "0", "1.00", "2.71", 1000, None],
    [900004, "GOMAS EJEMPLO 12X90GR", None, "004", "ALMACEN BONIFICACION", "30.00", "0", "30.00", "45.00", 2700, None],
]


def libro_stock(filas=None, encabezado=None, extra_filas=0):
    wb = Workbook()
    ws = wb.active
    ws.title = "Informe"
    ws.append(encabezado or ENCABEZADO_STOCK)
    for fila in (FILAS_STOCK if filas is None else filas):
        ws.append(fila)
    for i in range(extra_filas):
        ws.append([800000 + i, f"PRODUCTO RELLENO {i} 10X100GR", None, "01", "BODEGA PRINCIPAL", "10.00", 1, "0", "1.00", 1000, None])
    ws.append([None] * 11)
    ws.append(["Total", 8, 1573362.01])
    salida = io.BytesIO()
    wb.save(salida)
    return salida.getvalue()


def archivo(contenido, nombre="CONSOLIDADO 16-11-2026.xlsx"):
    return SimpleUploadedFile(nombre, contenido,
                              content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def html_stock():
    filas = "".join(
        "<tr>" + "".join(f"<td>{'' if v is None else v}</td>" for v in fila) + "</tr>" for fila in FILAS_STOCK)
    cab = "".join(f"<th>{c}</th>" for c in ENCABEZADO_STOCK)
    return f"<html><body><table><tr>{cab}</tr>{filas}</table></body></html>".encode("cp1252")


ENCABEZADO_MOV = ["Producto", "Nombre", "Nº Documento", "Bodega", "Nombre Bodega", "Fecha", "Ingresos", "Egresos",
                  "Translados", "Tipo Detalle", "Salidas", "Tipo Detalle", "Devolucion", "Tipo Detalle", ""]


def fila_mov(codigo, doc, fecha, ingresos="", egresos="", traslados="", salidas="", devolucion="", saldo="",
             bodega="01", nombre="CARAMELOS PRUEBA 25 X 252 GR"):
    det1 = "SALDO INI" if doc == "SALDO INI" else ("FACTURACION" if salidas else ("MOV. INVENTARIO" if (ingresos or egresos or traslados) else ""))
    return [codigo, nombre, doc, bodega, "BODEGA PRINCIPAL", fecha, ingresos, egresos, traslados, det1,
            salidas, "VENTA" if salidas else ("NOTA CREDITO" if devolucion else ""), devolucion,
            "DEVOLUCION" if devolucion else "", saldo]


def movimientos_basicos():
    """Saldo 100; compra 50; 3 ventas; 1 devolución; traslado a mermas. Saldo final 100+50-10-5-20+2-4 = 113."""
    return [
        fila_mov("900001", "SALDO INI", "2026-10-31", ingresos="100", saldo="100"),
        fila_mov("900001", "0", "2026-11-02", ingresos="50", saldo="150"),
        fila_mov("900001", "B103-1", "2026-11-03", salidas="10", saldo="140"),
        fila_mov("900001", "F103-2", "2026-11-04", salidas="5", saldo="135"),
        fila_mov("900001", "NTP3", "2026-11-05", salidas="20", saldo="115"),
        fila_mov("900001", "BN03-4", "2026-11-06", devolucion="2", saldo="117"),
        fila_mov("900001", "TR5", "2026-11-07", traslados="-4", saldo="113"),
        ["", "", "", "", "", "", "150", "0", "-4", "", "35", "", "2", "", ""],  # subtotal
    ]


def html_tabla(encabezado, filas, filas_antes=()):
    def tr(f, tag="td"):
        return "<tr>" + "".join(f"<{tag}>{'' if v is None else v}</{tag}>" for v in f) + "</tr>"
    cuerpo = "".join(tr(f) for f in filas_antes) + tr(encabezado, "th") + "".join(tr(f) for f in filas)
    return f"<html><body><table>{cuerpo}</table></body></html>".encode("cp1252")


def html_movimientos(filas=None):
    return html_tabla(ENCABEZADO_MOV, movimientos_basicos() if filas is None else filas)


ENCABEZADO_BONIF = ["Distribuidor", "Bodega", "No. Ruta", "Usuario", "Cod Cliente", "Cliente", "Fecha", "Factura",
                    "Codigo DTS", "Descripcion DTS", "Cod Producto", "Producto", "Movimiento", "Precio Unitario",
                    "Unidades", "IGV", "Monto Total", "Monto Total + IGV"]


def html_bonificaciones(filas=None, desde="2026-11-01", hasta="2026-11-09"):
    filas = filas if filas is not None else [
        ["DISTRIBUIDORA DEMO", "01 - BODEGA PRINCIPAL", "70001", "VENDEDOR DEMO", "1001", "CLIENTE DEMO", "2026-11-05",
         "B103-9", "1510", "DTS09999", "900001", "CARAMELOS PRUEBA 25 X 252 GR", "Bonificación", "0", "3", "18", "0", "0"],
    ]
    # Como en el archivo real: las fechas van en la misma tabla, encima del encabezado.
    fechas = [["FECHA INICIAL::", desde, "FECHA FINAL::", hasta] + [""] * 14]
    return html_tabla(ENCABEZADO_BONIF, filas, filas_antes=fechas)
