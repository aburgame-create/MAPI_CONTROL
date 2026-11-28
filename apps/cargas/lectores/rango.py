"""Reemplazo por rango de fechas y bodegas, para archivos sin llave fiable por fila
(movimientos de ICON e informe de bonificaciones)."""

from django.db.models import Max, Min


def vista_previa_rango(carga, analisis, modelo, desde, hasta):
    from ..models import Carga
    from .base import productos_nuevos_y_cambios

    bodegas = sorted({f["bodega"] for f in analisis.filas})
    existentes = modelo.objects.vigentes().filter(fecha__range=(desde, hasta), bodega__codigo__in=bodegas)
    cargas_ids = set(existentes.values_list("carga_id", flat=True).distinct())
    anteriores = list(Carga.objects.filter(pk__in=cargas_ids).select_related("usuario"))
    nuevos, _ = productos_nuevos_y_cambios(analisis.filas)
    return {
        "anteriores": anteriores,
        "nuevas": len(analisis.filas),
        "reemplazadas": existentes.count(),
        "reemplazos_con_cambio": [],
        "cantidad_con_cambio": 0,
        "productos_nuevos": nuevos[:300],
        "cantidad_productos_nuevos": len(nuevos),
        "cambios_nombre": [],
        "bodegas": bodegas,
        "texto_reemplazo": True,
    }


def aplicar_reemplazo(carga, modelo, desde, hasta, bodegas, anteriores):
    """Marca como reemplazadas las filas vigentes del rango; si una carga anterior
    queda cubierta por completo, toda la carga pasa a «reemplazada»."""
    from ..models import EstadoCarga

    modelo.objects.vigentes().filter(fecha__range=(desde, hasta), bodega__codigo__in=bodegas).update(
        reemplazada_por=carga)
    for anterior in anteriores:
        if not modelo.objects.filter(carga=anterior, reemplazada_por__isnull=True).exists():
            anterior.estado = EstadoCarga.REEMPLAZADA
            anterior.save(update_fields=["estado"])


def rango_de_filas(filas):
    fechas = [f["fecha"] for f in filas]
    return (min(fechas), max(fechas)) if fechas else (None, None)


__all__ = ["vista_previa_rango", "aplicar_reemplazo", "rango_de_filas", "Max", "Min"]
