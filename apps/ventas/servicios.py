"""Peso vendido del mes (RF-18 a RF-20): unidades vendidas × peso por unidad."""

from collections import defaultdict
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook

from apps.cargas.models import Carga, EstadoCarga

from .models import VentaFila

CERO = Decimal(0)
MIL = Decimal("0.001")


def meses_con_ventas():
    return list(VentaFila.objects.vigentes().dates("mes", "month", order="DESC"))


def peso_vendido(mes, filtro=None):
    """Totales del mes por producto, división y vendedor, y lista de pendientes (sin peso).
    `filtro`: búsqueda, división, familia y marca (apps.core.filtros)."""
    from apps.core.filtros import activos, coincide

    filas = VentaFila.objects.vigentes().filter(mes=mes).select_related("producto")
    if filtro and activos(filtro):
        filas = [f for f in filas if coincide(f.producto, filtro)]
    por_producto = {}
    por_division = defaultdict(lambda: {"unidades": CERO, "importe": CERO, "kg": CERO})
    por_vendedor = defaultdict(lambda: {"unidades": CERO, "importe": CERO, "kg": CERO, "sin_peso": 0})
    total = {"unidades": CERO, "importe": CERO, "kg": CERO, "unidades_sin_peso": CERO}
    for f in filas:
        p = f.producto
        kg = (f.unidades * p.peso_unitario_kg).quantize(MIL) if p.peso_unitario_kg is not None else None
        d = por_producto.setdefault(p.pk, {"p": p, "unidades": CERO, "importe": CERO, "kg": CERO if kg is not None else None,
                                           "division": f.division})
        d["unidades"] += f.unidades
        d["importe"] += f.importe
        if kg is not None:
            d["kg"] += kg
        for grupo in (por_division[f.division or "Sin división"], por_vendedor[f.vendedor]):
            grupo["unidades"] += f.unidades
            grupo["importe"] += f.importe
            grupo["kg"] += kg or CERO
        if kg is None:
            por_vendedor[f.vendedor]["sin_peso"] += 1
            total["unidades_sin_peso"] += f.unidades
        total["unidades"] += f.unidades
        total["importe"] += f.importe
        total["kg"] += kg or CERO
    productos = sorted(por_producto.values(), key=lambda d: -(d["kg"] or CERO))
    pendientes = [d for d in productos if d["kg"] is None and d["unidades"]]
    return {
        "productos": productos,
        "divisiones": sorted(por_division.items(), key=lambda x: -x[1]["kg"]),
        "vendedores": sorted(por_vendedor.items(), key=lambda x: -x[1]["kg"]),
        "pendientes": sorted(pendientes, key=lambda d: -d["unidades"]),
        "total": total,
    }


def excel_para_ana(mes):
    """RF-20: el mismo Excel de ventas que se subió, con la columna PESO llena
    (en kilos o gramos, según Configuración).
    Devuelve (bytes, nombre, cantidad de filas sin peso)."""
    carga = Carga.objects.filter(tipo="ventas", estado=EstadoCarga.VIGENTE, periodo_desde=mes).first()
    if carga is None:
        return None, None, 0
    with carga.archivo.open("rb") as f:
        libro = load_workbook(BytesIO(f.read()))
    hoja = libro.active
    # Ubicar las columnas PESO y Cantidad neta en la fila de encabezados (la primera que las tenga)
    col_peso = fila_enc = None
    for fila in hoja.iter_rows(min_row=1, max_row=25):
        for c in fila:
            if str(c.value or "").strip().upper() == "PESO":
                col_peso, fila_enc = c.column, c.row
        if col_peso:
            break
    if col_peso is None:
        fila_enc = 1
        col_peso = hoja.max_column + 1
        hoja.cell(row=1, column=col_peso, value="PESO")
    from apps.core.models import Configuracion

    en_gramos = Configuracion.actual().unidad_peso_excel == "g"
    sin_peso = 0
    for v in VentaFila.objects.filter(carga=carga).select_related("producto"):
        celda = hoja.cell(row=v.fila_excel, column=col_peso)
        if v.producto.peso_unitario_kg is None:
            celda.value = None
            sin_peso += 1
        else:
            kg = (v.unidades * v.producto.peso_unitario_kg).quantize(MIL)
            celda.value = float(kg * 1000) if en_gramos else float(kg)
            celda.number_format = "#,##0" if en_gramos else "#,##0.000"
    salida = BytesIO()
    libro.save(salida)
    base = carga.nombre_archivo.rsplit(".", 1)[0]
    return salida.getvalue(), f"{base}_con_peso.xlsx", sin_peso
