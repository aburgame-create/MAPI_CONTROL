"""Filtros comunes por producto (RNF-06 y RF-27): búsqueda sin tildes por código, nombre o
marca, más división, familia y marca. Se usan en las listas que filtran en Python."""

from apps.core.texto import sin_tildes

CAMPOS = ("q", "division", "familia", "marca")


def leer(request):
    return {k: request.GET.get(k, "").strip() for k in CAMPOS}


def activos(f):
    return any(f.get(k) for k in CAMPOS)


def coincide(producto, f):
    """True si el producto pasa los filtros. Un producto None (no está en ICON) solo pasa la búsqueda."""
    if producto is None:
        return not (f.get("division") or f.get("familia") or f.get("marca"))
    if f.get("division") and producto.division != f["division"]:
        return False
    if f.get("familia") and producto.familia != f["familia"]:
        return False
    if f.get("marca") and str(producto.marca_id or "") != f["marca"]:
        return False
    if f.get("q"):
        texto = producto.busqueda or sin_tildes(f"{producto.codigo} {producto.nombre}")
        return all(p in texto for p in sin_tildes(f["q"]).split())
    return True


def opciones():
    """Listas para los desplegables de división, familia y marca."""
    from apps.catalogo.models import Marca, Producto

    productos = Producto.objects.filter(inactivo_mapi=False)
    return {
        "op_divisiones": productos.exclude(division="").values_list("division", flat=True).distinct()
        .order_by("division"),
        "op_familias": productos.exclude(familia="").values_list("familia", flat=True).distinct().order_by("familia"),
        "op_marcas": Marca.objects.all(),
    }
