from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.core.models import RegistroRespaldo
from apps.core.respaldos import listar_archivos, probar_restauracion


class Command(BaseCommand):
    help = "Prueba que un respaldo se pueda restaurar (por defecto, el más reciente). No cambia nada."

    def add_arguments(self, parser):
        parser.add_argument("archivo", nargs="?", help="Ruta del respaldo a probar")

    def handle(self, *args, archivo=None, **opciones):
        if archivo is None:
            archivos = listar_archivos()
            if not archivos:
                raise CommandError("No hay respaldos en la carpeta configurada.")
            archivo = archivos[0]
        ok, mensaje = probar_restauracion(Path(archivo))
        if not ok:
            raise CommandError(mensaje)
        RegistroRespaldo.objects.filter(archivo=str(archivo)).update(restauracion_probada=True, restauracion_probada_el=timezone.now())
        self.stdout.write(self.style.SUCCESS(f"{archivo}\n{mensaje}"))
