"""Servidor de Mapi Control para la PC de la oficina (entrega 8).

Usa Waitress (estable en Windows y sin configuración). Atiende a las PCs de la red
local en el puerto de MAPI_PUERTO (8000 por defecto)."""

import logging
import socket

from django.conf import settings
from django.core.management.base import BaseCommand

log = logging.getLogger("mapi")


class Command(BaseCommand):
    help = "Inicia el servidor de Mapi Control para la oficina (Waitress)."

    def add_arguments(self, parser):
        parser.add_argument("--puerto", type=int, default=None)
        parser.add_argument("--hilos", type=int, default=8)

    def handle(self, *args, **opciones):
        from waitress import serve

        from mapi.wsgi import application

        puerto = opciones["puerto"] or settings.MAPI_PUERTO
        try:
            nombre = socket.gethostname()
            ips = [ip for ip in socket.gethostbyname_ex(nombre)[2] if not ip.startswith("127.")]
        except OSError:
            nombre, ips = "esta PC", []
        self.stdout.write(f"Mapi Control listo. En esta PC: http://localhost:{puerto}")
        for ip in ips:
            self.stdout.write(f"Desde otras PCs de la oficina: http://{ip}:{puerto}  (o http://{nombre}:{puerto})")
        if settings.DEBUG:
            self.stdout.write("Aviso: MAPI_DEBUG=1 (modo prueba). En la PC de la oficina usa MAPI_DEBUG=0 en el .env.")
        log.info("Servidor iniciado en el puerto %s", puerto)
        serve(application, host="0.0.0.0", port=puerto, threads=opciones["hilos"], ident="Mapi Control")
