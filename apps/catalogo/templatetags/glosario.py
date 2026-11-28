"""Etiqueta para mostrar una abreviatura con su significado al pasar el cursor.

En cualquier plantilla:   {% abbr "CAJ" %}   →   <abbr title="Caja">CAJ</abbr>
"""

from django import template
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def abbr(texto):
    from apps.catalogo.models import TerminoGlosario

    significado = TerminoGlosario.diccionario().get(str(texto).upper())
    if not significado:
        return texto
    return format_html('<abbr title="{}" data-tooltip="{}">{}</abbr>', significado, significado, texto)
