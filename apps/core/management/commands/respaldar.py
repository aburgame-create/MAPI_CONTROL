from django.core.management.base import BaseCommand, CommandError

from apps.core.respaldos import hacer_respaldo


class Command(BaseCommand):
    help = "Hace un respaldo de la base de datos ahora mismo."

    def handle(self, *args, **opciones):
        registro = hacer_respaldo(manual=True)
        if not registro.correcto:
            raise CommandError(registro.mensaje)
        self.stdout.write(self.style.SUCCESS(f"{registro.mensaje}\nArchivo: {registro.archivo}"))
