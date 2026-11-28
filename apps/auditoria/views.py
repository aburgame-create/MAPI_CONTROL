import json
from datetime import datetime, time

from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils import timezone

from apps.core.exportar import respuesta_excel
from apps.cuentas.models import Rol, Usuario
from apps.cuentas.permisos import rol_requerido

from .models import Accion, RegistroAuditoria


def _fecha(texto):
    for formato in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(texto, formato).date()
        except (TypeError, ValueError):
            continue
    return None


def _filtrar(request):
    registros = RegistroAuditoria.objects.select_related("usuario")
    filtros = {
        "usuario": request.GET.get("usuario", "").strip(),
        "accion": request.GET.get("accion", "").strip(),
        "desde": request.GET.get("desde", "").strip(),
        "hasta": request.GET.get("hasta", "").strip(),
    }
    errores = []
    if filtros["usuario"]:
        registros = registros.filter(nombre_usuario__iexact=filtros["usuario"])
    if filtros["accion"] in Accion.values:
        registros = registros.filter(accion=filtros["accion"])
    zona = timezone.get_current_timezone()
    desde, hasta = _fecha(filtros["desde"]), _fecha(filtros["hasta"])
    if filtros["desde"] and desde is None:
        errores.append("La fecha «desde» no es válida.")
    if filtros["hasta"] and hasta is None:
        errores.append("La fecha «hasta» no es válida.")
    if desde:
        registros = registros.filter(fecha__gte=datetime.combine(desde, time.min, tzinfo=zona))
    if hasta:
        registros = registros.filter(fecha__lte=datetime.combine(hasta, time.max, tzinfo=zona))
    if desde and hasta and desde > hasta:
        errores.append("La fecha «desde» es posterior a «hasta».")
    return registros, filtros, errores


def _texto(valor):
    if valor in (None, "", {}):
        return ""
    return json.dumps(valor, ensure_ascii=False)


@rol_requerido(Rol.ADMINISTRADOR)
def lista(request):
    registros, filtros, errores = _filtrar(request)
    if request.GET.get("exportar") == "excel":
        filas = (
            (r.fecha, r.nombre_usuario, r.get_accion_display(), r.descripcion,
             r.objeto_tipo, r.objeto_id, _texto(r.valor_anterior), _texto(r.valor_nuevo), r.ip or "")
            for r in registros.iterator()
        )
        nombre = f"auditoria_{timezone.localdate():%Y-%m-%d}.xlsx"
        return respuesta_excel(nombre, "Auditoría",
                               ["Fecha", "Usuario", "Acción", "Descripción", "Tipo de dato", "Id",
                                "Valor anterior", "Valor nuevo", "IP"], filas)
    pagina = Paginator(registros, 50).get_page(request.GET.get("pagina"))
    consulta = request.GET.copy()
    consulta.pop("pagina", None)
    return render(request, "auditoria/lista.html", {
        "pagina": pagina,
        "filtros": filtros,
        "errores": errores,
        "acciones": Accion.choices,
        "usuarios": Usuario.objects.order_by("username").values_list("username", flat=True),
        "consulta": consulta.urlencode(),
    })
