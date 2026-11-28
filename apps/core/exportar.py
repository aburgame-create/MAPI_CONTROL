"""Exportar cualquier lista a Excel (.xlsx) con encabezado en negrita y filtros."""

from datetime import datetime
from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


def respuesta_excel(nombre_archivo: str, titulo_hoja: str, encabezados: list[str], filas) -> HttpResponse:
    libro = Workbook()
    hoja = libro.active
    hoja.title = titulo_hoja[:31]
    hoja.append(encabezados)
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="2E7D32")
    anchos = [len(str(e)) for e in encabezados]
    for fila in filas:
        valores = []
        for v in fila:
            if isinstance(v, datetime):
                v = timezone.localtime(v).replace(tzinfo=None) if timezone.is_aware(v) else v
            valores.append(v)
        hoja.append(valores)
        for i, v in enumerate(valores):
            anchos[i] = min(max(anchos[i], len(str(v)) if v is not None else 0), 60)
        for celda in hoja[hoja.max_row]:
            if isinstance(celda.value, datetime):
                celda.number_format = "dd/mm/yyyy hh:mm"
    for i, ancho in enumerate(anchos, start=1):
        hoja.column_dimensions[get_column_letter(i)].width = ancho + 2
    hoja.freeze_panes = "A2"
    hoja.auto_filter.ref = hoja.dimensions
    salida = BytesIO()
    libro.save(salida)
    respuesta = HttpResponse(
        salida.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre_archivo}"'
    return respuesta
