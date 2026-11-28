"""Llena una base VACÍA con datos inventados para practicar y capacitar (RF-32).

Uso (con otra carpeta de datos, para no tocar la base real):
    set MAPI_DATOS=C:\\MapiControl\\demo
    python manage.py migrate
    python manage.py datos_demo

Crea el usuario «demo» (administrador) y sube, por el mismo camino que un usuario,
un stock, movimientos, ventas, una lista de precios, la malla y el informe de
bonificaciones de noviembre 2026. Todos los productos y montos son inventados.
"""

from datetime import date

from django.core.management.base import BaseCommand, CommandError

from apps.cargas import servicios as cargas
from apps.cargas.models import Carga
from apps.cargas.pruebas_util import (archivo, fila_mov, html_bonificaciones, html_movimientos, libro_stock,
                                      movimientos_basicos)
from apps.cuentas.models import Rol, Usuario

CLAVE_DEMO = "Demo.Mapi.2026"


class Command(BaseCommand):
    help = "Carga datos inventados en una base vacía, para practicar."

    def add_arguments(self, parser):
        parser.add_argument("--clave", default=CLAVE_DEMO, help="Contraseña del usuario demo.")

    def handle(self, *args, **opciones):
        # Las pruebas traen los Excel inventados; se importan aquí para no cargarlas siempre.
        from apps.comercial.tests import informe, libro_malla, libro_precios
        from apps.ventas.tests import FILAS, libro_ventas

        if Carga.objects.exists():
            raise CommandError("Esta base ya tiene cargas. Los datos de demostración solo van en una base vacía "
                               "(usa otra carpeta con MAPI_DATOS).")
        usuario = Usuario.objects.filter(username="demo").first()
        if usuario is None:
            usuario = Usuario.objects.create_user("demo", password=opciones["clave"], rol=Rol.ADMINISTRADOR,
                                                  first_name="Usuario", last_name="Demo")

        movimientos = movimientos_basicos()[:-1] + [
            fila_mov("900004", "B103-9", "2026-11-05", salidas="5", saldo="25", bodega="004",
                     nombre="GOMAS EJEMPLO 12X90GR")]
        ventas = [list(f) for f in FILAS]
        archivos = [
            (libro_stock(), "CONSOLIDADO 16-11-2026.xlsx", date(2026, 11, 16)),
            (html_movimientos(movimientos), "MOVIMIENTOS NOVIEMBRE.xls", None),
            (libro_ventas(ventas), "11_NOVIEMBRE.xlsx", date(2026, 11, 1)),
            (libro_precios(fecha="01.11.2026"), "LISTA DEMO NOVIEMBRE.xlsx", None),
            (libro_malla(), "MALLA NOVIEMBRE.xlsx", None),
            (informe(6), "INFORME BONIFICACIONES NOVIEMBRE.xls", None),
        ]
        for contenido, nombre, fecha in archivos:
            carga = cargas.crear_borrador(archivo(contenido, nombre), usuario)
            analisis = cargas.analizar(carga)
            carga, _ = cargas.confirmar(carga.pk, usuario, fecha or analisis.periodo_desde, analisis.periodo_hasta)
            self.stdout.write(f"  {nombre}: {carga.tipo}, {carga.filas_nuevas} filas nuevas")
        self.stdout.write(self.style.SUCCESS(f"Listo. Entra con el usuario «demo» y la contraseña {opciones['clave']}."))
