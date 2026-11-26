from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.auditoria.models import Accion, RegistroAuditoria
from apps.catalogo.models import Producto
from apps.core.texto import a_decimal, factor_desde_nombre, peso_desde_nombre
from apps.cuentas.models import Rol, Usuario
from apps.inventario.models import StockFila

from . import servicios
from .models import Carga, EstadoCarga, SinonimoColumna
from .periodo import fecha_desde_nombre
from .pruebas_util import ENCABEZADO_STOCK, FILAS_STOCK, archivo, html_stock, libro_stock


class TextoTests(TestCase):
    def test_numeros_como_los_trae_icon(self):
        self.assertEqual(a_decimal("11,786.00"), Decimal("11786.00"))
        self.assertEqual(a_decimal("1,250"), Decimal("1250"))
        self.assertEqual(a_decimal("2,5"), Decimal("2.5"))
        self.assertEqual(a_decimal(3528), Decimal(3528))
        self.assertIsNone(a_decimal(""))
        with self.assertRaises(ValueError):
            a_decimal("abc")

    def test_peso_y_factor_desde_el_nombre(self):
        self.assertEqual(peso_desde_nombre("AMBRUJOS CARAMELOS VAMPIROS 25 X 252 GR"), Decimal("0.2520"))
        self.assertEqual(peso_desde_nombre("MARCO POLO SPAGHETTI 12X1 KG"), Decimal("1.0000"))
        self.assertEqual(peso_desde_nombre("PASTA ENSALADA TORNILLO 20X250 GR."), Decimal("0.2500"))
        self.assertIsNone(peso_desde_nombre("TODINNO BOLSA SURTIDA"))
        self.assertEqual(factor_desde_nombre("AMBRUJOS CARAMELOS VAMPIROS 25 X 252 GR"), 25)
        self.assertEqual(factor_desde_nombre("GOMAS AMBROSITO ACIDO 16X12X25 GR"), 192)
        self.assertEqual(factor_desde_nombre("QUINUA AVENA 3 OSITOS 6 X 900 GR."), 6)

    def test_fecha_desde_el_nombre(self):
        self.assertEqual(fecha_desde_nombre("CONSOLIDADO 16-11-2026.xlsx"), date(2026, 11, 16))
        self.assertEqual(fecha_desde_nombre("stock_2026-11-16.xls"), date(2026, 11, 16))
        self.assertIsNone(fecha_desde_nombre("stock.xlsx"))


