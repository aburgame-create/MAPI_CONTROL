"""Periodo de los datos: a qué fechas corresponde el archivo (no cuándo se subió)."""

import re
from datetime import date, timedelta

from django.utils import timezone

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}


def fecha_desde_nombre(nombre: str):
    """«STOCK 16-11-2026.xlsx» → date(2026, 11, 16). También 16_11_2026, 16.11.2026 y 2026-11-16."""
    nombre = nombre or ""
    for patron, orden in ((r"(?<!\d)(\d{1,2})[-_. ](\d{1,2})[-_. ](\d{4})(?!\d)", "dma"),
                          (r"(?<!\d)(\d{4})[-_. ](\d{1,2})[-_. ](\d{1,2})(?!\d)", "amd")):
        for m in re.finditer(patron, nombre):
            a, b, c = (int(x) for x in m.groups())
            try:
                return date(c, b, a) if orden == "dma" else date(a, b, c)
            except ValueError:
                continue
    return None


def mes_desde_nombre(nombre: str):
    """«01_ENERO.xlsx» → número de mes (1). El año se pide confirmar."""
    texto = (nombre or "").lower()
    for nombre_mes, numero in MESES.items():
        if nombre_mes in texto:
            return numero
    return None


def avisos_periodo(desde, hasta=None, fecha_nombre=None):
    avisos = []
    hoy = timezone.localdate()
    hasta = hasta or desde
    if desde is None:
        return avisos
    if hasta > hoy:
        avisos.append("El periodo está en el futuro. Revisa la fecha.")
    if desde < hoy - timedelta(days=365):
        avisos.append("El periodo es de hace más de 12 meses. Revisa que sea el archivo correcto.")
    if fecha_nombre and not (desde <= fecha_nombre <= hasta):
        avisos.append(f"La fecha elegida no coincide con la del nombre del archivo ({fecha_nombre:%d/%m/%Y}).")
    return avisos
