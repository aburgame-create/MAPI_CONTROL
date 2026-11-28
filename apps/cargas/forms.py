import re

from django import forms

from .tipos import TIPOS

EXTENSIONES = (".xlsx", ".xls", ".xlsm", ".htm", ".html")


class SubirArchivoForm(forms.Form):
    archivo = forms.FileField(
        label="Archivo de Excel",
        widget=forms.ClearableFileInput(attrs={"accept": ",".join(EXTENSIONES)}),
        help_text="Excel de ICON o de Molitalia (.xlsx o .xls). El sistema reconoce el tipo por sus columnas.",
    )

    def clean_archivo(self):
        archivo = self.cleaned_data["archivo"]
        if not archivo.name.lower().endswith(EXTENSIONES):
            raise forms.ValidationError("Sube un archivo de Excel (.xlsx o .xls).")
        if archivo.size > 60 * 1024 * 1024:
            raise forms.ValidationError("El archivo pesa más de 60 MB.")
        return archivo


class ConfirmarForm(forms.Form):
    fecha = forms.DateField(label="Fecha de los datos", widget=forms.DateInput(attrs={"type": "date"},
                                                                              format="%Y-%m-%d"),
                            input_formats=["%Y-%m-%d", "%d/%m/%Y"])


class AnularForm(forms.Form):
    motivo = forms.CharField(label="Motivo de la anulación", min_length=5, max_length=300,
                             widget=forms.TextInput(attrs={"minlength": 5, "maxlength": 300}))


class SinonimoForm(forms.Form):
    tipo = forms.ChoiceField(label="Tipo de archivo")
    campo = forms.CharField(widget=forms.HiddenInput)
    nombre = forms.CharField(label="Nombre de la columna en el Excel", max_length=80,
                             widget=forms.TextInput(attrs={"maxlength": 80,
                                                           "pattern": r"[A-Za-z0-9ÁÉÍÓÚÜÑáéíóúüñ .%()/_-]+"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tipo"].choices = [(t.clave, t.nombre) for t in TIPOS.values()]

    def clean_nombre(self):
        valor = self.cleaned_data["nombre"].strip()
        if not re.fullmatch(r"[A-Za-z0-9ÁÉÍÓÚÜÑáéíóúüñ .%()/_-]+", valor):
            raise forms.ValidationError("Solo letras, números, espacios y . % ( ) / _ -")
        return valor

    def clean(self):
        datos = super().clean()
        tipo = TIPOS.get(datos.get("tipo"))
        if tipo and datos.get("campo") not in {c.campo for c in tipo.columnas}:
            raise forms.ValidationError("Esa columna no existe para ese tipo de archivo.")
        return datos


MESES = [(1, "Enero"), (2, "Febrero"), (3, "Marzo"), (4, "Abril"), (5, "Mayo"), (6, "Junio"), (7, "Julio"),
         (8, "Agosto"), (9, "Setiembre"), (10, "Octubre"), (11, "Noviembre"), (12, "Diciembre")]


class ConfirmarMesForm(forms.Form):
    """Para archivos mensuales: el mes sale del nombre y el año se confirma."""

    mes = forms.TypedChoiceField(label="Mes de los datos", choices=MESES, coerce=int)
    anio = forms.IntegerField(label="Año", min_value=2020, max_value=2100,
                              widget=forms.NumberInput(attrs={"min": 2020, "max": 2100}))

    def fecha(self):
        from datetime import date

        return date(self.cleaned_data["anio"], self.cleaned_data["mes"], 1)
