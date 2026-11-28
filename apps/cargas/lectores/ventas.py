"""Lector del informe de ventas del mes de ICON (tarea 4.1).

Columnas: Vendedor, Categoria (= Familia), Linea (= División), CODIGO, Producto
(«801761 - TODINNO …»), Ventas (= importe), Presupuesto, Ejecución, Sku,
Cantidad neta (= unidades vendidas) y PESO (viene vacía; Mapi la llena).
No trae fecha dentro: el mes sale del nombre («01_ENERO») y el año se confirma.
Al final hay filas «Sub Total», «Total» y «-», que se ignoran.
"""

import re
from datetime import date
from decimal import Decimal

from django.utils import timezone

from apps.core.texto import a_decimal, codigo_limpio

from ..periodo import mes_desde_nombre
from .base import Analisis, celda, productos_nuevos_y_cambios, texto

IGNORAR = {"sub", "total", "subtotal", "sub total", "-"}


def sin_prefijo(valor):
    """«1 - ALIMENTOS» → «ALIMENTOS»; «016 - PANETONES ALIMENTOS» → «PANETONES ALIMENTOS»."""
    return re.sub(r"^\s*\d+\s*-\s*", "", texto(valor)).strip()


def _es_cero(valor):
    try:
        return not a_decimal(valor)
    except ValueError:
        return False


def analizar(tabla, fila_encabezado, mapa, nombre_archivo) -> Analisis:
    res = Analisis()
    vistos = set()
    for i in range(fila_encabezado + 1, len(tabla)):
        valores = tabla.iloc[i].tolist()
        codigo = codigo_limpio(celda(valores, mapa, "codigo"))
        vendedor = texto(celda(valores, mapa, "vendedor"))
        if not codigo or codigo.lower() in IGNORAR or (not vendedor and not codigo.isdigit()):
            continue
        if not vendedor and _es_cero(celda(valores, mapa, "importe")) and _es_cero(celda(valores, mapa, "unidades")):
            # Al final ICON lista el catálogo sin vendedor y con todo en cero: no son ventas.
            continue
        res.filas_leidas += 1
        fila_excel = i + 1
        if not codigo.isdigit():
            res.rechazadas.append({"fila": fila_excel, "motivo": f"El código «{codigo}» no es solo dígitos."})
            continue
        if not vendedor:
            res.rechazadas.append({"fila": fila_excel, "motivo": "Falta el vendedor."})
            continue
        try:
            importe = a_decimal(celda(valores, mapa, "importe")) or Decimal(0)
            unidades = a_decimal(celda(valores, mapa, "unidades")) or Decimal(0)
        except ValueError as error:
            res.rechazadas.append({"fila": fila_excel, "motivo": str(error).capitalize() + "."})
            continue
        llave = (vendedor, codigo)
        if llave in vistos:
            res.rechazadas.append({"fila": fila_excel, "motivo": f"Repetida: {vendedor} y el producto {codigo} ya aparecen antes."})
            continue
        vistos.add(llave)
        nombre = texto(celda(valores, mapa, "producto"))
        nombre = re.sub(rf"^\s*{codigo}\s*-\s*", "", nombre).strip() or nombre
        res.filas.append({
            "fila": fila_excel, "codigo": codigo, "nombre": nombre, "vendedor": vendedor,
            "division": sin_prefijo(celda(valores, mapa, "division")),
            "familia": sin_prefijo(celda(valores, mapa, "familia")),
            "importe": importe, "unidades": unidades,
        })
    mes = mes_desde_nombre(nombre_archivo)
    hoy = timezone.localdate()
    if mes:
        anio = hoy.year if mes <= hoy.month else hoy.year - 1
        res.periodo_desde = date(anio, mes, 1)
        res.periodo_origen = "Mes tomado del nombre del archivo; confirma el año"
    else:
        res.periodo_obligatorio = True
        res.periodo_origen = "El archivo no trae el mes: elige mes y año"
    return res


def vista_previa(carga, analisis, desde, hasta):
    from apps.ventas.models import VentaFila

    from ..models import Carga, EstadoCarga

    nuevos, _ = productos_nuevos_y_cambios(analisis.filas)
    anteriores = list(Carga.objects.filter(tipo=carga.tipo, estado=EstadoCarga.VIGENTE, periodo_desde=desde)
                      .select_related("usuario"))
    previos = {(v, c): u for v, c, u in VentaFila.objects.filter(carga__in=anteriores)
               .values_list("vendedor", "producto__codigo", "unidades")}
    reemplazos, nuevas = [], 0
    for f in analisis.filas:
        llave = (f["vendedor"], f["codigo"])
        if llave in previos:
            antes = previos.pop(llave)
            if antes != f["unidades"]:
                reemplazos.append({"codigo": f["codigo"], "nombre": f["nombre"], "bodega": f["vendedor"],
                                   "antes": str(antes), "despues": str(f["unidades"])})
        else:
            nuevas += 1
    return {
        "anteriores": anteriores, "nuevas": nuevas, "reemplazadas": len(analisis.filas) - nuevas,
        "reemplazos_con_cambio": reemplazos[:300], "cantidad_con_cambio": len(reemplazos),
        "productos_nuevos": nuevos[:300], "cantidad_productos_nuevos": len(nuevos), "cambios_nombre": [],
        "etiqueta_bodega": "Vendedor",
    }


def aplicar(carga, analisis, desde, hasta, previa):
    from apps.catalogo.servicios import asegurar_productos
    from apps.ventas.models import VentaFila

    from ..models import EstadoCarga

    for anterior in previa["anteriores"]:
        anterior.estado = EstadoCarga.REEMPLAZADA
        anterior.save(update_fields=["estado"])
    productos = asegurar_productos({f["codigo"]: f["nombre"] for f in analisis.filas}, carga)
    # División y familia vienen de ICON: se actualizan en el producto.
    cambios = []
    vistos = set()
    for f in analisis.filas:
        p = productos[f["codigo"]]
        if p.pk in vistos:
            continue
        vistos.add(p.pk)
        if (f["division"] and p.division != f["division"]) or (f["familia"] and p.familia != f["familia"]):
            cambios.append({"codigo": p.codigo, "accion": "actualizado",
                            "antes": {"división": p.division, "familia": p.familia},
                            "despues": {"división": f["division"], "familia": f["familia"]}})
            p.division, p.familia = f["division"] or p.division, f["familia"] or p.familia
            p.save()
    VentaFila.objects.bulk_create([
        VentaFila(carga=carga, mes=desde, vendedor=f["vendedor"][:120], producto=productos[f["codigo"]],
                  division=f["division"][:80], familia=f["familia"][:80], importe=f["importe"],
                  unidades=f["unidades"], fila_excel=f["fila"])
        for f in analisis.filas
    ], batch_size=1000)
    return previa["anteriores"], cambios[:2000]
