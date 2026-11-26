import re
from decimal import Decimal

from django import forms

from apps.cuentas.models import Rol

from .models import Marca, Producto

PATRON_TEXTO = r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9 .,;:()%/+\-#\n\r]*"
PATRON_MARCA = r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9 .&'\-]+"


class ProductoForm(forms.ModelForm):
    """RF-12: solo los campos propios de Mapi. Ventas y peso solo completa el peso."""

    marca_nueva = forms.CharField(
        label="…o escribe una marca nueva", required=False, max_length=60,
        widget=forms.TextInput(attrs={"maxlength": 60, "pattern": PATRON_MARCA}),
    )

    class Meta:
        model = Producto
        fields = ["marca", "peso_unitario_kg", "factor_caja", "factor_revisar", "inactivo_mapi", "notas"]
        labels = {"peso_unitario_kg": "Peso por unidad (kg)", "factor_caja": "Factor de empaque (unidades por caja)",
                  "factor_revisar": "Factor por revisar", "inactivo_mapi": "Inactivo en Mapi"}
        widgets = {
            "peso_unitario_kg": forms.NumberInput(attrs={"step": "0.0001", "min": "0.0001"}),
            "factor_caja": forms.NumberInput(attrs={"step": "1", "min": "1", "max": "100000"}),
            "notas": forms.Textarea(attrs={"rows": 3, "maxlength": 1000}),
        }
        help_texts = {
            "peso_unitario_kg": "Con decimales y mayor que 0. Ejemplo: 0.252 para 252 g.",
            "factor_caja": "Cuántas unidades trae una caja. Con él se calculan cajas y picos.",
        }

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["marca"].queryset = Marca.objects.all()
        self.fields["marca"].required = False
        if usuario is not None and usuario.rol == Rol.VENTAS:
            for nombre in list(self.fields):
                if nombre != "peso_unitario_kg":
                    del self.fields[nombre]

    def clean_peso_unitario_kg(self):
        valor = self.cleaned_data.get("peso_unitario_kg")
        if valor is not None and valor <= 0:
            raise forms.ValidationError("El peso debe ser mayor que 0.")
        if valor is not None and valor > Decimal("5000"):
            raise forms.ValidationError("El peso parece demasiado grande. Escríbelo en kilos.")
        return valor

    def clean_notas(self):
        valor = (self.cleaned_data.get("notas") or "").strip()
        if not re.fullmatch(PATRON_TEXTO, valor):
            raise forms.ValidationError("Las notas tienen símbolos no permitidos (como < > { } o comillas).")
        return valor

    def clean_marca_nueva(self):
        valor = (self.cleaned_data.get("marca_nueva") or "").strip().upper()
        if valor and not re.fullmatch(PATRON_MARCA, valor):
            raise forms.ValidationError("La marca solo puede tener letras, números, espacio, punto, & y guion.")
        return valor


class MarcaGrupoForm(forms.Form):
    """Asignar la marca general a una marca de ICON (RF-30)."""

    grupo = forms.IntegerField(widget=forms.HiddenInput)
    marca = forms.CharField(max_length=60, required=False,
                            widget=forms.TextInput(attrs={"maxlength": 60, "pattern": PATRON_MARCA,
                                                          "list": "marcas-existentes"}))

    def clean_marca(self):
        valor = (self.cleaned_data.get("marca") or "").strip().upper()
        if valor and not re.fullmatch(PATRON_MARCA, valor):
            raise forms.ValidationError("Solo letras, números, espacio, punto, & y guion.")
        return valor
