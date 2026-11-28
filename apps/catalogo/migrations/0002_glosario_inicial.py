from django.db import migrations

TERMINOS = [
    ("CAJ", "Caja"),
    ("UN", "Unidad"),
    ("PIC", "Picos: unidades sueltas que no completan una caja"),
    ("Factor", "Unidades por caja"),
    ("KG", "Kilogramos"),
    ("GR", "Gramos"),
    ("IGV", "Impuesto General a las Ventas (18%)"),
    ("Kardex", "Registro de entradas, salidas y saldo de un producto"),
    ("Días de inv.", "Días de inventario: para cuántos días alcanza el stock al ritmo de venta actual"),
    ("DP", "Display: presentación con varias unidades"),
    ("BOL", "Bolsa"),
    ("DTS", "Código de una mecánica de bonificación de Molitalia"),
    ("DIM", "Distribuidor (lista de precios DIM Lima de Molitalia)"),
    ("NTP", "Nota de pedido"),
]


def crear(apps, schema_editor):
    Termino = apps.get_model("catalogo", "TerminoGlosario")
    for abreviatura, significado in TERMINOS:
        Termino.objects.get_or_create(abreviatura=abreviatura, defaults={"significado": significado})


class Migration(migrations.Migration):
    dependencies = [("catalogo", "0001_initial")]
    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
