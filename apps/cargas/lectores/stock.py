"""Lector del consolidado de inventario (stock) de ICON (tarea 2.4).

Una fila por producto y bodega. Detalles del formato real:
- Los números vienen como texto con comas («11,786.00») y hay una fila final «Total».
- «Kg» en realidad son gramos (14 unidades de 252 g = 3,528).
- «Valor» es el stock al costo; en Mermas viene en 0.
- No trae fecha dentro: se toma del nombre del archivo o se pide al subir.
"""

from collections import defaultdict
from decimal import Decimal

from apps.core.texto import a_decimal, codigo_limpio, factor_desde_nombre, peso_desde_nombre
from apps.inventario.models import Bodega

from ..periodo import fecha_desde_nombre
from .base import Analisis


def _texto(v):
    if v is None:
        return ""
    s = str(v).strip()
    return "" if s.lower() == "nan" else s


def analizar(tabla, fila_encabezado, mapa, nombre_archivo) -> Analisis:
    res = Analisis()
    bodegas = {b.codigo: b for b in Bodega.objects.all()}
    vistos = set()
    for i in range(fila_encabezado + 1, len(tabla)):
        fila_excel = i + 1
        valores = tabla.iloc[i].tolist()

        def celda(campo):
            j = mapa.get(campo)
            return valores[j] if j is not None and j < len(valores) else None

        codigo = codigo_limpio(celda("codigo"))
        nombre = _texto(celda("nombre"))
        if not codigo and not nombre:
            continue  # fila vacía
        if codigo.lower().startswith("total"):
            continue  # fila final de totales
        res.filas_leidas += 1
        if not codigo.isdigit():
            res.rechazadas.append({"fila": fila_excel, "motivo": f"El código «{codigo}» no es solo dígitos."})
            continue
        if not nombre:
            res.rechazadas.append({"fila": fila_excel, "motivo": f"El producto {codigo} no tiene nombre."})
            continue
        cod_bodega = codigo_limpio(celda("bodega"))
        if cod_bodega not in bodegas:
            res.rechazadas.append({"fila": fila_excel,
                                   "motivo": f"La bodega «{cod_bodega}» no es una de las 3 bodegas de Mapi."})
            continue
        try:
            unidades = a_decimal(celda("unidades"))
            cajas = a_decimal(celda("cajas"))
            picos = a_decimal(celda("picos"))
            valor = a_decimal(celda("valor"))
            gramos = a_decimal(celda("gramos"))
        except ValueError as error:
            res.rechazadas.append({"fila": fila_excel, "motivo": str(error).capitalize() + "."})
            continue
        if unidades is None:
            res.rechazadas.append({"fila": fila_excel, "motivo": "La columna Unidades está vacía."})
            continue
        llave = (cod_bodega, codigo)
        if llave in vistos:
            res.rechazadas.append({"fila": fila_excel,
                                   "motivo": f"Repetida: el producto {codigo} ya aparece antes en la bodega {cod_bodega}."})
            continue
        vistos.add(llave)
        marca = _texto(celda("marca_icon"))
        res.filas.append({
            "fila": fila_excel, "codigo": codigo, "nombre": nombre, "marca_icon": marca,
            "bodega": cod_bodega, "unidades": str(unidades),
            "cajas": str(cajas) if cajas is not None else None,
            "picos": str(picos) if picos is not None else None,
            "valor": str(valor) if valor is not None else None,
            "peso_kg": str((gramos / 1000).quantize(Decimal("0.001"))) if gramos is not None else None,
        })
        if unidades < 0:
            res.avisos.append(f"Fila {fila_excel}: el producto {codigo} tiene stock negativo ({unidades}).")

    fecha = fecha_desde_nombre(nombre_archivo)
    if fecha:
        res.periodo_desde = res.periodo_hasta = fecha
        res.periodo_origen = "Tomada del nombre del archivo"
    else:
        res.periodo_obligatorio = True
        res.periodo_origen = "El archivo no trae fecha: elige el día del stock"
    return res


def derivar_factor_y_peso(filas_producto):
    """Del stock de ICON se deduce el factor de empaque ((unidades - picos) / cajas)
    y el peso por unidad (gramos / unidades). Devuelve (factor o None, peso en kg o None)."""
    factores = set()
    pesos = []
    for f in filas_producto:
        u = Decimal(f["unidades"])
        cajas = Decimal(f["cajas"]) if f.get("cajas") else None
        picos = Decimal(f["picos"]) if f.get("picos") else Decimal(0)
        if cajas and cajas > 0:
            factor = (u - picos) / cajas
            if factor == factor.to_integral_value() and factor > 0:
                factores.add(int(factor))
            else:
                factores.add(None)
        if f.get("peso_kg") and u > 0 and Decimal(f["peso_kg"]) > 0:
            pesos.append(Decimal(f["peso_kg"]) / u)
    factor = factores.pop() if len(factores) == 1 else None
    peso = (sum(pesos) / len(pesos)).quantize(Decimal("0.0001")) if pesos else None
    return factor, peso


def agrupar_por_producto(filas):
    grupos = defaultdict(list)
    for f in filas:
        grupos[f["codigo"]].append(f)
    return grupos


def sugerencias_desde_nombre(nombre):
    return factor_desde_nombre(nombre), peso_desde_nombre(nombre)
