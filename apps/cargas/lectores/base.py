from dataclasses import dataclass, field


@dataclass
class Analisis:
    """Resultado de leer y validar un archivo, antes de guardar nada."""

    filas: list = field(default_factory=list)          # filas válidas (diccionarios)
    rechazadas: list = field(default_factory=list)     # [{"fila": n, "motivo": "..."}]
    avisos: list = field(default_factory=list)
    periodo_desde: object = None
    periodo_hasta: object = None
    periodo_origen: str = ""
    periodo_obligatorio: bool = False                  # True si hay que elegirlo a mano
    periodo_editable: bool = True                      # False si sale de las filas del archivo
    filas_leidas: int = 0
    extra: dict = field(default_factory=dict)


def texto(v):
    if v is None:
        return ""
    s = str(v).strip()
    return "" if s.lower() == "nan" else s


def celda(valores, mapa, campo):
    j = mapa.get(campo)
    return valores[j] if j is not None and j < len(valores) else None


def productos_nuevos_y_cambios(filas):
    """(productos nuevos [(código, nombre)], cambios de nombre) para la vista previa."""
    from apps.catalogo.models import Producto

    codigos = {f["codigo"] for f in filas}
    existentes = dict(Producto.objects.filter(codigo__in=codigos).values_list("codigo", "nombre"))
    nuevos, cambios = {}, []
    for f in filas:
        if f["codigo"] not in existentes:
            nuevos.setdefault(f["codigo"], f["nombre"])
        elif f.get("actualiza_nombre") and existentes[f["codigo"]] != f["nombre"]:
            cambios.append({"codigo": f["codigo"], "antes": existentes[f["codigo"]], "despues": f["nombre"]})
            existentes[f["codigo"]] = f["nombre"]
    return sorted(nuevos.items()), cambios
