from datetime import date

from django.shortcuts import get_object_or_404, render

from apps.catalogo.models import Producto
from apps.core import filtros
from apps.core.exportar import respuesta_excel
from apps.core.texto import sin_tildes
from apps.cuentas.models import Rol
from apps.cuentas.permisos import rol_requerido
from apps.ventas.servicios import meses_con_ventas

from . import servicios

TODOS = tuple(Rol.values)


def _f(v):
    return float(v) if v is not None else None


def _fecha(texto, opciones):
    try:
        anio, mes, dia = (int(x) for x in (texto or "").split("-"))
        return date(anio, mes, dia)
    except ValueError:
        return opciones[0] if opciones else None


@rol_requerido(*TODOS)
def precios(request):
    """RF-23 y RF-24: la lista que rige en una vigencia, con la variación de cada producto."""
    vigencias = servicios.vigencias()
    vigencia = _fecha(request.GET.get("vigencia"), vigencias)
    filas = servicios.lista(vigencia) if vigencia else []
    categorias = sorted({f["p"].categoria for f in filas if f["p"].categoria})
    buscar = request.GET.get("q", "").strip()
    categoria = request.GET.get("categoria", "")
    solo = request.GET.get("solo", "")
    if buscar:
        b = sin_tildes(buscar)
        filas = [f for f in filas if b in sin_tildes(f"{f['p'].codigo} {f['p'].descripcion}")]
    if categoria:
        filas = [f for f in filas if f["p"].categoria == categoria]
    fp = filtros.leer(request)
    fp["q"] = ""  # la búsqueda de esta pantalla también mira la descripción de la lista (arriba)
    if filtros.activos(fp):
        filas = [f for f in filas if filtros.coincide(f["producto"], fp)]
    fp["q"] = buscar
    if solo == "cambio":
        filas = [f for f in filas if f["variacion"]]
    elif solo == "revisar":
        filas = [f for f in filas if f["p"].unidades_origen == "revisar"]
    if request.GET.get("exportar"):
        return respuesta_excel(
            f"precios_{vigencia:%Y-%m-%d}.xlsx", "Precios",
            ["Código", "Descripción en la lista", "Categoría", "Vigente desde", "Unidad de venta", "Unidades",
             "Precio por unidad de venta (S/)", "Precio por unidad con IGV (S/)", "Precio por unidad sin IGV (S/)",
             "Sugerido por unidad con IGV (S/)", "Precio anterior por unidad (S/)", "Variación (S/)", "Variación (%)",
             "En ICON"],
            ([f["p"].codigo, f["p"].descripcion, f["p"].categoria, f["p"].vigencia, f["p"].unidad_venta,
              f["p"].unidades_presentacion, _f(f["p"].precio), _f(f["unitario"]), _f(f["unitario_sin_igv"]),
              _f(f["sugerido"]), _f(f["anterior"]), _f(f["variacion"]), _f(f["variacion_pct"]),
              "Sí" if f["producto"] else "No"] for f in filas))
    resumen = servicios.resumen_variacion(vigencia) if vigencia else None
    return render(request, "comercial/precios.html", {
        "vigencias": vigencias, "vigencia": vigencia, "filas": filas, "categorias": categorias,
        "buscar": buscar, "categoria": categoria, "solo": solo, "resumen": resumen, "fp": fp, **filtros.opciones(),
    })


@rol_requerido(*TODOS)
def verificacion(request):
    """RF-25: precio vendido en ICON contra la lista del mes, con tolerancia."""
    meses = meses_con_ventas()
    try:
        anio, mes = (int(x) for x in request.GET.get("mes", "").split("-")[:2])
        mes = date(anio, mes, 1)
    except ValueError:
        mes = meses[0] if meses else None
    datos = servicios.verificar_ventas(mes) if mes else None
    estado = request.GET.get("estado", "problemas")
    filas = datos["filas"] if datos else []
    fp = filtros.leer(request)
    if filtros.activos(fp):
        filas = [f for f in filas if filtros.coincide(f["producto"], fp)]
    if estado == "problemas":
        filas = [f for f in filas if f["estado"] != servicios.Estado.OK]
    elif estado:
        filas = [f for f in filas if f["estado"] == estado]
    if datos and request.GET.get("exportar"):
        return respuesta_excel(
            f"verificacion_precios_{mes:%Y-%m}.xlsx", "Verificación",
            ["Código", "Producto", "Unidades vendidas", "Importe sin IGV (S/)", "Precio vendido por unidad con IGV (S/)",
             "Precio DIM por unidad con IGV (S/)", "Sugerido por unidad con IGV (S/)", "Referencia por unidad (S/)",
             "Diferencia (%)", "Estado",
             "Vendedores debajo"],
            ([f["producto"].codigo, f["producto"].nombre, _f(f["unidades"]), _f(f["importe"]), _f(f["vendido"]),
              _f(f["dim"]), _f(f["sugerido"]), _f(f["referencia"]), _f(f["diferencia_pct"]), f["estado_texto"], f["vendedores_bajo"]]
             for f in filas))
    detalle = None
    if mes and request.GET.get("producto"):
        producto = get_object_or_404(Producto, pk=request.GET["producto"])
        detalle = {"producto": producto, "filas": servicios.detalle_vendedores(mes, producto)}
    return render(request, "comercial/verificacion.html", {
        "meses": meses, "mes": mes, "datos": datos, "filas": filas, "estado": estado,
        "estados": servicios.Estado.TEXTOS, "detalle": detalle, "fp": fp, **filtros.opciones(),
        "tarjetas": [(k, t, (datos or {}).get("conteo", {}).get(k, 0), servicios.Estado.COLOR[k])
                     for k, t in servicios.Estado.TEXTOS.items()],
    })


