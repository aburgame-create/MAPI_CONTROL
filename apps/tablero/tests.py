"""Pruebas de la entrega 7: inicio e indicadores (datos inventados)."""

from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.cargas import servicios as cargas
from apps.cargas.pruebas_util import archivo, fila_mov, html_movimientos, libro_stock, movimientos_basicos
from apps.comercial.tests import libro_precios
from apps.cuentas.models import Rol, Usuario
from apps.ventas.tests import FILAS as FILAS_VENTAS
from apps.ventas.tests import libro_ventas

from . import servicios


class BaseTablero(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("rodrigo", password="Clave.Segura.2026", rol=Rol.ADMINISTRADOR)

    def subir(self, contenido, nombre, fecha=None):
        carga = cargas.crear_borrador(archivo(contenido, nombre), self.admin)
        carga, _ = cargas.confirmar(carga.pk, self.admin, fecha or cargas.analizar(carga).periodo_desde)
        return carga

    def cargar_todo(self):
        self.subir(libro_stock(), "CONSOLIDADO 16-11-2026.xlsx", date(2026, 11, 16))
        self.subir(html_movimientos(), "MOVIMIENTOS.xls")
        self.subir(libro_ventas(), "10_OCTUBRE.xlsx", date(2026, 10, 1))
        filas = [list(f) for f in FILAS_VENTAS]
        filas[0][5] = "1,500.00"
        self.subir(libro_ventas(filas), "11_NOVIEMBRE.xlsx", date(2026, 11, 1))
        self.subir(libro_precios(fecha="01.11.2026"), "LISTA NOVIEMBRE.xlsx")


class InicioTests(BaseTablero):
    def test_inicio_sin_datos(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse("core:inicio"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Discrepancias")
        self.assertContains(r, "Nunca se subió")

    def test_inicio_con_datos(self):
        self.cargar_todo()
        self.client.force_login(self.admin)
        r = self.client.get(reverse("core:inicio"))
        for texto in ("Estado de cargas", "Ventas del mes", "Noviembre 2026", "Bonificaciones", "Precios",
                      "Stock que preocupa", "sin precio en la lista"):
            self.assertContains(r, texto)

    def test_ventas_del_mes_contra_el_anterior(self):
        self.cargar_todo()
        v = servicios.ventas_del_mes()
        self.assertEqual(v["mes"], date(2026, 11, 1))
        self.assertEqual(v["importe"], Decimal("2450.00"))          # 1,500 + 300 + 600 + 50
        self.assertEqual(v["importe_pct"], Decimal("13.9"))         # contra 2,150.50 de octubre
        self.assertEqual(v["productos"][0]["p"].codigo, "900101")

    def test_estado_de_cargas(self):
        self.cargar_todo()
        filas = {f["tipo"].clave: f for f in servicios.estado_cargas(hoy=date(2026, 11, 20))["filas"]}
        self.assertTrue(filas["stock"]["al_dia"])
        self.assertTrue(filas["ventas"]["al_dia"])                 # basta con octubre
        self.assertFalse(filas["malla"]["al_dia"])
        self.assertIsNone(filas["malla"]["ultima"])
        self.assertFalse(servicios.estado_cargas(hoy=date(2026, 12, 5))["filas"][0]["al_dia"])

    def test_discrepancias(self):
        self.cargar_todo()
        bloques = {b["texto"].split(" (")[0]: b for b in servicios.discrepancias()["bloques"]}
        self.assertEqual(bloques["Productos vendidos sin precio en la lista del mes"]["cantidad"], 0)
        self.assertEqual(bloques["Productos vendidos sin peso por unidad"]["cantidad"], 1)   # la bolsa surtida
        self.assertIn("Precios vendidos que no cuadran con la lista", bloques)
        self.assertIn("Productos cuyo kardex no cuadra con el stock de ICON", bloques)

    def test_consulta_no_ve_ventas(self):
        consulta = Usuario.objects.create_user("lectura", password="Clave.Segura.2026", rol=Rol.CONSULTA)
        self.client.force_login(consulta)
        r = self.client.get(reverse("core:inicio"))
        self.assertNotContains(r, "Más vendidos")
        self.assertContains(r, "Stock que preocupa")


class IndicadoresTests(BaseTablero):
    def setUp(self):
        super().setUp()
        self.subir(libro_stock(), "CONSOLIDADO 16-11-2026.xlsx", date(2026, 11, 16))
        self.subir(html_movimientos(), "MOVIMIENTOS.xls")

    def test_indicadores_del_producto(self):
        datos = servicios.indicadores(date(2026, 11, 1))
        f = next(x for x in datos["filas"] if x["p"].codigo == "900001")
        # Del 1 al 7/11 (último movimiento, 7 días): ventas 35 − devolución 2 = 33 → 4.71 por día
        self.assertEqual(datos["dias_mes"], 7)
        self.assertEqual(f["vendido"], Decimal("33"))
        self.assertEqual(f["devuelto"], Decimal("2"))
        self.assertEqual(f["diario"], Decimal("4.71"))
        self.assertEqual(f["stock"], Decimal("292"))               # 278 principal + 14 mermas
        self.assertEqual(f["dias_inventario"], Decimal("61.9"))    # 292 / (33 / 7)
        self.assertEqual(f["rotacion"], Decimal("0.11"))
        self.assertEqual(f["dias_sin_mov"], 0)

    def test_filtro_por_bodega(self):
        datos = servicios.indicadores(date(2026, 11, 1), bodega="01")
        f = next(x for x in datos["filas"] if x["p"].codigo == "900001")
        self.assertEqual(f["stock"], Decimal("278"))

    def test_sin_movimiento_y_pocos_dias(self):
        movs = movimientos_basicos()[:-1]
        movs.append(fila_mov(
            "900003", "B1", "2026-11-03", salidas="2", saldo="0", nombre="FIDEO MUESTRA 12X1 KG"))
        self.subir(html_movimientos(movs), "MOVIMIENTOS 2.xls")
        datos = servicios.indicadores(date(2026, 11, 1))
        fideo = next(x for x in datos["filas"] if x["p"].codigo == "900003")
        self.assertTrue(fideo["pocos_dias"])                       # 1 en stock y vende 2 en 7 días: 3.5 días

    def test_pantalla_filtros_y_exportar(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse("tablero:indicadores") + "?mes=2026-11&q=caramelos")
        self.assertContains(r, "900001")
        self.assertNotContains(r, "GALLETA ENSAYO")
        r = self.client.get(reverse("tablero:indicadores") + "?mes=2026-11&solo=devoluciones")
        self.assertContains(r, "900001")
        r = self.client.get(reverse("tablero:indicadores") + "?mes=2026-11&bodega=01&exportar=1")
        self.assertIn("spreadsheetml", r["Content-Type"])
