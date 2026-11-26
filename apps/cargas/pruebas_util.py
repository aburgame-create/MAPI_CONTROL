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
