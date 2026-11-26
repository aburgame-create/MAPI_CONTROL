from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.auditoria.models import Accion
from apps.auditoria.servicios import diferencias, registrar

from .forms import CambiarClaveForm, LoginForm, RestablecerClaveForm, UsuarioCrearForm, UsuarioEditarForm
from .models import Rol, Usuario
from .permisos import rol_requerido


class LoginView(auth_views.LoginView):
    template_name = "cuentas/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


def cambiar_clave(request):
    """RF-03: cada usuario cambia su propia contraseña."""
    if request.method == "POST":
        form = CambiarClaveForm(request.user, request.POST)
        if form.is_valid():
            usuario = form.save()
            usuario.debe_cambiar_clave = False
            usuario.save(update_fields=["debe_cambiar_clave"])
            update_session_auth_hash(request, usuario)
            registrar(Accion.CLAVE_CAMBIADA, "Cambió su contraseña", request=request, objeto=usuario)
            messages.success(request, "Tu contraseña se cambió correctamente.")
            return redirect("core:inicio")
    else:
        form = CambiarClaveForm(request.user)
    return render(request, "cuentas/cambiar_clave.html", {"form": form})


# --- Administración de usuarios (solo Administrador) ------------------------

@rol_requerido(Rol.ADMINISTRADOR)
def usuarios_lista(request):
    q = request.GET.get("q", "").strip()
    usuarios = Usuario.objects.all()
    if q:
        usuarios = usuarios.filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
    return render(request, "cuentas/usuarios_lista.html", {"usuarios": usuarios, "q": q})


@rol_requerido(Rol.ADMINISTRADOR)
def usuario_crear(request):
    form = UsuarioCrearForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        registrar(Accion.USUARIO_CREADO, f"Creó el usuario {usuario.username}", request=request,
                  objeto=usuario, despues=usuario.datos_auditables())
        messages.success(request, f"Usuario «{usuario.username}» creado. Deberá cambiar su contraseña al entrar.")
        return redirect("cuentas:usuarios")
    return render(request, "cuentas/usuario_form.html", {"form": form, "titulo": "Nuevo usuario"})


@rol_requerido(Rol.ADMINISTRADOR)
def usuario_editar(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    antes = usuario.datos_auditables()
    form = UsuarioEditarForm(request.POST or None, instance=usuario, editor=request.user)
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        ant, nue = diferencias(antes, usuario.datos_auditables())
        if nue:
            registrar(Accion.USUARIO_EDITADO, f"Editó el usuario {usuario.username}", request=request,
                      objeto=usuario, antes=ant, despues=nue)
        messages.success(request, f"Usuario «{usuario.username}» guardado.")
        return redirect("cuentas:usuarios")
    return render(request, "cuentas/usuario_form.html",
                  {"form": form, "titulo": f"Editar usuario «{usuario.username}»", "usuario_obj": usuario})


@rol_requerido(Rol.ADMINISTRADOR)
def usuario_restablecer_clave(request, pk):
    """RF-02: el administrador pone una contraseña nueva sin ver la anterior."""
    usuario = get_object_or_404(Usuario, pk=pk)
    form = RestablecerClaveForm(usuario, request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        usuario.debe_cambiar_clave = usuario.pk != request.user.pk
        usuario.save(update_fields=["debe_cambiar_clave"])
        usuario.limpiar_intentos()
        if usuario.pk == request.user.pk:
            update_session_auth_hash(request, usuario)
        registrar(Accion.CLAVE_RESTABLECIDA, f"Restableció la contraseña de {usuario.username}",
                  request=request, objeto=usuario)
        messages.success(request, f"Contraseña de «{usuario.username}» restablecida. "
                                  "Deberá cambiarla la próxima vez que entre.")
        return redirect("cuentas:usuarios")
    return render(request, "cuentas/restablecer_clave.html", {"form": form, "usuario_obj": usuario})


@require_POST
@rol_requerido(Rol.ADMINISTRADOR)
def usuario_desbloquear(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    usuario.limpiar_intentos()
    registrar(Accion.DESBLOQUEO, f"Desbloqueó la cuenta de {usuario.username}", request=request, objeto=usuario)
    messages.success(request, f"Cuenta «{usuario.username}» desbloqueada.")
    return redirect("cuentas:usuarios")