def _periodo(request):
    from .bonificaciones import periodo_sugerido

    try:
        desde = date.fromisoformat(request.GET.get("desde", ""))
        hasta = date.fromisoformat(request.GET.get("hasta", ""))
        if hasta < desde:
            desde, hasta = hasta, desde
        return desde, hasta
    except ValueError:
        return periodo_sugerido()


@rol_requerido(*TODOS)
def bonificaciones(request):
    """RF-22: lo que correspondía regalar contra lo que se regaló y lo que salió de la bodega."""
    from . import bonificaciones as bon

    desde, hasta = _periodo(request)
    if desde is None:
        return render(request, "comercial/bonificaciones.html", {"sin_datos": True})
    mecanicas = bon.cruce_mecanicas(desde, hasta)
    bodega = bon.cruce_bodega(desde, hasta)
    filtro = request.GET.get("estado", "")
    filas = [f for f in mecanicas["filas"] if f["aplica"]] if request.GET.get("todas") != "1" else mecanicas["filas"]
    if filtro:
        filas = [f for f in filas if f["estado"] == filtro]
    buscar = request.GET.get("q", "").strip()
    if buscar:
        b = sin_tildes(buscar)
        filas = [f for f in filas if b in sin_tildes(
            f"{f['m'].codigo} {f['m'].descripcion_compra} {f['m'].descripcion_regalo} "
            f"{' '.join(f['m'].codigos_compra + f['m'].codigos_regalo)}")]
        bodega["filas"] = [f for f in bodega["filas"]
                           if b in sin_tildes(f"{f['producto'].codigo} {f['producto'].nombre}")]
    exportar = request.GET.get("exportar")
    if exportar == "mecanicas":
        return respuesta_excel(
            f"bonificaciones_{desde:%Y-%m-%d}_{hasta:%Y-%m-%d}.xlsx", "Por mecánica",
            ["Mecánica", "Ciudad", "Desde", "Hasta", "Compra", "Cantidad", "Unidad", "Regalo", "Cantidad regalo",
             "Unidad regalo", "Unidades vendidas", "Máximo a regalar (UN)", "Entregado (UN)", "Estado"],
            ([f["m"].codigo, f["m"].ciudad, f["desde"], f["hasta"], " / ".join(f["m"].codigos_compra),
              _f(f["m"].cantidad), f["m"].unidad, " / ".join(f["m"].codigos_regalo), _f(f["m"].cantidad_regalo),
              f["m"].unidad_regalo, _f(f["vendido"]), _f(f["maximo"]), _f(f["entregado"]), f["estado_texto"]]
             for f in filas))
    if exportar == "bodega":
        return respuesta_excel(
            f"bodega_bonificaciones_{desde:%Y-%m-%d}_{hasta:%Y-%m-%d}.xlsx", "Bodega 004",
            ["Código", "Producto", "Salió de la bodega 004 (UN)", "Entregado según informe (UN)", "Diferencia (UN)"],
            ([f["producto"].codigo, f["producto"].nombre, _f(f["salido"]), _f(f["entregado"]), _f(f["diferencia"])]
             for f in bodega["filas"]))
    return render(request, "comercial/bonificaciones.html", {
        "desde": desde, "hasta": hasta, "mecanicas": mecanicas, "filas": filas, "bodega": bodega,
        "filtro": filtro, "todas": request.GET.get("todas") == "1", "buscar": buscar,
        "tarjetas": [(k, t, mecanicas["conteo"].get(k, 0), bon.Estado.COLOR[k]) for k, t in bon.Estado.TEXTOS.items()],
    })


@rol_requerido(*TODOS)
def malla(request):
    """RF-21: la malla guardada, mecánica por mecánica."""
    from .bonificaciones import mecanicas_del_periodo

    desde, hasta = _periodo(request)
    filas = list(mecanicas_del_periodo(desde, hasta)) if desde else []
    buscar = request.GET.get("q", "").strip()
    if buscar:
        b = sin_tildes(buscar)
        filas = [m for m in filas if b in sin_tildes(f"{m.codigo} {m.descripcion_compra} {m.descripcion_regalo} "
                                                     f"{' '.join(m.codigos_compra + m.codigos_regalo)}")]
    return render(request, "comercial/malla.html", {"desde": desde, "hasta": hasta, "filas": filas,
                                                    "buscar": buscar})
