import re
from pathlib import Path

from django import forms
from django.forms import modelformset_factory

from .models import Configuracion, HojaPrecios


class ConfiguracionForm(forms.ModelForm):
    class Meta:
        model = Configuracion
        fields = [
            "tolerancia_precio_pct", "precio_referencia", "margen_sobre_dim_pct", "unidad_peso_excel", "igv_pct", "dias_sin_movimiento", "dias_pocos_inventario",
            "dias_sugerir_inactivo", "carpeta_respaldos", "dias_conservar_respaldos",
        ]
        widgets = {
            "tolerancia_precio_pct": forms.NumberInput(attrs={"step": "0.01", "min": "0", "max": "50"}),
            "margen_sobre_dim_pct": forms.NumberInput(attrs={"step": "0.01", "min": "0", "max": "100"}),
            "igv_pct": forms.NumberInput(attrs={"step": "0.01", "min": "0", "max": "50"}),
            "dias_sin_movimiento": forms.NumberInput(attrs={"min": "1", "max": "730"}),
            "dias_pocos_inventario": forms.NumberInput(attrs={"min": "1", "max": "365"}),
            "dias_sugerir_inactivo": forms.NumberInput(attrs={"min": "1", "max": "730"}),
            "dias_conservar_respaldos": forms.NumberInput(attrs={"min": "1", "max": "365"}),
            "carpeta_respaldos": forms.TextInput(attrs={"placeholder": r"Ejemplo: G:\Mi unidad\Respaldos Mapi"}),
        }

    def clean_carpeta_respaldos(self):
        valor = self.cleaned_data["carpeta_respaldos"].strip()
        if not valor:
            return ""
        if re.search(r'[<>"|?*]', valor):
            raise forms.ValidationError("La ruta tiene caracteres que Windows no permite (< > \" | ? *).")
        ruta = Path(valor)
        try:
            ruta.mkdir(parents=True, exist_ok=True)
            prueba = ruta / ".prueba_mapi"
            prueba.write_text("ok", encoding="utf-8")
            prueba.unlink()
        except OSError as error:
            raise forms.ValidationError(f"No se puede escribir en esa carpeta: {error}")
        return valor


class HojaPreciosForm(forms.ModelForm):
    class Meta:
        model = HojaPrecios
        fields = ["nombre", "incluye_igv", "usar"]
        widgets = {"nombre": forms.TextInput(attrs={"maxlength": 60, "pattern": r"[A-Za-z0-9ÁÉÍÓÚÑáéíóúñ ./-]+"})}

    def has_changed(self):
        # La fila vacía para agregar una hoja solo cuenta si se escribió un nombre.
        if not self.instance.pk:
            return bool((self.data.get(self.add_prefix("nombre")) or "").strip())
        return super().has_changed()

    def clean_nombre(self):
        valor = self.cleaned_data["nombre"].strip().upper()
        if not re.fullmatch(r"[A-Z0-9ÁÉÍÓÚÑ ./-]+", valor):
            raise forms.ValidationError("Solo letras, números, espacios, punto, guion y barra.")
        return valor


HojasFormSet = modelformset_factory(HojaPrecios, form=HojaPreciosForm, extra=1, can_delete=False)
