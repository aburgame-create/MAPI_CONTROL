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

MOVIMIENTOS = TipoArchivo(
    clave="movimientos",
    nombre="Movimientos de inventario",
    origen="ICON",
    periodo="rango",
    entrega=3,
    roles=(Rol.ADMINISTRADOR, Rol.OPERACIONES),
    columnas=(
        Columna("codigo", "Código", ("Producto", "Cod Producto")),
        Columna("nombre", "Producto", ("Nombre", "Nombre producto")),
        Columna("documento", "Documento", ("Nº Documento", "N° Documento", "No Documento", "Documento")),
        Columna("bodega", "Código de bodega", ("Bodega",)),
        Columna("nombre_bodega", "Bodega", ("Nombre Bodega",), obligatoria=False),
        Columna("fecha", "Fecha", ("Fecha",)),
        Columna("ingresos", "Ingresos", ("Ingresos",)),
        Columna("egresos", "Egresos", ("Egresos",)),
        Columna("traslados", "Traslados", ("Translados", "Traslados")),
        Columna("salidas", "Salidas (venta)", ("Salidas",)),
        Columna("devolucion", "Devolución", ("Devolucion", "Devolución")),
    ),
    ignorar=("tipo detalle",),
)

BONIF_ENTREGADAS = TipoArchivo(
    clave="bonif_entregadas",
    nombre="Informe de bonificaciones entregadas",
    origen="Molitalia (lo recibe Ana)",
    periodo="rango",
    entrega=3,
    roles=(Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS),
    columnas=(
        Columna("codigo", "Código", ("Cod Producto", "Codigo Producto")),
        Columna("nombre", "Producto", ("Producto",)),
        Columna("bodega", "Bodega", ("Bodega",)),
        Columna("fecha", "Fecha", ("Fecha",)),
        Columna("factura", "Factura", ("Factura",)),
        Columna("mecanica", "Mecánica (DTS)", ("Descripcion DTS", "Descripción DTS", "Mecanica")),
        Columna("unidades", "Unidades regaladas", ("Unidades",)),
        Columna("ruta", "Ruta", ("No. Ruta", "Ruta"), obligatoria=False),
        Columna("vendedor", "Vendedor", ("Usuario", "Vendedor"), obligatoria=False),
        Columna("cliente_codigo", "Código de cliente", ("Cod Cliente",), obligatoria=False),
        Columna("cliente", "Cliente", ("Cliente",), obligatoria=False),
    ),
    ignorar=("distribuidor", "codigo dts", "movimiento", "precio unitario", "igv", "monto total",
             "monto total igv"),
)

# Se reconocen para avisar que llegan en una entrega posterior.
VENTAS = TipoArchivo(
    clave="ventas",
    nombre="Ventas del mes",
    origen="ICON",
    periodo="mes",
    entrega=4,
    roles=(Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS),
    columnas=(
        Columna("vendedor", "Vendedor", ("Vendedor",)),
        Columna("familia", "Familia", ("Categoria", "Categoría")),
        Columna("division", "División", ("Linea", "Línea")),
        Columna("codigo", "Código", ("CODIGO", "Codigo", "Código")),
        Columna("producto", "Producto", ("Producto",)),
        Columna("importe", "Importe vendido", ("Ventas",)),
        Columna("unidades", "Unidades vendidas", ("Cantidad neta", "Cant. neta")),
        Columna("peso", "Peso (kg)", ("PESO",), obligatoria=False),
    ),
    ignorar=("presupuesto", "ejecucion", "sku"),
)

PRECIOS = TipoArchivo(
    clave="precios",
    nombre="Lista de precios Molitalia",
    origen="Molitalia",
    periodo="dia",
    entrega=5,
    roles=(Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS),
    # La lista no tiene un encabezado normal (3 o 4 filas, columnas sin nombre):
    # se reconoce por «uni vta» y «cred2»; el resto se ubica junto a «uni vta».
    columnas=(
        Columna("unidad_venta", "Unidad de venta", ("uni vta", "unid vta", "unidad venta", "unidad de venta")),
        Columna("precio", "Precio crédito 2", ("cred2", "cred 2", "credito 2")),
    ),
)

MALLA = TipoArchivo(
    clave="malla",
    nombre="Malla de bonificaciones",
    origen="Molitalia",
    periodo="rango",
    entrega=6,
    roles=(Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS),
    columnas=(
        Columna("mecanica", "Mecánica", ("Número Mecánica", "Numero Mecanica", "Mecánica")),
        Columna("estado", "Estado", ("Estado",)),
        Columna("ciudad", "Ciudad", ("Ciudad",)),
        Columna("codigos_compra", "Códigos que activan la promoción", ("código", "Codigos", "Códigos compra")),
        Columna("cantidad", "Cantidad a comprar", ("Cantidad",)),
        Columna("unidad", "Unidad de la compra", ("UMD", "Unidad compra")),
        Columna("codigos_regalo", "Códigos de regalo", ("Código2", "Codigo 2", "Códigos regalo")),
        Columna("cantidad_regalo", "Cantidad de regalo", ("Cantidad2", "Cantidad 2")),
        Columna("unidad_regalo", "Unidad del regalo", ("Unidad", "Unidad regalo")),
        Columna("inicio", "Inicio", ("Inicio",)),
        Columna("fin", "Fin", ("Fin",)),
        Columna("descripcion_compra", "Por la compra de", ("Por la compra de: (hasta 14 códigos)", "Por la compra de:",
                                                           "Por la compra de"), obligatoria=False),
        Columna("descripcion_regalo", "En bonificación", ("En Bonificación:", "En Bonificacion", "En bonificación"),
                obligatoria=False),
        Columna("division", "División", ("División", "Division"), obligatoria=False),
        Columna("categoria", "Categoría", ("Categoría", "Categoria"), obligatoria=False),
    ),
    ignorar=("tipo", "canal(es) objetivo", "lista dex", "lista dim", "tipo2", "cobertura", "tipo producto",
             "codigo ga", "grupo de articulo", "monto por compra", "monto de bonificacion", "ratio",
             "precio de lista por la compra", "precio de lista bonificacion", "sku solo compra", "sku solo boni"),
)

TIPOS = {t.clave: t for t in (STOCK, MOVIMIENTOS, BONIF_ENTREGADAS, VENTAS, PRECIOS, MALLA)}


def opciones_para(usuario):
    return [t for t in TIPOS.values() if t.disponible and usuario.rol in t.roles]