class BaseCarga(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("rodrigo", password="Clave.Segura.2026", rol=Rol.ADMINISTRADOR)

    def subir(self, contenido=None, nombre="CONSOLIDADO 16-11-2026.xlsx", fecha=date(2026, 11, 16)):
        carga = servicios.crear_borrador(archivo(contenido or libro_stock(), nombre), self.admin)
        carga, _ = servicios.confirmar(carga.pk, self.admin, fecha)
        return carga


class LectorStockTests(BaseCarga):
    def test_carga_stock_crea_productos_con_costo_factor_y_peso(self):
        carga = self.subir()
        self.assertEqual(carga.estado, EstadoCarga.VIGENTE)
        self.assertEqual(carga.filas_nuevas, 5)
        self.assertEqual(carga.productos_nuevos, 4)
        self.assertEqual(carga.filas_rechazadas, 0)
        self.assertEqual(carga.periodo_desde, date(2026, 11, 16))
        p = Producto.objects.get(codigo="900001")
        self.assertEqual(p.factor_caja, 25)            # (278 - 3) / 11
        self.assertFalse(p.factor_revisar)
        self.assertEqual(p.peso_unitario_kg, Decimal("0.2520"))  # 70056 g / 278 un
        self.assertEqual(p.grupo_icon.nombre, "DULCERA")
        self.assertEqual(p.desglose(278), (11, 3))
        principal = StockFila.objects.get(producto=p, bodega__codigo="01")
        self.assertEqual(principal.unidades, Decimal("278"))
        self.assertEqual(principal.valor, Decimal("1214.86"))
        self.assertEqual(principal.peso_kg, Decimal("70.056"))   # «Kg» viene en gramos
        # Sin cajas en el stock: el factor sale del nombre y queda por revisar
        fideo = Producto.objects.get(codigo="900003")
        self.assertEqual(fideo.factor_caja, 12)
        self.assertTrue(fideo.factor_revisar)
        self.assertIsNone(fideo.desglose(1))
        self.assertTrue(RegistroAuditoria.objects.filter(accion=Accion.CARGA).exists())

    def test_rechaza_bodega_desconocida_y_fila_repetida(self):
        filas = FILAS_STOCK + [
            [900009, "OTRO PRODUCTO 6X1KG", None, "99", "BODEGA X", "5.00", 0, "5.00", "1.00", 5000, None],
            FILAS_STOCK[0],
            ["ABC", "CODIGO MALO", None, "01", "BODEGA PRINCIPAL", "1.00", 0, "1.00", "1.00", 10, None],
        ]
        carga = self.subir(libro_stock(filas))
        self.assertEqual(carga.filas_rechazadas, 3)
        motivos = " ".join(r["motivo"] for r in carga.vista_previa["rechazadas"])
        self.assertIn("no es una de las 3 bodegas", motivos)
        self.assertIn("Repetida", motivos)
        self.assertIn("solo dígitos", motivos)

    def test_lee_html_con_extension_xls(self):
        carga = self.subir(html_stock(), nombre="CONSOLIDADO 16-11-2026.xls")
        self.assertEqual(carga.filas_nuevas, 5)

    def test_mismo_archivo_con_otro_nombre_se_rechaza(self):
        self.subir()
        with self.assertRaisesMessage(servicios.ErrorCarga, "ya se subió"):
            servicios.crear_borrador(archivo(libro_stock(), "otro nombre 16-11-2026.xlsx"), self.admin)

    def test_doble_confirmacion_no_crea_dos_cargas(self):
        carga = servicios.crear_borrador(archivo(libro_stock()), self.admin)
        servicios.confirmar(carga.pk, self.admin, date(2026, 11, 16))
        _, creada = servicios.confirmar(carga.pk, self.admin, date(2026, 11, 16))
        self.assertFalse(creada)
        self.assertEqual(StockFila.objects.count(), 5)

    def test_misma_fecha_reemplaza_y_anular_vuelve_a_lo_anterior(self):
        primera = self.subir()
        filas = [list(f) for f in FILAS_STOCK]
        filas[0][5] = "300.00"
        filas[0][6] = 12
        filas[0][7] = "0.00"
        segunda = self.subir(libro_stock(filas), nombre="CONSOLIDADO corregido 16-11-2026.xlsx")
        primera.refresh_from_db()
        self.assertEqual(primera.estado, EstadoCarga.REEMPLAZADA)
        self.assertEqual(segunda.filas_reemplazadas, 5)
        vigente = StockFila.objects.vigentes().get(producto__codigo="900001", bodega__codigo="01")
        self.assertEqual(vigente.unidades, Decimal("300"))
        servicios.anular(segunda.pk, self.admin, "Subí el archivo equivocado")
        primera.refresh_from_db()
        self.assertEqual(primera.estado, EstadoCarga.VIGENTE)
        vigente = StockFila.objects.vigentes().get(producto__codigo="900001", bodega__codigo="01")
        self.assertEqual(vigente.unidades, Decimal("278"))
        self.assertEqual(StockFila.objects.count(), 10)  # nada se borra
        self.assertTrue(RegistroAuditoria.objects.filter(accion=Accion.CARGA_ANULADA).exists())

    def test_sin_fecha_no_se_guarda_hasta_elegirla(self):
        carga = servicios.crear_borrador(archivo(libro_stock(), "consolidado.xlsx"), self.admin)
        analisis = servicios.analizar(carga)
        self.assertTrue(analisis.periodo_obligatorio)
        self.assertIsNone(analisis.periodo_desde)
        with self.assertRaises(servicios.ErrorCarga):
            servicios.confirmar(carga.pk, self.admin, None)
        self.client.force_login(self.admin)
        r = self.client.get(reverse("cargas:vista_previa", args=[carga.pk]))
        self.assertContains(r, "no trae la fecha")
        self.assertNotContains(r, "Confirmar y guardar")
        r = self.client.post(reverse("cargas:vista_previa", args=[carga.pk]), {"fecha": "2026-11-20"})
        carga.refresh_from_db()
        self.assertEqual(carga.estado, EstadoCarga.VIGENTE)
        self.assertEqual(carga.periodo_desde, date(2026, 11, 20))

    def test_columna_renombrada_se_rechaza_y_se_acepta_con_sinonimo(self):
        encabezado = list(ENCABEZADO_STOCK)
        encabezado[5] = "Unid. totales"
        contenido = libro_stock(encabezado=encabezado)
        with self.assertRaises(servicios.ErrorCarga) as ctx:
            servicios.crear_borrador(archivo(contenido), self.admin)
        error = ctx.exception
        self.assertEqual(error.columnas[0]["campo"], "unidades")
        self.assertIn("Unidades", error.columnas[0]["texto"])
        self.assertEqual(error.columnas[0]["parecida"], "Unid. totales")
        self.client.force_login(self.admin)
        self.client.post(reverse("cargas:diccionario"), {"tipo": "stock", "campo": "unidades", "nombre": "Unid. totales"})
        self.assertTrue(SinonimoColumna.objects.filter(nombre="Unid. totales").exists())
        carga = self.subir(contenido)
        self.assertEqual(carga.filas_nuevas, 5)

    def test_columnas_nuevas_se_cargan_con_aviso(self):
        encabezado = ENCABEZADO_STOCK + ["Columna Nueva"]
        filas = [f + ["x"] for f in FILAS_STOCK]
        carga = self.subir(libro_stock(filas, encabezado))
        self.assertTrue(any("Columna Nueva" in a for a in carga.avisos))

    def test_aviso_de_excel_cortado(self):
        filas_reales = len(FILAS_STOCK)
        carga = self.subir(libro_stock(extra_filas=1000 - filas_reales))
        self.assertEqual(carga.filas_leidas, 1000)
        self.assertTrue(any("exactamente 1,000 filas" in a for a in carga.avisos))

    def test_archivo_de_ventas_se_reconoce_pero_llega_en_entrega_4(self):
        from openpyxl import Workbook
        import io
        wb = Workbook()
        wb.active.append(["Vendedor", "Categoria", "Linea", "CODIGO", "Producto", "Ventas", "Presupuesto",
                          "Ejecución", "Sku", "Cantidad neta", "PESO"])
        wb.active.append(["1 - VENDEDOR", "016 - FAM", "1 - ALIMENTOS", 900001, "900001 - X", 10, 0, 0, 1, 8, None])
        b = io.BytesIO()
        wb.save(b)
        with self.assertRaisesMessage(servicios.ErrorCarga, "entrega 4"):
            servicios.crear_borrador(archivo(b.getvalue(), "01_ENERO.xlsx"), self.admin)

    def test_archivo_que_no_es_excel(self):
        with self.assertRaises(Exception):
            servicios.crear_borrador(archivo(b"hola, esto no es un excel", "x.xlsx"), self.admin)


class PantallasCargaTests(BaseCarga):
    def test_flujo_completo_por_pantalla(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("cargas:subir"), {"archivo": archivo(libro_stock())})
        carga = Carga.objects.get()
        self.assertRedirects(r, reverse("cargas:vista_previa", args=[carga.pk]))
        r = self.client.get(reverse("cargas:vista_previa", args=[carga.pk]))
        self.assertContains(r, "Confirmar y guardar 5 filas")
        r = self.client.post(reverse("cargas:vista_previa", args=[carga.pk]), {"fecha": "2026-11-16"})
        self.assertRedirects(r, reverse("cargas:detalle", args=[carga.pk]))
        r = self.client.get(reverse("cargas:historial"))
        self.assertContains(r, "Stock consolidado")
        r = self.client.get(reverse("cargas:descargar", args=[carga.pk]))
        self.assertEqual(r.status_code, 200)

    def test_permisos(self):
        consulta = Usuario.objects.create_user("c", password="Clave.Segura.2026", rol=Rol.CONSULTA)
        self.client.force_login(consulta)
        self.assertEqual(self.client.get(reverse("cargas:subir")).status_code, 403)
        ventas = Usuario.objects.create_user("ana", password="Clave.Segura.2026", rol=Rol.VENTAS)
        with self.assertRaisesMessage(servicios.ErrorCarga, "Tu rol no permite"):
            servicios.crear_borrador(archivo(libro_stock()), ventas)
        operaciones = Usuario.objects.create_user("g", password="Clave.Segura.2026", rol=Rol.OPERACIONES)
        carga = self.subir()
        self.client.force_login(operaciones)
        r = self.client.post(reverse("cargas:anular", args=[carga.pk]), {"motivo": "no debería poder"})
        self.assertEqual(r.status_code, 403)
        carga.refresh_from_db()
        self.assertEqual(carga.estado, EstadoCarga.VIGENTE)
