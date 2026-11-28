"""Pruebas de la entrega 4: ventas del mes y peso vendido (datos inventados)."""

import io
from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from apps.auditoria.models import Accion, RegistroAuditoria
from apps.cargas import servicios as cargas
from apps.cargas.models import EstadoCarga
from apps.cargas.pruebas_util import archivo
from apps.catalogo.models import OrigenDato, Producto
from apps.cuentas.models import Rol, Usuario

from . import servicios
from .models import VentaFila

ENCABEZADO = ["Vendedor", "Categoria", "Linea", "CODIGO", "Producto", "Ventas", "Presupuesto", "Ejecución", "Sku",
              "Cantidad neta", "PESO"]

FILAS = [
    ["V01 - VENDEDOR UNO", "016 - GALLETAS DEMO", "1 - ALIMENTOS", 900101, "900101 - GALLETA PRUEBA 12X6X40GR",
     "1,200.50", 0, 0, 1, "240.00", None],
    ["V01 - VENDEDOR UNO", "020 - PASTAS DEMO", "1 - ALIMENTOS", 900102, "900102 - FIDEO ENSAYO 20X250 GR.",
     "300.00", 0, 0, 1, "100.00", None],
    ["V02 - VENDEDOR DOS", "016 - GALLETAS DEMO", "1 - ALIMENTOS", 900101, "900101 - GALLETA PRUEBA 12X6X40GR",
     "600.00", 0, 0, 1, "120.00", None],
    ["V02 - VENDEDOR DOS", "030 - DULCES DEMO", "2 - CONFITERIA", 900103, "900103 - BOLSA SURTIDA SIN PESO",
     "50.00", 0, 0, 1, "10.00", None],
]


def libro_ventas(filas=None):
    wb = Workbook()
    ws = wb.active
    ws.append(["INFORME DE VENTAS"])
    ws.append([])
    ws.append(ENCABEZADO)
    for f in (FILAS if filas is None else filas):
        ws.append(f)
    ws.append([None, None, None, "Sub", "Sub Total", "2,150.50"])
    # Como ICON: al final, el catálogo sin vendedor y en cero (no son ventas)
    ws.append([None, "0 - SIN CATEGORIA", "1 - ALIMENTOS", 900199, "900199 - PRODUCTO SIN VENTA 10X1 KG", 0, 0, 0, 0, 0, None])
    ws.append(["Total", None, None, None, None, "2,150.50"])
    salida = io.BytesIO()
    wb.save(salida)
    return salida.getvalue()


