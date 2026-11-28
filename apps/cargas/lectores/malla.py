"""Lector de la malla de bonificaciones de Molitalia (tarea 6.1).

Una fila por mecánica (DTS…). Se lee por nombre de columna, porque octubre trae
columnas de más y empieza una columna antes que junio. Los códigos que activan la
promoción y los de regalo vienen varios en una celda, separados por «/».
Llave: código DTS + inicio. Volver a subir la misma mecánica la reemplaza.
"""

import re

from apps.core.texto import a_decimal, codigo_limpio

from .base import Analisis, celda, texto
from .movimientos import _fecha


def codigos(valor):
    """«801783/801785/ 801962» → ["801783", "801785", "801962"]."""
    partes = re.split(r"[/;,\n]+", texto(valor)) if not isinstance(valor, (int, float)) else [valor]
    resultado = []
    for p in partes:
        c = codigo_limpio(p)
        if c and c not in resultado:
            resultado.append(c)
    return resultado


def _unidad(valor):
    u = texto(valor).upper().replace(".", "").strip()
    return {"UND": "UN", "UNI": "UN", "UNID": "UN"}.get(u, u)[:10]


def analizar(tabla, fila_encabezado, mapa, nombre_archivo) -> Analisis:
    res = Analisis(periodo_editable=False)
    vistos = set()
    for i in range(fila_encabezado + 1, len(tabla)):
        valores = tabla.iloc[i].tolist()
        dts = texto(celda(valores, mapa, "mecanica")).upper()
        if not dts:
            continue
        res.filas_leidas += 1
        fila_excel = i + 1
        compra = codigos(celda(valores, mapa, "codigos_compra"))
        regalo = codigos(celda(valores, mapa, "codigos_regalo"))
        malos = [c for c in compra + regalo if not c.isdigit()]
        if not compra or not regalo or malos:
            motivo = (f"Códigos que no son solo dígitos: {', '.join(malos)}." if malos else
                      "Faltan los códigos de compra o de regalo.")
            res.rechazadas.append({"fila": fila_excel, "motivo": f"{dts}: {motivo}"})
            continue
        try:
            cantidad = a_decimal(celda(valores, mapa, "cantidad"))
            cantidad_regalo = a_decimal(celda(valores, mapa, "cantidad_regalo"))
            inicio = _fecha(celda(valores, mapa, "inicio"))
            fin = _fecha(celda(valores, mapa, "fin"))
        except ValueError as error:
            res.rechazadas.append({"fila": fila_excel, "motivo": f"{dts}: {str(error)}."})
            continue
        if not cantidad or cantidad <= 0 or not cantidad_regalo or cantidad_regalo <= 0:
            res.rechazadas.append({"fila": fila_excel, "motivo": f"{dts}: la cantidad de compra y la de regalo "
                                                                 "deben ser mayores que 0."})
            continue
        if fin < inicio:
            res.rechazadas.append({"fila": fila_excel, "motivo": f"{dts}: la fecha de fin es anterior al inicio."})
            continue
        if (dts, inicio) in vistos:
            res.rechazadas.append({"fila": fila_excel, "motivo": f"Repetida: la mecánica {dts} ya aparece antes."})
            continue
        vistos.add((dts, inicio))
        res.filas.append({
            "fila": fila_excel, "mecanica": dts, "estado": texto(celda(valores, mapa, "estado")).upper()[:30],
            "ciudad": texto(celda(valores, mapa, "ciudad")).upper()[:40],
            "division": texto(celda(valores, mapa, "division"))[:80],
            "categoria": texto(celda(valores, mapa, "categoria"))[:80],
            "compra": compra, "cantidad": cantidad, "unidad": _unidad(celda(valores, mapa, "unidad")),
            "regalo": regalo, "cantidad_regalo": cantidad_regalo,
            "unidad_regalo": _unidad(celda(valores, mapa, "unidad_regalo")),
            "descripcion_compra": texto(celda(valores, mapa, "descripcion_compra"))[:500],
            "descripcion_regalo": texto(celda(valores, mapa, "descripcion_regalo"))[:500],
            "inicio": inicio, "fin": fin,
        })
    if res.filas:
        res.periodo_desde = min(f["inicio"] for f in res.filas)
        res.periodo_hasta = max(f["fin"] for f in res.filas)
        res.periodo_origen = "Fechas de inicio y fin de las mecánicas"
        solo_provincia = [f["mecanica"] for f in res.filas if "LIMA" not in f["ciudad"]]
        if solo_provincia:
            res.avisos.append(f"{len(solo_provincia)} mecánica(s) no son para Lima; se guardan pero no se usan en "
                              "el cruce.")
    return res


def vista_previa(carga, analisis, desde, hasta):
    from apps.comercial.models import Mecanica

    from ..models import Carga

    llaves = {(f["mecanica"], f["inicio"]) for f in analisis.filas}
    existentes = [m for m in Mecanica.objects.vigentes().filter(codigo__in={k[0] for k in llaves})
                  if (m.codigo, m.inicio) in llaves]
    anteriores = list(Carga.objects.filter(pk__in={m.carga_id for m in existentes}).select_related("usuario"))
    return {
        "anteriores": anteriores, "nuevas": len(analisis.filas) - len(existentes), "reemplazadas": len(existentes),
        "reemplazos_con_cambio": [], "cantidad_con_cambio": 0, "productos_nuevos": [],
        "cantidad_productos_nuevos": 0, "cambios_nombre": [], "reemplazar_ids": [m.pk for m in existentes],
    }


def aplicar(carga, analisis, desde, hasta, previa):
    from apps.comercial.models import Mecanica, MecanicaProducto

    from ..models import EstadoCarga

    Mecanica.objects.filter(pk__in=previa["reemplazar_ids"]).update(reemplazada_por=carga)
    for anterior in previa["anteriores"]:
        if not Mecanica.objects.filter(carga=anterior, reemplazada_por__isnull=True).exists():
            anterior.estado = EstadoCarga.REEMPLAZADA
            anterior.save(update_fields=["estado"])
    for f in analisis.filas:
        m = Mecanica.objects.create(
            carga=carga, codigo=f["mecanica"], estado=f["estado"], ciudad=f["ciudad"], division=f["division"],
            categoria=f["categoria"], cantidad=f["cantidad"], unidad=f["unidad"], cantidad_regalo=f["cantidad_regalo"],
            unidad_regalo=f["unidad_regalo"], descripcion_compra=f["descripcion_compra"],
            descripcion_regalo=f["descripcion_regalo"], inicio=f["inicio"], fin=f["fin"], fila_excel=f["fila"])
        MecanicaProducto.objects.bulk_create(
            [MecanicaProducto(mecanica=m, rol=MecanicaProducto.COMPRA, codigo=c) for c in f["compra"]]
            + [MecanicaProducto(mecanica=m, rol=MecanicaProducto.REGALO, codigo=c) for c in f["regalo"]])
    return previa["anteriores"], []
