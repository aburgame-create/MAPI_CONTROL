"""Tipos de archivo que acepta «Subir archivo» y el diccionario de columnas.

Cada columna tiene un nombre claro (el que se ve en pantalla) y los nombres con
que puede venir en el Excel. Las columnas se buscan por nombre, no por posición,
así que mover o agregar columnas no rompe la carga (sección 4).
El administrador puede agregar más sinónimos desde la pantalla «Diccionario de columnas».
"""

from dataclasses import dataclass, field

from apps.cuentas.models import Rol


@dataclass(frozen=True)
class Columna:
    campo: str
    nombre_claro: str
    sinonimos: tuple
    obligatoria: bool = True


@dataclass(frozen=True)
class TipoArchivo:
    clave: str
    nombre: str
    origen: str
    columnas: tuple
    roles: tuple
    periodo: str  # "dia", "mes" o "rango"
    entrega: int
    disponible: bool = True
    ignorar: tuple = field(default_factory=tuple)

    def columna(self, campo):
        return next(c for c in self.columnas if c.campo == campo)


STOCK = TipoArchivo(
    clave="stock",
    nombre="Stock consolidado",
    origen="ICON",
    periodo="dia",
    entrega=2,
    roles=(Rol.ADMINISTRADOR, Rol.OPERACIONES),
    columnas=(
        Columna("codigo", "Código", ("Codigo articulo", "Código artículo", "Codigo", "Cod. articulo")),
        Columna("nombre", "Producto", ("Nombre articulo", "Nombre artículo", "Producto", "Descripcion")),
        Columna("marca_icon", "Marca de ICON", ("Marca articulo", "Marca artículo", "Marca"), obligatoria=False),
        Columna("bodega", "Código de bodega", ("Codigo bodega", "Código bodega", "Cod bodega")),
        Columna("nombre_bodega", "Bodega", ("Nombre bodega",), obligatoria=False),
        Columna("unidades", "Unidades", ("Unidades", "Und", "Cantidad")),
        Columna("cajas", "Cajas", ("Caja", "Cajas"), obligatoria=False),
        Columna("picos", "Picos", ("Picos", "Pico"), obligatoria=False),
        Columna("valor", "Valor al costo (S/)", ("Valor", "Valorizado"), obligatoria=False),
        Columna("gramos", "Peso (g)", ("Kg",), obligatoria=False),
    ),
    ignorar=("und x display",),
)

# Se reconocen para avisar que llegan en una entrega posterior.
VENTAS = TipoArchivo(
    clave="ventas",
    nombre="Ventas del mes",
    origen="ICON",
    periodo="mes",
    entrega=4,
    disponible=False,
    roles=(Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS),
    columnas=(
        Columna("vendedor", "Vendedor", ("Vendedor",)),
        Columna("familia", "Familia", ("Categoria", "Categoría")),
        Columna("division", "División", ("Linea", "Línea")),
        Columna("codigo", "Código", ("CODIGO", "Codigo")),
        Columna("producto", "Producto", ("Producto",)),
        Columna("importe", "Importe vendido", ("Ventas",)),
        Columna("unidades", "Unidades vendidas", ("Cantidad neta", "Cant. neta")),
    ),
)

MALLA = TipoArchivo(
    clave="malla",
    nombre="Malla de bonificaciones",
    origen="Molitalia",
    periodo="rango",
    entrega=6,
    disponible=False,
    roles=(Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS),
    columnas=(
        Columna("mecanica", "Mecánica", ("Número Mecánica", "Numero Mecanica")),
        Columna("estado", "Estado", ("Estado",)),
        Columna("ciudad", "Ciudad", ("Ciudad",)),
    ),
)

TIPOS = {t.clave: t for t in (STOCK, VENTAS, MALLA)}


def opciones_para(usuario):
    return [t for t in TIPOS.values() if t.disponible and usuario.rol in t.roles]
