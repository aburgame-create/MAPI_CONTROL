from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.auditoria.models import Accion, RegistroAuditoria
from apps.auditoria.servicios import diferencias, registrar
from apps.core.exportar import respuesta_excel
from apps.core.texto import sin_tildes
from apps.cuentas.models import Rol
from apps.cuentas.permisos import TODOS, rol_requerido
from apps.inventario.models import Bodega, StockFila

from . import servicios
from .forms_productos import MarcaGrupoForm, ProductoForm
from .models import GrupoMarcaICON, Marca, OrigenDato, Producto

EDITAN = (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS)
ESTADOS = [
    ("activos", "Activos"),
    ("inactivos", "Inactivos en Mapi"),
    ("revisar", "Factor por revisar"),
    ("sin_peso", "Sin peso por unidad"),
    ("sin_marca", "Sin marca"),
    ("sugeridos", "Sugeridos como inactivos"),
    ("todos", "Todos"),
]


def _filtrar(request):
    f = {k: request.GET.get(k, "").strip() for k in ("q", "division", "familia", "marca", "bodega", "estado")}
    f["estado"] = f["estado"] or "activos"
    base = servicios.sugeridos_inactivos() if f["estado"] == "sugeridos" else Producto.objects.all()
    productos = base.select_related("marca", "grupo_icon")
    if f["q"]:
        for palabra in sin_tildes(f["q"]).split():
            productos = productos.filter(busqueda__contains=palabra)
    if f["division"]:
        productos = productos.filter(division=f["division"])
    if f["familia"]:
        productos = productos.filter(familia=f["familia"])
    if f["marca"] == "sin":
        productos = productos.filter(marca__isnull=True)
    elif f["marca"].isdigit():
        productos = productos.filter(marca_id=int(f["marca"]))
    estado = f["estado"]
    if estado == "activos":
        productos = productos.filter(inactivo_mapi=False)
    elif estado == "inactivos":
        productos = productos.filter(inactivo_mapi=True)
    elif estado == "revisar":
        productos = productos.filter(factor_revisar=True)
    elif estado == "sin_peso":
        productos = productos.filter(peso_unitario_kg__isnull=True)
    elif estado == "sin_marca":
        productos = productos.filter(marca__isnull=True)
    stock, fecha_stock = servicios.stock_actual()
    if f["bodega"]:
        con_stock = [pid for pid, b in stock.items() if b.get(f["bodega"])]
        productos = productos.filter(pk__in=con_stock)
    return productos.order_by("nombre"), f, stock, fecha_stock


def _filas(productos, stock, bodegas):
    for p in productos:
        celdas = []
        total = 0
        for b in bodegas:
            uds = stock.get(p.pk, {}).get(b.codigo)
            d = p.desglose(uds) if uds is not None else None
            celdas.append({"cajas": d[0] if d else None, "picos": d[1] if d else None, "unidades": uds})
            total += uds or 0
        yield {"p": p, "stock": celdas, "total": total}


@rol_requerido(*TODOS)
def lista(request):
    productos, f, stock, fecha_stock = _filtrar(request)
    bodegas = list(Bodega.objects.all())
    if request.GET.get("exportar") == "excel":
        encabezados = ["Código", "Producto", "División", "Familia", "Marca", "Marca de ICON", "Factor",
                       "Factor por revisar", "Peso por unidad (kg)", "Inactivo en Mapi"]
        for b in bodegas:
            encabezados += [f"{b.nombre_corto} CAJ", f"{b.nombre_corto} PIC", f"{b.nombre_corto} UN"]
        encabezados.append("Total UN")

        def filas():
            for fila in _filas(productos, stock, bodegas):
                p = fila["p"]
                datos = [p.codigo, p.nombre, p.division, p.familia, p.marca.nombre if p.marca_id else "",
                         p.grupo_icon.nombre if p.grupo_icon_id else "", p.factor_caja,
                         "Sí" if p.factor_revisar else "No",
                         float(p.peso_unitario_kg) if p.peso_unitario_kg is not None else None,
                         "Sí" if p.inactivo_mapi else "No"]
                for c in fila["stock"]:
                    datos += [c["cajas"], c["picos"], float(c["unidades"]) if c["unidades"] is not None else None]
                datos.append(float(fila["total"]))
                yield datos

        return respuesta_excel("productos.xlsx", "Productos", encabezados, filas())
    pagina = Paginator(productos, 100).get_page(request.GET.get("pagina"))
    consulta = request.GET.copy()
    consulta.pop("pagina", None)
    return render(request, "catalogo/productos_lista.html", {
        "pagina": pagina, "filas": list(_filas(pagina.object_list, stock, bodegas)), "bodegas": bodegas,
        "f": f, "estados": ESTADOS, "fecha_stock": fecha_stock, "consulta": consulta.urlencode(),
        "marcas": Marca.objects.all(),
        "divisiones": Producto.objects.exclude(division="").values_list("division", flat=True).distinct().order_by("division"),
        "familias": Producto.objects.exclude(familia="").values_list("familia", flat=True).distinct().order_by("familia"),
        "puede_inactivar": request.user.rol in (Rol.ADMINISTRADOR, Rol.OPERACIONES),
    })


