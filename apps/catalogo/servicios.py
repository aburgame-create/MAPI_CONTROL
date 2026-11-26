"""Reglas del catálogo: crear/actualizar productos desde ICON, factor de empaque,
peso por unidad, marca por grupo e inactivos sugeridos."""

import re
from decimal import Decimal

from django.db.models import Max, Sum

from apps.core.texto import factor_desde_nombre, peso_desde_nombre, sin_tildes

from .models import GrupoMarcaICON, Marca, OrigenDato, Producto


def separar_marca_icon(texto):
    """«0185 - AMBROSOLI» → («0185», «AMBROSOLI»). Sin código → («», texto)."""
    texto = (texto or "").strip()
    m = re.match(r"^\s*(\d+)\s*-\s*(.+)$", texto)
    if m:
        return m.group(1), m.group(2).strip()
    return "", texto


def sugerir_marca(nombre_grupo_o_producto, marcas=None):
    """Marca general sugerida: una marca existente contenida en el texto (la más
    larga), o la primera palabra del nombre de ICON."""
    texto = sin_tildes(nombre_grupo_o_producto)
    marcas = marcas if marcas is not None else list(Marca.objects.all())
    candidatas = [m for m in marcas if re.search(rf"\b{re.escape(sin_tildes(m.nombre))}\b", texto)]
    if candidatas:
        return max(candidatas, key=lambda m: len(m.nombre)).nombre
    palabras = re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]+", nombre_grupo_o_producto or "")
    return palabras[0].upper() if palabras else ""


def actualizar_productos_desde_stock(filas, carga):
    """Crea los productos nuevos y actualiza nombre, marca de ICON, factor y peso.
    Lo escrito a mano en Mapi nunca se pisa. Devuelve ({código: Producto}, cambios)."""
    from apps.cargas.lectores.stock import agrupar_por_producto, derivar_factor_y_peso

    grupos = agrupar_por_producto(filas)
    existentes = {p.codigo: p for p in Producto.objects.filter(codigo__in=grupos).select_related("grupo_icon")}
    grupos_icon = {g.codigo or g.nombre: g for g in GrupoMarcaICON.objects.select_related("marca")}
    marcas = list(Marca.objects.all())
    cambios = []
    resultado = {}

    for codigo, filas_prod in grupos.items():
        primera = filas_prod[0]
        producto = existentes.get(codigo)
        nuevo = producto is None
        if nuevo:
            producto = Producto(codigo=codigo, nombre=primera["nombre"], creado_en_carga=carga)
        antes = {"nombre": producto.nombre, "factor": producto.factor_caja,
                 "peso": str(producto.peso_unitario_kg) if producto.peso_unitario_kg is not None else None}

        producto.nombre = primera["nombre"]
        marca_icon = next((f["marca_icon"] for f in filas_prod if f.get("marca_icon")), "")
        if marca_icon:
            cod, nom = separar_marca_icon(marca_icon)
            llave = cod or nom
            grupo = grupos_icon.get(llave)
            if grupo is None:
                grupo = GrupoMarcaICON.objects.create(codigo=llave, nombre=nom)
                grupos_icon[llave] = grupo
            producto.grupo_icon = grupo

        # Factor de empaque: el del stock de ICON manda; si no se puede calcular, se lee del nombre.
        factor_icon, peso_icon = derivar_factor_y_peso(filas_prod)
        if producto.factor_origen != OrigenDato.MANUAL:
            if factor_icon:
                producto.factor_caja, producto.factor_origen, producto.factor_revisar = factor_icon, OrigenDato.ICON, False
            elif producto.factor_origen != OrigenDato.ICON:
                factor_nombre = factor_desde_nombre(producto.nombre)
                producto.factor_caja = factor_nombre
                producto.factor_origen = OrigenDato.NOMBRE if factor_nombre else ""
                producto.factor_revisar = True

        # Peso por unidad: del stock (gramos / unidades) o del nombre.
        if producto.peso_origen != OrigenDato.MANUAL:
            if peso_icon:
                producto.peso_unitario_kg, producto.peso_origen = peso_icon, OrigenDato.ICON
            elif producto.peso_unitario_kg is None:
                peso_nombre = peso_desde_nombre(producto.nombre)
                if peso_nombre:
                    producto.peso_unitario_kg, producto.peso_origen = peso_nombre, OrigenDato.NOMBRE

        # Marca: la del grupo de ICON (si ya se asoció) o una sugerida desde el nombre.
        if producto.marca_origen in ("", OrigenDato.GRUPO, OrigenDato.NOMBRE):
            if producto.grupo_icon_id and producto.grupo_icon.marca_id:
                producto.marca, producto.marca_origen = producto.grupo_icon.marca, OrigenDato.GRUPO
            elif not producto.marca_id:
                sugerida = sugerir_marca(producto.nombre, marcas)
                existente = next((m for m in marcas if m.nombre == sugerida), None)
                if existente:
                    producto.marca, producto.marca_origen = existente, OrigenDato.NOMBRE

        producto.save()
        resultado[codigo] = producto
        despues = {"nombre": producto.nombre, "factor": producto.factor_caja,
                   "peso": str(producto.peso_unitario_kg) if producto.peso_unitario_kg is not None else None}
        if nuevo:
            cambios.append({"codigo": codigo, "accion": "creado", "despues": despues})
        elif antes != despues:
            cambios.append({"codigo": codigo, "accion": "actualizado",
                            "antes": {k: v for k, v in antes.items() if despues[k] != v},
                            "despues": {k: v for k, v in despues.items() if antes[k] != v}})
    return resultado, cambios[:2000]


