from django.db.models import Q
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.auditoria.models import Accion
from apps.auditoria.servicios import registrar
from apps.cuentas.models import Rol
from apps.cuentas.permisos import rol_requerido

from . import servicios
from .forms import AnularForm, ConfirmarForm, ConfirmarMesForm, SinonimoForm, SubirArchivoForm
from .lectura import ErrorLectura
from .models import Carga, EstadoCarga, SinonimoColumna
from .tipos import TIPOS, opciones_para

SUBEN = (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS)


@rol_requerido(*SUBEN)
def subir(request):
    form = SubirArchivoForm(request.POST or None, request.FILES or None)
    error = None
    if request.method == "POST" and form.is_valid():
        try:
            carga = servicios.crear_borrador(form.cleaned_data["archivo"], request.user)
            return redirect("cargas:vista_previa", pk=carga.pk)
        except servicios.ErrorCarga as e:
            error = e
        except ErrorLectura as e:
            error = servicios.ErrorCarga(str(e))
    return render(request, "cargas/subir.html", {
        "form": form, "error": error, "tipos": opciones_para(request.user),
    })


def _carga_propia(request, pk):
    carga = get_object_or_404(Carga, pk=pk)
    if carga.usuario_id != request.user.pk and not request.user.es_admin:
        raise Http404
    return carga


@rol_requerido(*SUBEN)
def vista_previa(request, pk):
    carga = _carga_propia(request, pk)
    if carga.estado != EstadoCarga.BORRADOR:
        return redirect("cargas:detalle", pk=carga.pk)
    try:
        analisis = servicios.analizar(carga)
    except (servicios.ErrorCarga, ErrorLectura) as e:
        messages.error(request, str(e))
        return redirect("cargas:subir")

    datos = request.POST if request.method == "POST" else request.GET
    hasta = None
    if not analisis.periodo_editable:
        form = None
        fecha, hasta = analisis.periodo_desde, analisis.periodo_hasta
    elif carga.definicion.periodo == "mes":
        if "mes" in datos:
            form = ConfirmarMesForm(datos)
            fecha = form.fecha() if form.is_valid() else None
        else:
            inicial = analisis.periodo_desde
            form = ConfirmarMesForm(initial={"mes": inicial.month, "anio": inicial.year} if inicial else None)
            fecha = inicial
    elif "fecha" in datos:
        form = ConfirmarForm(datos)
        fecha = form.cleaned_data["fecha"] if form.is_valid() else None
    else:
        form = ConfirmarForm(initial={"fecha": analisis.periodo_desde} if analisis.periodo_desde else None)
        fecha = analisis.periodo_desde

    if request.method == "POST" and fecha is not None:
        try:
            carga, creada = servicios.confirmar(carga.pk, request.user, fecha, hasta)
        except servicios.ErrorCarga as e:
            messages.error(request, str(e))
        else:
            if creada:
                messages.success(request, f"Carga guardada: {carga.filas_nuevas} filas "
                                          f"y {carga.productos_nuevos} productos nuevos.")
            else:
                messages.info(request, "Esta carga ya estaba guardada.")
            return redirect("cargas:detalle", pk=carga.pk)

    previa = servicios.vista_previa(carga, analisis, fecha, hasta) if fecha else None
    return render(request, "cargas/vista_previa.html", {
        "carga": carga, "analisis": analisis, "previa": previa, "form": form, "fecha": fecha, "hasta": hasta,
    })


@require_POST
@rol_requerido(*SUBEN)
def descartar(request, pk):
    carga = _carga_propia(request, pk)
    if carga.estado == EstadoCarga.BORRADOR:
        carga.archivo.delete(save=False)
        carga.delete()
        messages.info(request, "Vista previa descartada. No se guardó nada.")
    return redirect("cargas:subir")


def _sin_pagina(request):
    consulta = request.GET.copy()
    consulta.pop("pagina", None)
    return consulta.urlencode()


