from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from apps.auditoria.models import Accion
from apps.auditoria.servicios import diferencias, registrar
from apps.cuentas.models import Rol
from apps.cuentas.permisos import TODOS, rol_requerido

from .forms import TerminoForm
from .models import TerminoGlosario


@rol_requerido(*TODOS)
def glosario(request):
    q = request.GET.get("q", "").strip()
    terminos = TerminoGlosario.objects.all()
    if q:
        terminos = [t for t in terminos if _sin_tildes(q) in _sin_tildes(f"{t.abreviatura} {t.significado}")]
    return render(request, "catalogo/glosario.html", {"terminos": terminos, "q": q})


@rol_requerido(Rol.ADMINISTRADOR)
def termino_editar(request, pk=None):
    termino = get_object_or_404(TerminoGlosario, pk=pk) if pk else None
    antes = termino.datos_auditables() if termino else None
    form = TerminoForm(request.POST or None, instance=termino)
    if request.method == "POST" and form.is_valid():
        termino = form.save()
        if antes is None:
            registrar(Accion.GLOSARIO, f"Agregó «{termino.abreviatura}» al glosario", request=request,
                      objeto=termino, despues=termino.datos_auditables())
        else:
            ant, nue = diferencias(antes, termino.datos_auditables())
            if nue:
                registrar(Accion.GLOSARIO, f"Editó «{termino.abreviatura}» en el glosario", request=request,
                          objeto=termino, antes=ant, despues=nue)
        messages.success(request, f"Término «{termino.abreviatura}» guardado.")
        return redirect("catalogo:glosario")
    titulo = f"Editar «{termino.abreviatura}»" if termino else "Nuevo término"
    return render(request, "catalogo/termino_form.html", {"form": form, "titulo": titulo})


def _sin_tildes(texto):
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
