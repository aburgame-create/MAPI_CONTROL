from django.db import migrations

HOJAS = [
    # (nombre, incluye IGV, es la que aplica a Mapi)
    ("DIM LIMA", True, True),
    ("TODO CANAL", True, False),
    ("DIM PROVINCIA", True, False),
    ("MAYORISTAS", True, False),
    ("FOODSERVICE", True, False),
    ("AUTOSERVICIOS", True, False),
]


def crear(apps, schema_editor):
    Configuracion = apps.get_model("core", "Configuracion")
    Hoja = apps.get_model("core", "HojaPrecios")
    Configuracion.objects.get_or_create(pk=1)
    for nombre, igv, usar in HOJAS:
        Hoja.objects.get_or_create(nombre=nombre, defaults={"incluye_igv": igv, "usar": usar})


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]
    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