@rol_requerido(*SUBEN)
def historial(request):
    cargas = Carga.objects.exclude(estado=EstadoCarga.BORRADOR).select_related("usuario", "anulada_por")
    tipo, estado = request.GET.get("tipo", ""), request.GET.get("estado", "")
    if tipo in TIPOS:
        cargas = cargas.filter(tipo=tipo)
    if estado in EstadoCarga.values:
        cargas = cargas.filter(estado=estado)
    buscar = request.GET.get("q", "").strip()
    if buscar:
        cargas = cargas.filter(Q(nombre_archivo__icontains=buscar) | Q(usuario__username__icontains=buscar)
                               | Q(pk=int(buscar) if buscar.isdigit() else 0))
    pagina = Paginator(cargas, 50).get_page(request.GET.get("pagina"))
    return render(request, "cargas/historial.html", {
        "pagina": pagina, "tipos": TIPOS.values(), "estados": EstadoCarga.choices[1:],
        "filtro_tipo": tipo, "filtro_estado": estado, "buscar": buscar,
        "consulta": _sin_pagina(request),
    })


@rol_requerido(*SUBEN)
def detalle(request, pk):
    carga = get_object_or_404(Carga.objects.select_related("usuario", "anulada_por"), pk=pk)
    if carga.estado == EstadoCarga.BORRADOR:
        return redirect("cargas:vista_previa", pk=pk)
    return render(request, "cargas/detalle.html", {
        "carga": carga, "form_anular": AnularForm(),
        "reemplaza": carga.reemplaza.all(), "reemplazada_por": carga.reemplazada_por.all(),
    })


@rol_requerido(*SUBEN)
def descargar(request, pk):
    carga = get_object_or_404(Carga, pk=pk)
    if not carga.archivo:
        raise Http404
    return FileResponse(carga.archivo.open("rb"), as_attachment=True, filename=carga.nombre_archivo)


@require_POST
@rol_requerido(Rol.ADMINISTRADOR)
def anular(request, pk):
    form = AnularForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Escribe el motivo de la anulación (al menos 5 letras).")
        return redirect("cargas:detalle", pk=pk)
    try:
        carga, restauradas = servicios.anular(pk, request.user, form.cleaned_data["motivo"])
    except servicios.ErrorCarga as e:
        messages.error(request, str(e))
    else:
        texto = "Carga anulada; sus datos ya no cuentan."
        if restauradas:
            texto += " Vuelve a estar vigente la carga " + ", ".join(str(r) for r in restauradas) + "."
        messages.success(request, texto)
    return redirect("cargas:detalle", pk=pk)


@rol_requerido(Rol.ADMINISTRADOR)
def diccionario(request):
    form = SinonimoForm(request.POST or None, initial=request.GET or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            SinonimoColumna.objects.create(tipo=d["tipo"], campo=d["campo"], nombre=d["nombre"], usuario=request.user)
        except IntegrityError:
            messages.error(request, f"«{d['nombre']}» ya está en el diccionario de ese tipo de archivo.")
        else:
            col = TIPOS[d["tipo"]].columna(d["campo"])
            registrar(Accion.DICCIONARIO, f"Agregó «{d['nombre']}» como nombre de «{col.nombre_claro}» "
                                          f"en {TIPOS[d['tipo']].nombre}", request=request,
                      despues={"tipo": d["tipo"], "campo": d["campo"], "nombre": d["nombre"]})
            messages.success(request, f"Listo: «{d['nombre']}» se reconocerá como «{col.nombre_claro}». "
                                      "Ya puedes volver a subir el archivo.")
            return redirect("cargas:diccionario")
    extra = {}
    for s in SinonimoColumna.objects.all():
        extra.setdefault((s.tipo, s.campo), []).append(s.nombre)
    tipos = [{
        "tipo": t,
        "columnas": [{"col": c, "extra": extra.get((t.clave, c.campo), [])} for c in t.columnas],
    } for t in TIPOS.values()]
    pedido = None
    if request.GET.get("tipo") in TIPOS and request.GET.get("campo"):
        try:
            pedido = TIPOS[request.GET["tipo"]].columna(request.GET["campo"])
        except StopIteration:
            pedido = None
    return render(request, "cargas/diccionario.html", {"tipos": tipos, "form": form, "pedido": pedido})