def asignar_marca_a_grupo(grupo, marca):
    """Asocia una marca de ICON a su marca general; los productos del grupo que no
    tienen una marca escrita a mano la heredan."""
    grupo.marca = marca
    grupo.save(update_fields=["marca"])
    cantidad = 0
    for p in grupo.productos.exclude(marca_origen=OrigenDato.MANUAL):
        if p.marca_id != (marca.pk if marca else None) or p.marca_origen != OrigenDato.GRUPO:
            p.marca = marca
            p.marca_origen = OrigenDato.GRUPO if marca else ""
            p.save()
            cantidad += 1
    return cantidad


def stock_actual():
    """{producto_id: {codigo_bodega: unidades}} con el último stock vigente de cada producto."""
    from apps.inventario.models import StockFila

    ultima = StockFila.objects.vigentes().aggregate(f=Max("fecha"))["f"]
    if ultima is None:
        return {}, None
    datos = {}
    for pid, bod, uds in (StockFila.objects.vigentes().filter(fecha=ultima)
                          .values_list("producto_id", "bodega__codigo", "unidades")):
        datos.setdefault(pid, {})[bod] = uds
    return datos, ultima


def sugeridos_inactivos(limite=Decimal("1")):
    """RF-14: productos con stock total de 1 unidad o menos en el último stock y sin
    ventas, compras ni devoluciones en los últimos N días (Configuración; 90 por defecto),
    contados hasta el último movimiento cargado."""
    from datetime import timedelta

    from apps.core.models import Configuracion
    from apps.inventario.models import MovimientoFila, StockFila, TipoMovimiento

    ultima = StockFila.objects.vigentes().aggregate(f=Max("fecha"))["f"]
    activos = Producto.objects.filter(inactivo_mapi=False)
    if ultima is None:
        return activos.none()
    totales = (StockFila.objects.vigentes().filter(fecha=ultima).values("producto_id")
               .annotate(total=Sum("unidades")).filter(total__lte=limite).values_list("producto_id", flat=True))
    con_stock = StockFila.objects.vigentes().filter(fecha=ultima).values_list("producto_id", flat=True)
    candidatos = set(totales) | set(activos.exclude(pk__in=list(con_stock)).values_list("pk", flat=True))
    movs = MovimientoFila.objects.vigentes()
    ultimo_mov = movs.aggregate(f=Max("fecha"))["f"]
    if ultimo_mov is not None:
        dias = Configuracion.actual().dias_sugerir_inactivo
        con_movimiento = set(movs.filter(
            fecha__gt=ultimo_mov - timedelta(days=dias), producto_id__in=candidatos,
        ).exclude(tipo=TipoMovimiento.SALDO_INICIAL).exclude(entrada=0, salida=0)
            .values_list("producto_id", flat=True))
        candidatos -= con_movimiento
    return activos.filter(pk__in=candidatos)


def asegurar_productos(nombres_por_codigo: dict, carga):
    """Crea los productos que aparecen en movimientos o bonificaciones y todavía no
    existen (con factor y peso leídos del nombre, por revisar). Devuelve {código: Producto}."""
    existentes = {p.codigo: p for p in Producto.objects.filter(codigo__in=list(nombres_por_codigo))}
    marcas = list(Marca.objects.all())
    for codigo, nombre in nombres_por_codigo.items():
        if codigo in existentes:
            continue
        factor = factor_desde_nombre(nombre)
        peso = peso_desde_nombre(nombre)
        p = Producto(codigo=codigo, nombre=nombre, creado_en_carga=carga,
                     factor_caja=factor, factor_origen=OrigenDato.NOMBRE if factor else "", factor_revisar=True,
                     peso_unitario_kg=peso, peso_origen=OrigenDato.NOMBRE if peso else "")
        sugerida = next((m for m in marcas if m.nombre == sugerir_marca(nombre, marcas)), None)
        if sugerida:
            p.marca, p.marca_origen = sugerida, OrigenDato.NOMBRE
        p.save()
        existentes[codigo] = p
    return existentes