@rol_requerido(*TODOS)
def detalle(request, pk):
    producto = get_object_or_404(Producto.objects.select_related("marca", "grupo_icon", "creado_en_carga"), pk=pk)
    puede_editar = request.user.rol in EDITAN
    form = None
    if puede_editar:
        form = ProductoForm(request.POST or None, instance=producto, usuario=request.user)
        if request.method == "POST" and form.is_valid():
            _guardar(request, form, producto)
            messages.success(request, "Producto guardado.")
            return redirect("productos:detalle", pk=producto.pk)
    stock = (StockFila.objects.vigentes().filter(producto=producto).select_related("bodega", "carga")
             .order_by("-fecha", "bodega__orden")[:30])
    filas_stock = [{"f": s, "d": producto.desglose(s.unidades)} for s in stock]
    historial = RegistroAuditoria.objects.filter(objeto_tipo=Producto._meta.verbose_name, objeto_id=str(producto.pk))
    return render(request, "catalogo/producto_detalle.html", {
        "producto": producto, "form": form, "filas_stock": filas_stock, "historial": historial[:50],
    })


@transaction.atomic
def _guardar(request, form, producto):
    antes = Producto.objects.get(pk=producto.pk).datos_auditables()
    producto = form.save(commit=False)
    datos = form.cleaned_data
    if datos.get("marca_nueva"):
        producto.marca, _ = Marca.objects.get_or_create(nombre=datos["marca_nueva"])
    cambios = form.changed_data
    if "marca" in cambios or datos.get("marca_nueva"):
        producto.marca_origen = OrigenDato.MANUAL if producto.marca_id else ""
    if "peso_unitario_kg" in cambios:
        producto.peso_origen = OrigenDato.MANUAL if producto.peso_unitario_kg is not None else ""
    if "factor_caja" in cambios:
        producto.factor_origen = OrigenDato.MANUAL if producto.factor_caja else ""
        if producto.factor_caja and "factor_revisar" not in cambios:
            producto.factor_revisar = False
    if not producto.factor_caja:
        producto.factor_revisar = True
    producto.save()
    ant, nue = diferencias(antes, producto.datos_auditables())
    if nue:
        registrar(Accion.PRODUCTO, f"Editó el producto {producto.codigo} - {producto.nombre}", request=request,
                  objeto=producto, antes=ant, despues=nue)


@require_POST
@rol_requerido(Rol.ADMINISTRADOR, Rol.OPERACIONES)
def marcar_inactivos(request):
    ids = [int(i) for i in request.POST.getlist("producto") if i.isdigit()]
    cantidad = 0
    for p in Producto.objects.filter(pk__in=ids, inactivo_mapi=False):
        p.inactivo_mapi = True
        p.save()
        registrar(Accion.PRODUCTO, f"Marcó inactivo en Mapi el producto {p.codigo} - {p.nombre}", request=request,
                  objeto=p, antes={"inactivo en Mapi": False}, despues={"inactivo en Mapi": True})
        cantidad += 1
    messages.success(request, f"{cantidad} producto(s) marcados como inactivos en Mapi.")
    return redirect(reverse("productos:lista") + "?estado=sugeridos")


@rol_requerido(Rol.ADMINISTRADOR, Rol.OPERACIONES)
def marcas(request):
    """RF-30: cada marca de ICON se asocia una vez a su marca general."""
    if request.method == "POST":
        if request.POST.get("aceptar_sugerencias"):
            hechos = _aceptar_sugerencias(request)
            messages.success(request, f"Se asignaron {hechos} marca(s) de ICON con la sugerencia.")
            return redirect("productos:marcas")
        form = MarcaGrupoForm(request.POST)
        if form.is_valid():
            grupo = get_object_or_404(GrupoMarcaICON, pk=form.cleaned_data["grupo"])
            _asignar(request, grupo, form.cleaned_data["marca"])
            messages.success(request, f"Marca de «{grupo.nombre}» guardada.")
        else:
            messages.error(request, "La marca tiene caracteres no permitidos.")
        return redirect("productos:marcas")
    todas = list(Marca.objects.all())
    grupos = GrupoMarcaICON.objects.select_related("marca").annotate(n=Count("productos")).order_by("marca", "nombre")
    filas = [{"g": g, "sugerida": "" if g.marca_id else servicios.sugerir_marca(g.nombre, todas)} for g in grupos]
    sin_grupo = Producto.objects.filter(grupo_icon__isnull=True, marca__isnull=True).count()
    return render(request, "catalogo/marcas.html", {"filas": filas, "marcas": todas, "sin_grupo": sin_grupo})


def _asignar(request, grupo, nombre_marca):
    antes = grupo.marca.nombre if grupo.marca_id else None
    marca = Marca.objects.get_or_create(nombre=nombre_marca)[0] if nombre_marca else None
    cantidad = servicios.asignar_marca_a_grupo(grupo, marca)
    if antes != (marca.nombre if marca else None):
        registrar(Accion.MARCA, f"Asignó la marca de ICON «{grupo.nombre}» a «{nombre_marca or 'sin marca'}» "
                                f"({cantidad} productos)", request=request, objeto=grupo,
                  antes={"marca": antes}, despues={"marca": marca.nombre if marca else None})


@transaction.atomic
def _aceptar_sugerencias(request):
    todas = list(Marca.objects.all())
    hechos = 0
    for grupo in GrupoMarcaICON.objects.filter(marca__isnull=True):
        sugerida = servicios.sugerir_marca(grupo.nombre, todas)
        if sugerida:
            _asignar(request, grupo, sugerida)
            todas = list(Marca.objects.all())
            hechos += 1
    return hechos
