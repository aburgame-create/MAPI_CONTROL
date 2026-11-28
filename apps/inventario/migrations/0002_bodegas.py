from django.db import migrations

BODEGAS = [
    ("01", "BODEGA PRINCIPAL", "Principal", 1),
    ("0003", "BODEGA - MERMAS", "Mermas", 2),
    ("004", "ALMACÉN BONIFICACIÓN", "Bonificación", 3),
]


def crear(apps, schema_editor):
    Bodega = apps.get_model("inventario", "Bodega")
    for codigo, nombre, corto, orden in BODEGAS:
        Bodega.objects.get_or_create(codigo=codigo, defaults={"nombre": nombre, "nombre_corto": corto, "orden": orden})


class Migration(migrations.Migration):
    dependencies = [("inventario", "0001_initial")]
    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
