import math

from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, SetPasswordForm
from django.utils import timezone

from apps.auditoria.models import Accion
from apps.auditoria.servicios import registrar

from .models import Rol, Usuario

PATRON_USUARIO = "[A-Za-z0-9.]+"
PATRON_NOMBRE = "[A-Za-zÁÉÍÓÚÜÑáéíóúüñ' -]+"


class LoginForm(AuthenticationForm):
    """Login con bloqueo: 5 intentos fallidos seguidos bloquean 15 minutos."""

    error_messages = {
        "invalid_login": "Usuario o contraseña incorrectos. Revisa que no esté activado Bloq Mayús.",
        "inactive": "Esta cuenta está desactivada. Pide ayuda al administrador.",
    }

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(request, *args, **kwargs)
        self.fields["username"].label = "Usuario"
        self.fields["username"].widget.attrs.update({"autofocus": True, "autocomplete": "username"})
        self.fields["password"].label = "Contraseña"

    def clean(self):
        nombre = (self.cleaned_data.get("username") or "").strip()
        usuario = Usuario.objects.filter(username__iexact=nombre).first() if nombre else None

        if usuario is not None and usuario.esta_bloqueado():
            faltan = math.ceil((usuario.bloqueado_hasta - timezone.now()).total_seconds() / 60)
            registrar(Accion.LOGIN_FALLIDO, "Intentó entrar con la cuenta bloqueada",
                      request=self.request, usuario=usuario)
            raise forms.ValidationError(
                f"La cuenta está bloqueada por demasiados intentos fallidos. "
                f"Vuelve a intentar en {faltan} minuto{'s' if faltan != 1 else ''} "
                f"o pide al administrador que la desbloquee.",
                code="bloqueado",
            )
        if usuario is not None:
            self.cleaned_data["username"] = usuario.username
        try:
            return super().clean()
        except forms.ValidationError:
            if usuario is not None:
                bloqueada = usuario.registrar_intento_fallido()
                registrar(Accion.LOGIN_FALLIDO, "Contraseña incorrecta", request=self.request, usuario=usuario)
                if bloqueada:
                    registrar(Accion.BLOQUEO, "Cuenta bloqueada 15 minutos por 5 intentos fallidos",
                              request=self.request, usuario=usuario)
                    raise forms.ValidationError(
                        "Demasiados intentos fallidos: la cuenta quedó bloqueada 15 minutos.",
                        code="bloqueado",
                    )
            else:
                registrar(Accion.LOGIN_FALLIDO, "Usuario inexistente", request=self.request,
                          nombre_usuario=nombre)
            raise


class UsuarioCrearForm(forms.ModelForm):
    password1 = forms.CharField(
        label="Contraseña inicial", strip=False,
        widget=forms.PasswordInput(attrs={"minlength": 8, "autocomplete": "new-password"}),
        help_text="Mínimo 8 caracteres. El usuario deberá cambiarla al entrar.",
    )
    password2 = forms.CharField(
        label="Repite la contraseña", strip=False,
        widget=forms.PasswordInput(attrs={"minlength": 8, "autocomplete": "new-password"}),
    )

    class Meta:
        model = Usuario
        fields = ["username", "first_name", "last_name", "rol"]
        labels = {"username": "Usuario", "first_name": "Nombre", "last_name": "Apellido"}
        help_texts = {"username": "Solo letras, números y punto. Ejemplo: ana.perez"}
        widgets = {
            "username": forms.TextInput(attrs={"pattern": PATRON_USUARIO, "maxlength": 30,
                                               "title": "Solo letras, números y punto"}),
            "first_name": forms.TextInput(attrs={"pattern": PATRON_NOMBRE, "maxlength": 60,
                                                 "title": "Solo letras y espacios"}),
            "last_name": forms.TextInput(attrs={"pattern": PATRON_NOMBRE, "maxlength": 60,
                                                "title": "Solo letras y espacios"}),
        }

    def clean_username(self):
        nombre = self.cleaned_data["username"].strip()
        if Usuario.objects.filter(username__iexact=nombre).exists():
            raise forms.ValidationError("Ya existe un usuario con ese nombre.")
        return nombre

    def clean_first_name(self):
        return _validar_nombre(self.cleaned_data.get("first_name", ""))

    def clean_last_name(self):
        return _validar_nombre(self.cleaned_data.get("last_name", ""))

    def clean(self):
        datos = super().clean()
        p1, p2 = datos.get("password1"), datos.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Las dos contraseñas no son iguales.")
        elif p1:
            candidato = Usuario(username=datos.get("username", ""), first_name=datos.get("first_name", ""),
                                last_name=datos.get("last_name", ""))
            try:
                password_validation.validate_password(p1, candidato)
            except forms.ValidationError as e:
                self.add_error("password1", e)
        return datos

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.set_password(self.cleaned_data["password1"])
        usuario.debe_cambiar_clave = True
        if commit:
            usuario.save()
        return usuario


class UsuarioEditarForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ["first_name", "last_name", "rol", "is_active"]
        labels = {"first_name": "Nombre", "last_name": "Apellido", "is_active": "Activo (puede entrar)"}
        widgets = {
            "first_name": forms.TextInput(attrs={"pattern": PATRON_NOMBRE, "maxlength": 60}),
            "last_name": forms.TextInput(attrs={"pattern": PATRON_NOMBRE, "maxlength": 60}),
        }

    def __init__(self, *args, editor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.editor = editor

    def clean_first_name(self):
        return _validar_nombre(self.cleaned_data.get("first_name", ""))

    def clean_last_name(self):
        return _validar_nombre(self.cleaned_data.get("last_name", ""))

    def clean(self):
        datos = super().clean()
        if self.editor is not None and self.instance.pk == self.editor.pk:
            if datos.get("rol") != Rol.ADMINISTRADOR:
                self.add_error("rol", "No puedes quitarte a ti mismo el rol de Administrador.")
            if not datos.get("is_active"):
                self.add_error("is_active", "No puedes desactivar tu propia cuenta.")
        return datos


class RestablecerClaveForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_password1"].label = "Nueva contraseña"
        self.fields["new_password1"].widget.attrs["minlength"] = 8
        self.fields["new_password2"].label = "Repite la nueva contraseña"
        self.fields["new_password2"].widget.attrs["minlength"] = 8


class CambiarClaveForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = "Contraseña actual"
        self.fields["new_password1"].label = "Nueva contraseña"
        self.fields["new_password1"].widget.attrs["minlength"] = 8
        self.fields["new_password2"].label = "Repite la nueva contraseña"
        self.fields["new_password2"].widget.attrs["minlength"] = 8


def _validar_nombre(valor):
    import re

    valor = (valor or "").strip()
    if valor and not re.fullmatch(PATRON_NOMBRE, valor):
        raise forms.ValidationError("Solo letras y espacios.")
    return valor
