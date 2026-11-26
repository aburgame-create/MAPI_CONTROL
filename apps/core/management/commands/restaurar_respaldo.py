from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.core.respaldos import restaurar


class Command(BaseCommand):
    help = ("Reemplaza la base de datos por un respaldo. Detén el sistema antes. "
            "La base actual se guarda primero como «antes_de_restaurar_...».")

    def add_arguments(self, parser):
        parser.add_argument("archivo", help="Ruta del respaldo a restaurar")
        parser.add_argument("--si", action="store_true", help="Confirma sin preguntar")

    def handle(self, *args, archivo, si=False, **opciones):
        if not si:
            respuesta = input(f"Se reemplazará la base de datos por {archivo}. ¿Seguro? (escribe SI): ")
            if respuesta.strip().upper() != "SI":
                raise CommandError("Cancelado. No se cambió nada.")
        try:
            seguridad = restaurar(Path(archivo))
        except RuntimeError as error:
            raise CommandError(str(error))
        self.stdout.write(self.style.SUCCESS(
            f"Base de datos restaurada desde {archivo}.\nLa base anterior quedó guardada en {seguridad}."
        ))