class BaseVentas(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("rodrigo", password="Clave.Segura.2026", rol=Rol.ADMINISTRADOR)

    def subir(self, contenido=None, nombre="01_ENERO.xlsx", mes=date(2026, 1, 1)):
        carga = cargas.crear_borrador(archivo(contenido or libro_ventas(), nombre), self.admin)
        carga, _ = cargas.confirmar(carga.pk, self.admin, mes)
        return carga


class LectorVentasTests(BaseVentas):
    def test_carga_ventas_del_mes(self):
        carga = self.subir()
        self.assertEqual(carga.tipo, "ventas")
        self.assertEqual(carga.estado, EstadoCarga.VIGENTE)
        self.assertEqual(carga.periodo_desde, date(2026, 1, 1))
        self.assertEqual(VentaFila.objects.count(), 4)        # sin Sub Total, Total ni catálogo en cero
        self.assertEqual(carga.filas_rechazadas, 0)
        self.assertFalse(Producto.objects.filter(codigo="900199").exists())
        galleta = Producto.objects.get(codigo="900101")
        self.assertEqual(galleta.nombre, "GALLETA PRUEBA 12X6X40GR")   # sin el código delante
        self.assertEqual(galleta.division, "ALIMENTOS")
        self.assertEqual(galleta.familia, "GALLETAS DEMO")
        fila = VentaFila.objects.get(vendedor="V01 - VENDEDOR UNO", producto=galleta)
        self.assertEqual(fila.importe, Decimal("1200.50"))
        self.assertEqual(fila.unidades, Decimal("240"))
        self.assertEqual(fila.fila_excel, 4)

    def test_el_mes_sale_del_nombre(self):
        carga = cargas.crear_borrador(archivo(libro_ventas(), "01_ENERO.xlsx"), self.admin)
        analisis = cargas.analizar(carga)
        self.assertEqual(analisis.periodo_desde.month, 1)
        self.assertEqual(analisis.periodo_desde.day, 1)
        self.assertFalse(analisis.periodo_obligatorio)

    def test_volver_a_subir_el_mes_reemplaza(self):
        primera = self.subir()
        filas = [list(f) for f in FILAS]
        filas[0][9] = "250.00"
        segunda = self.subir(libro_ventas(filas), nombre="01_ENERO corregido.xlsx")
        primera.refresh_from_db()
        self.assertEqual(primera.estado, EstadoCarga.REEMPLAZADA)
        self.assertEqual(VentaFila.objects.vigentes().count(), 4)
        self.assertEqual(VentaFila.objects.vigentes().get(vendedor="V01 - VENDEDOR UNO", producto__codigo="900101")
                         .unidades, Decimal("250"))
        cargas.anular(segunda.pk, self.admin, "Subí el archivo equivocado")
        primera.refresh_from_db()
        self.assertEqual(primera.estado, EstadoCarga.VIGENTE)
        self.assertEqual(VentaFila.objects.vigentes().get(vendedor="V01 - VENDEDOR UNO", producto__codigo="900101")
                         .unidades, Decimal("240"))

    def test_otro_mes_no_reemplaza(self):
        self.subir()
        self.subir(libro_ventas(FILAS[:1]), nombre="02_FEBRERO.xlsx", mes=date(2026, 2, 1))
        self.assertEqual(VentaFila.objects.vigentes().count(), 5)
        self.assertEqual(servicios.meses_con_ventas(), [date(2026, 2, 1), date(2026, 1, 1)])

    def test_fila_repetida_se_rechaza(self):
        carga = self.subir(libro_ventas(FILAS + [FILAS[0]]))
        self.assertEqual(carga.filas_rechazadas, 1)
        self.assertEqual(VentaFila.objects.count(), 4)


class PesoVendidoTests(BaseVentas):
    def test_totales_y_pendientes(self):
        self.subir()
        datos = servicios.peso_vendido(date(2026, 1, 1))
        # Galleta: 360 un × 0.040 kg = 14.4 kg; fideo: 100 × 0.250 = 25 kg; bolsa: sin peso
        self.assertEqual(datos["total"]["kg"], Decimal("39.400"))
        self.assertEqual(datos["total"]["unidades_sin_peso"], Decimal("10"))
        self.assertEqual([d["p"].codigo for d in datos["pendientes"]], ["900103"])
        divisiones = dict(datos["divisiones"])
        self.assertEqual(divisiones["ALIMENTOS"]["kg"], Decimal("39.400"))
        vendedores = dict(datos["vendedores"])
        self.assertEqual(vendedores["V02 - VENDEDOR DOS"]["sin_peso"], 1)

    def test_excel_para_ana_llena_peso(self):
        self.subir()
        contenido, nombre, sin_peso = servicios.excel_para_ana(date(2026, 1, 1))
        self.assertEqual(nombre, "01_ENERO_con_peso.xlsx")
        self.assertEqual(sin_peso, 1)
        hoja = load_workbook(io.BytesIO(contenido)).active
        self.assertEqual(hoja.cell(row=3, column=11).value, "PESO")
        self.assertAlmostEqual(hoja.cell(row=4, column=11).value, 9.6)    # 240 × 0.040
        self.assertAlmostEqual(hoja.cell(row=5, column=11).value, 25.0)
        self.assertIsNone(hoja.cell(row=7, column=11).value)              # sin peso
        self.assertEqual(hoja.cell(row=4, column=1).value, "V01 - VENDEDOR UNO")  # el resto queda igual

    def test_sin_ventas_del_mes(self):
        self.assertEqual(servicios.excel_para_ana(date(2026, 3, 1)), (None, None, 0))


class PantallasTests(BaseVentas):
    def setUp(self):
        super().setUp()
        self.subir()
        self.client.force_login(self.admin)

    def test_pantalla_peso_vendido(self):
        r = self.client.get(reverse("ventas:peso"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "900103")
        r = self.client.get(reverse("ventas:peso") + "?mes=2026-01&exportar=productos")
        self.assertEqual(r["Content-Type"].split(";")[0],
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    def test_descargar_excel_para_ana(self):
        r = self.client.get(reverse("ventas:excel_ana") + "?mes=2026-01")
        self.assertEqual(r.status_code, 200)
        self.assertIn("01_ENERO_con_peso.xlsx", r["Content-Disposition"])

    def test_completar_peso_a_mano(self):
        p = Producto.objects.get(codigo="900103")
        r = self.client.post(reverse("ventas:guardar_peso"), {"producto": p.pk, "peso": "0,5", "mes": "2026-01"})
        self.assertRedirects(r, reverse("ventas:peso") + "?mes=2026-01")
        p.refresh_from_db()
        self.assertEqual(p.peso_unitario_kg, Decimal("0.5000"))
        self.assertEqual(p.peso_origen, OrigenDato.MANUAL)
        self.assertTrue(RegistroAuditoria.objects.filter(accion=Accion.PRODUCTO, descripcion__contains="900103").exists())
        self.assertEqual(servicios.peso_vendido(date(2026, 1, 1))["pendientes"], [])

    def test_peso_invalido_no_se_guarda(self):
        p = Producto.objects.get(codigo="900103")
        for valor in ("abc", "0", "-1"):
            self.client.post(reverse("ventas:guardar_peso"), {"producto": p.pk, "peso": valor})
        p.refresh_from_db()
        self.assertIsNone(p.peso_unitario_kg)

    def test_rol_sin_permiso(self):
        otro = Usuario.objects.create_user("consulta", password="Clave.Segura.2026", rol=Rol.CONSULTA)
        self.client.force_login(otro)
        self.assertEqual(self.client.get(reverse("ventas:peso")).status_code, 403)


class PesoEnGramosTests(BaseVentas):
    def test_excel_para_ana_en_gramos(self):
        from apps.core.models import Configuracion

        Configuracion.actual()
        Configuracion.objects.filter(pk=1).update(unidad_peso_excel="g")
        self.subir()
        contenido, _, _ = servicios.excel_para_ana(date(2026, 1, 1))
        hoja = load_workbook(io.BytesIO(contenido)).active
        self.assertAlmostEqual(hoja.cell(row=4, column=11).value, 9600.0)   # 240 × 40 g


class PesoFiltradoTests(BaseVentas):
    def test_filtro_por_familia_y_busqueda(self):
        self.subir()
        datos = servicios.peso_vendido(date(2026, 1, 1), {"familia": "PASTAS DEMO"})
        self.assertEqual(datos["total"]["kg"], Decimal("25.000"))
        datos = servicios.peso_vendido(date(2026, 1, 1), {"q": "galleta"})
        self.assertEqual(datos["total"]["kg"], Decimal("14.400"))
        self.assertEqual(datos["pendientes"], [])

    def test_pantalla_filtrada_avisa(self):
        self.subir()
        self.client.force_login(self.admin)
        r = self.client.get(reverse("ventas:peso") + "?mes=2026-01&familia=PASTAS+DEMO")
        self.assertContains(r, "Totales filtrados")
        self.assertNotContains(r, "900103")
