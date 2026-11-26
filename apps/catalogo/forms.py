import re

from django import forms

from .models import TerminoGlosario

PATRON_ABREV = r"[A-Za-zÁÉÍÓÚÑáéíóúñ0-9 ./%-]+"
PATRON_TEXTO = r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9 .,;:()%/+\-]+"


class TerminoForm(forms.ModelForm):
    class Meta:
        model = TerminoGlosario
        fields = ["abreviatura", "significado"]
        widgets = {
            "abreviatura": forms.TextInput(attrs={"maxlength": 30, "pattern": PATRON_ABREV,
                                                  "title": "Letras, números, espacio, punto, barra o guion"}),
            "significado": forms.TextInput(attrs={"maxlength": 200, "pattern": PATRON_TEXTO,
                                                  "title": "Texto sin símbolos raros"}),
        }

    def clean_abreviatura(self):
        valor = self.cleaned_data["abreviatura"].strip()
        if not re.fullmatch(PATRON_ABREV, valor):
            raise forms.ValidationError("Solo letras, números, espacio, punto, barra o guion.")
        existe = TerminoGlosario.objects.filter(abreviatura__iexact=valor).exclude(pk=self.instance.pk)
        if existe.exists():
            raise forms.ValidationError("Esa abreviatura ya está en el glosario.")
        return valor

    def clean_significado(self):
        valor = self.cleaned_data["significado"].strip()
        if not re.fullmatch(PATRON_TEXTO, valor):
            raise forms.ValidationError("Usa solo letras, números y signos de puntuación comunes.")
        return valor
