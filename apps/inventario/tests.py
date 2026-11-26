from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.cargas import servicios
from apps.cargas.models import EstadoCarga
from apps.cargas.pruebas_util import (archivo, fila_mov, html_bonificaciones, html_movimientos, libro_stock,
                                      movimientos_basicos)
from apps.catalogo.models import Producto
from apps.cuentas.models import Rol, Usuario

from .kardex import kardex, resumen_mensual
from .models import BonificacionEntregada, Bodega, MovimientoFila, TipoMovimiento


class KardexTests(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("rodrigo", password="Clave.Segura.2026", rol=Rol.ADMINISTRADOR)
        self.principal = Bodega.objects.get(codigo="01")

    def subir(self, contenido, nombre, fecha=None):
        c = servicios.crear_borrador(archivo(contenido, nombre), self.admin)
        return servicios.confirmar(c.pk, self.admin, fecha)[0]

    def test_lector_clasifica_cada_movimiento(self):
        carga = self.subir(html_movimientos(), "MOVIMIENTOS.xls")
        self.assertEqual(carga.tipo, "movimientos")
        self.assertEqual((carga.periodo_desde, carga.periodo_hasta), (date(2026, 10, 31), date(2026, 11, 7)))
        self.assertEqual(carga.filas_leidas, 7)  # el subtotal sin código se ignora
        tipos = list(MovimientoFila.objects.order_by("fila_excel").values_list("tipo", flat=True))
        self.assertEqual(tipos, [TipoMovimiento.SALDO_INICIAL, TipoMovimiento.COMPRA, TipoMovimiento.VENTA,
                                 TipoMovimiento.VENTA, TipoMovimiento.VENTA, TipoMovimiento.DEVOLUCION,
                                 TipoMovimiento.TRASLADO])
        # El producto no existía: se crea desde los movimientos
        self.assertTrue(Producto.objects.filter(codigo="900001").exists())

    def test_saldo_del_kardex_dia_por_dia(self):
        self.subir(html_movimientos(), "MOVIMIENTOS.xls")
        p = Producto.objects.get(codigo="900001")
        datos = kardex(p, self.principal)
        saldos = [f["saldo_icon"] for f in datos["filas"]]
        self.assertEqual(saldos, [100, 150, 140, 135, 115, 117, 113])
        self.assertEqual(datos["saldo_icon"], Decimal(113))
        self.assertTrue(all(not f["nota"] for f in datos["filas"]))  # coincide con el saldo de ICON
        # Con «desde», lo anterior se acumula sin mostrarse
        datos = kardex(p, self.principal, desde=date(2026, 11, 4))
        self.assertEqual(datos["inicial"], (Decimal(140), Decimal(140)))
        self.assertEqual(datos["filas"][0]["documento"], "F103-2")

    def test_bonificacion_entregada_resta_en_el_saldo_real(self):
        self.subir(html_movimientos(), "MOVIMIENTOS.xls")
        carga = self.subir(html_bonificaciones(), "informe bonificaciones.xls")
        self.assertEqual(carga.tipo, "bonif_entregadas")
        self.assertEqual((carga.periodo_desde, carga.periodo_hasta), (date(2026, 11, 1), date(2026, 11, 9)))
        b = BonificacionEntregada.objects.get()
        self.assertEqual((b.mecanica, b.factura, b.unidades), ("DTS09999", "B103-9", Decimal(3)))
        datos = kardex(Producto.objects.get(codigo="900001"), self.principal)
        self.assertEqual(datos["saldo_icon"], Decimal(113))
        self.assertEqual(datos["saldo_real"], Decimal(110))

    def test_reemplazo_por_rango_no_duplica_y_anular_restaura(self):
        primera = self.subir(html_movimientos(), "MOVIMIENTOS 1.xls")
        # Segundo reporte que se traslapa (del 05/11 al 08/11) con una venta distinta
        filas = [
            fila_mov("900001", "SALDO INI", "2026-11-04", ingresos="135", saldo="135"),
            fila_mov("900001", "NTP3", "2026-11-05", salidas="25", saldo="110"),
            fila_mov("900001", "B103-9", "2026-11-08", salidas="1", saldo="109"),
        ]
        segunda = self.subir(html_movimientos(filas), "MOVIMIENTOS 2.xls")
        self.assertGreater(segunda.filas_reemplazadas, 0)
        vigentes = MovimientoFila.objects.vigentes()
        # Del 04/11 al 08/11 cuenta solo la segunda carga; lo anterior sigue de la primera
        self.assertFalse(vigentes.filter(carga=primera, fecha__gte=date(2026, 11, 4)).exists())
        self.assertTrue(vigentes.filter(carga=primera, fecha__lt=date(2026, 11, 4)).exists())
        primera.refresh_from_db()
        self.assertEqual(primera.estado, EstadoCarga.VIGENTE)  # solo se reemplazó una parte
        servicios.anular(segunda.pk, self.admin, "Era una prueba")
        self.assertEqual(MovimientoFila.objects.vigentes().count(), 7)
        self.assertEqual(MovimientoFila.objects.count(), 10)  # nada se borra

    def test_resubir_igual_rango_reemplaza_toda_la_carga(self):
        primera = self.subir(html_movimientos(), "MOVIMIENTOS.xls")
        filas = movimientos_basicos()
        filas[2] = fila_mov("900001", "B103-1", "2026-11-03", salidas="11", saldo="139")
        self.subir(html_movimientos(filas), "MOVIMIENTOS corregido.xls")
        primera.refresh_from_db()
        self.assertEqual(primera.estado, EstadoCarga.REEMPLAZADA)
        self.assertEqual(MovimientoFila.objects.vigentes().count(), 7)

    def test_resumen_mensual_cruza_con_stock(self):
        self.subir(html_movimientos(), "MOVIMIENTOS.xls")
        self.subir(html_bonificaciones(), "informe bonificaciones.xls")
        # Stock de ICON del 07/11: 110 en Principal (113 de movimientos − 3 regaladas)
        filas = [[900001, "CARAMELOS PRUEBA 25 X 252 GR", "0185 - DULCERA", "01", "BODEGA PRINCIPAL", "110.00", 4,
                  "10.00", "100.00", 27720, None]]
        self.subir(libro_stock(filas), "CONSOLIDADO 07-11-2026.xlsx", date(2026, 11, 7))
        datos = resumen_mensual(2026, 11, self.principal)
        fila = next(f for f in datos["filas"] if f["p"].codigo == "900001")
        self.assertEqual(datos["fecha_stock"], date(2026, 11, 7))
        self.assertEqual(fila["inicial"], Decimal(100))
        self.assertEqual(fila["compra"], Decimal(50))
        self.assertEqual(fila["venta"], Decimal(35))
        self.assertEqual(fila["devolucion"], Decimal(2))
        self.assertEqual(fila["traslado_sale"], Decimal(4))
        self.assertEqual(fila["bonificacion"], Decimal(3))
        self.assertEqual(fila["dif_sin_bonif"], Decimal(-3))
        self.assertEqual(fila["dif_con_bonif"], Decimal(0))
        self.assertTrue(fila["explica_bonif"])

    def test_pantallas_y_permisos(self):
        self.subir(html_movimientos(), "MOVIMIENTOS.xls")
        self.client.force_login(self.admin)
        r = self.client.get(reverse("inventario:kardex"), {"q": "900001"})
        self.assertContains(r, "B103-1")
        r = self.client.get(reverse("inventario:kardex"), {"q": "900001", "exportar": "excel"})
        self.assertIn("spreadsheetml", r["Content-Type"])
        r = self.client.get(reverse("inventario:resumen"), {"solo": "todos"})
        self.assertContains(r, "900001")
        ana = Usuario.objects.create_user("ana", password="Clave.Segura.2026", rol=Rol.VENTAS)
        self.client.force_login(ana)
        self.assertEqual(self.client.get(reverse("inventario:kardex")).status_code, 403)
        # Ventas sí puede subir el informe de bonificaciones, pero no los movimientos
        carga = servicios.crear_borrador(archivo(html_bonificaciones(), "informe.xls"), ana)
        self.assertEqual(carga.tipo, "bonif_entregadas")
        with self.assertRaisesMessage(servicios.ErrorCarga, "Tu rol no permite"):
            filas = movimientos_basicos()
            filas[1] = fila_mov("900001", "0", "2026-11-02", ingresos="51", saldo="151")
            servicios.crear_borrador(archivo(html_movimientos(filas), "MOV.xls"), ana)

    def test_sugeridos_inactivos_exige_sin_movimiento(self):
        from apps.catalogo.servicios import sugeridos_inactivos
        filas = [[900001, "CARAMELOS PRUEBA 25 X 252 GR", None, "01", "BODEGA PRINCIPAL", "1.00", 0, "1.00", "1", 252, None],
                 [900002, "OTRO PRODUCTO 6X1KG", None, "01", "BODEGA PRINCIPAL", "1.00", 0, "1.00", "1", 1000, None]]
        self.subir(libro_stock(filas), "CONSOLIDADO 07-11-2026.xlsx", date(2026, 11, 7))
        self.assertEqual(set(sugeridos_inactivos().values_list("codigo", flat=True)), {"900001", "900002"})
        self.subir(html_movimientos(), "MOVIMIENTOS.xls")  # 900001 sí se movió
        self.assertEqual(set(sugeridos_inactivos().values_list("codigo", flat=True)), {"900002"})
