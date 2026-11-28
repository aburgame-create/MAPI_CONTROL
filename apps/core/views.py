from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.auditoria.models import Accion
from apps.auditoria.servicios import diferencias, registrar
from apps.cuentas.models import Rol
from apps.cuentas.permisos import TODOS, rol_requerido

from . import respaldos
from .forms import ConfiguracionForm, HojasFormSet
from .models import Configuracion, HojaPrecios, RegistroRespaldo


@rol_requerido(*TODOS)
def inicio(request):
    from apps.tablero import servicios as tablero

    rol = request.user.rol
    contexto = {"respaldo": respaldos.estado_respaldo(), "cargas": tablero.estado_cargas(),
                "discrepancias": tablero.discrepancias(), "precios": tablero.precios_resumen(),
                "bonificaciones": tablero.bonificaciones_resumen()}
    if rol in (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS):
        contexto["ver_ventas"] = True
        contexto["ventas"] = tablero.ventas_del_mes()
    if rol in (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.CONSULTA):
        contexto["ver_stock"] = True
        contexto["stock"] = tablero.stock_que_preocupa()
    return render(request, "core/inicio.html", contexto)


@rol_requerido(Rol.ADMINISTRADOR)
def configuracion(request):
    config = Configuracion.actual()
    antes = config.datos_auditables()
    hojas_antes = {h.nombre: {"incluye IGV": h.incluye_igv, "aplica a Mapi": h.usar} for h in HojaPrecios.objects.all()}
    form = ConfiguracionForm(request.POST or None, instance=config, prefix="cfg")
    hojas = HojasFormSet(request.POST or None, queryset=HojaPrecios.objects.all(), prefix="hojas")
    if request.method == "POST" and form.is_valid() and hojas.is_valid():
        with transaction.atomic():
            config = form.save()
            hojas.save()
            ant, nue = diferencias(antes, config.datos_auditables())
            hojas_despues = {h.nombre: {"incluye IGV": h.incluye_igv, "aplica a Mapi": h.usar}
                             for h in HojaPrecios.objects.all()}
            h_ant, h_nue = diferencias(hojas_antes, hojas_despues)
            if h_nue:
                ant["hojas de precios"] = h_ant
                nue["hojas de precios"] = h_nue
            if nue:
                registrar(Accion.CONFIGURACION, "Cambió la configuración del sistema", request=request,
                          objeto=config, antes=ant, despues=nue)
        messages.success(request, "Configuración guardada.")
        return redirect("core:configuracion")
    return render(request, "core/configuracion.html", {"form": form, "hojas": hojas})


@rol_requerido(Rol.ADMINISTRADOR)
def respaldos_lista(request):
    config = Configuracion.actual()
    contexto = {
        "estado": respaldos.estado_respaldo(),
        "registros": RegistroRespaldo.objects.all()[:60],
        "carpeta": config.ruta_respaldos(),
        "dias": config.dias_conservar_respaldos,
        "archivos": respaldos.listar_archivos()[:5],
    }
    return render(request, "core/respaldos.html", contexto)


@require_POST
@rol_requerido(Rol.ADMINISTRADOR)
def respaldar_ahora(request):
    registro = respaldos.hacer_respaldo(manual=True)
    registrar(Accion.RESPALDO, registro.mensaje, request=request, objeto=registro)
    if registro.correcto:
        messages.success(request, f"{registro.mensaje} Archivo: {registro.archivo}")
    else:
        messages.error(request, registro.mensaje)
    return redirect("core:respaldos")


@require_POST
@rol_requerido(Rol.ADMINISTRADOR)
def probar_respaldo(request, pk):
    registro = RegistroRespaldo.objects.filter(pk=pk, correcto=True).first()
    if registro is None:
        messages.error(request, "Ese respaldo no existe.")
        return redirect("core:respaldos")
    ok, mensaje = respaldos.probar_restauracion(registro.archivo)
    if ok:
        RegistroRespaldo.objects.filter(pk=pk).update(restauracion_probada=True, restauracion_probada_el=timezone.now())
        messages.success(request, mensaje)
    else:
        messages.error(request, mensaje)
    registrar(Accion.RESPALDO, f"Probó restaurar el respaldo: {mensaje}", request=request, objeto=registro)
    return redirect("core:respaldos")


def error_403(request, exception=None):
    return render(request, "403.html", status=403)


def error_404(request, exception=None):
    return render(request, "404.html", status=404)
