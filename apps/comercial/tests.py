"""Pruebas de la entrega 5: listas de precios, variación y verificación (datos inventados)."""

import io
from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook

from apps.cargas import servicios as cargas
from apps.cargas.lectores.precios import multiplos, unidades_por_presentacion
from apps.cargas.lectura import ErrorLectura
from apps.cargas.models import EstadoCarga
from apps.cargas.pruebas_util import archivo, libro_stock
from apps.catalogo.models import Producto
from apps.core.models import Configuracion, HojaPrecios
from apps.cuentas.models import Rol, Usuario
from apps.ventas.tests import libro_ventas

from . import servicios
from .models import OrigenUnidades, PrecioLista

# Igual que Molitalia: encabezado en 4 filas, columnas sin nombre, separadores de
# categoría, códigos con espacios y una nota final. Productos y precios inventados.
FILAS_DIM = [
    ["CATEGORIA GALLETAS"],
    ["DEMO", "PE00001", "Galleta demo", "900101 ", "GALLETA PRUEBA 12X6X40GR", "DP", 2.88, 3.60, 0.2],
    ["DEMO", "PE00002", "Pasta demo", 900102, "FIDEO ENSAYO 20X250 GR.", "CAJ", 30.00, 36.00, 0.2],
    ["CATEGORIA DULCES"],
    ["DEMO", "PE00003", "Dulces demo", 900103, "BOLSA SURTIDA SIN PESO", "UN", 5.90, 7.08, 0.2],
    ["DEMO", "PE00004", "Dulces demo", 900150, "CARAMELO NUEVO 18X100X4GR", "DP", 4.00, 4.80, 0.2],
]


def libro_precios(filas=None, fecha="01.08.2026", hojas=("Lista todo canal", "DIM LIMA")):
    wb = Workbook()
    wb.remove(wb.active)
    for nombre in hojas:
        ws = wb.create_sheet(nombre)
        ws.append(["LISTA PRECIOS", None, None, None, None, None, "CREDITO"])
        ws.append(["05.09.2016", None, None, None, None, "GRUPOS DE PRECIO "])
        ws.append([fecha, None, None, None, None, "UNO", "DIST DIM (DDML)", "Precio Sugerido "])
        ws.append([None, "Gr de art", None, "material ", "descripcion ", "uni vta", "cred2", "cred2", "%"])
        for f in (FILAS_DIM if filas is None else filas):
            fila = list(f)
            if nombre != "DIM LIMA" and len(fila) > 6 and fila[6]:
                fila[6] = fila[6] * 2  # otra hoja, otro precio: no debe leerse
            ws.append(fila)
        ws.append(["*Precios Inc IGV"])
    salida = io.BytesIO()
    wb.save(salida)
    return salida.getvalue()


class BasePrecios(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("rodrigo", password="Clave.Segura.2026", rol=Rol.ADMINISTRADOR)

    def subir(self, contenido=None, nombre="CONFITES AGOSTO.xlsx", fecha=None):
        carga = cargas.crear_borrador(archivo(contenido or libro_precios(), nombre), self.admin)
        carga, _ = cargas.confirmar(carga.pk, self.admin, fecha or cargas.analizar(carga).periodo_desde)
        return carga

    def subir_ventas(self):
        carga = cargas.crear_borrador(archivo(libro_ventas(), "08_AGOSTO.xlsx"), self.admin)
        cargas.confirmar(carga.pk, self.admin, date(2026, 8, 1))


class UnidadesTests(TestCase):
    def test_multiplos(self):
        self.assertEqual(multiplos("GALLETA 16X6X32GR"), [16, 6])
        self.assertEqual(multiplos("LATA 12 X 182 GR."), [12])
        self.assertEqual(multiplos("REFRESCO 6X24X22.5"), [6, 24])
        self.assertEqual(multiplos("ALIMENTO PERRO 15KG"), [])

    def test_unidades_por_presentacion(self):
        self.assertEqual(unidades_por_presentacion("UN", "X 12X90GR"), (1, OrigenUnidades.UNIDAD))
        self.assertEqual(unidades_por_presentacion("DP", "GALLETA 16X6X32GR"), (6, OrigenUnidades.NOMBRE))
        self.assertEqual(unidades_por_presentacion("DP", "LATA 12 X 182 GR"), (1, OrigenUnidades.NOMBRE))
        self.assertEqual(unidades_por_presentacion("CAJ", "ATUN 48X140 GR"), (48, OrigenUnidades.NOMBRE))
        self.assertEqual(unidades_por_presentacion("BOL", "AVENA 12X270 GR"), (12, OrigenUnidades.NOMBRE))
        self.assertEqual(unidades_por_presentacion("BOL", "ALIMENTO PERRO 15KG"), (1, OrigenUnidades.UNIDAD))
        self.assertEqual(unidades_por_presentacion("CAJ", "SIN NUMEROS")[1], OrigenUnidades.REVISAR)
        # Si ICON cuenta la bolsa de 100 caramelos como 1 unidad (caja de 18), el display trae 1.
        producto = Producto(codigo="1", nombre="CARAMELO 18X100X4GR", factor_caja=18, factor_revisar=False)
        self.assertEqual(unidades_por_presentacion("DP", producto.nombre, producto), (1, OrigenUnidades.FACTOR))


class LectorPreciosTests(BasePrecios):
    def test_lee_la_hoja_dim_lima(self):
        carga = self.subir()
        self.assertEqual(carga.tipo, "precios")
        self.assertEqual(carga.estado, EstadoCarga.VIGENTE)
        self.assertEqual(carga.periodo_desde, date(2026, 8, 1))     # la fecha más reciente del encabezado
        self.assertEqual(carga.filas_rechazadas, 0)
        self.assertEqual(PrecioLista.objects.count(), 4)
        galleta = PrecioLista.objects.get(codigo="900101")             # el código venía con espacio
        self.assertEqual(galleta.precio, Decimal("2.8800"))            # de DIM LIMA, no de la otra hoja
        self.assertEqual(galleta.precio_sugerido, Decimal("3.6000"))
        self.assertEqual(galleta.categoria, "GALLETAS")
        self.assertEqual(galleta.hoja, "DIM LIMA")
        self.assertTrue(galleta.incluye_igv)
        self.assertEqual(galleta.unidades_presentacion, 6)
        self.assertEqual(galleta.unitario(18), Decimal("0.4800"))
        self.assertEqual(galleta.unitario(18, con_igv=False), Decimal("0.4068"))
        # Los precios no crean productos (RF-11)
        self.assertFalse(Producto.objects.filter(codigo="900150").exists())

    def test_usa_el_factor_de_icon_si_el_producto_existe(self):
        stock = cargas.crear_borrador(archivo(libro_stock(), "CONSOLIDADO 16-11-2026.xlsx"), self.admin)
        cargas.confirmar(stock.pk, self.admin, date(2026, 11, 16))
        filas = [["DEMO", "PE1", "x", 900002, "GALLETA ENSAYO FRESA 16X6X32GR", "CAJ", 120.0, 150.0, 0.2]]
        self.subir(libro_precios(filas))
        p = PrecioLista.objects.get(codigo="900002")
        self.assertEqual((p.unidades_presentacion, p.unidades_origen), (96, OrigenUnidades.FACTOR))

    def test_sin_la_hoja_que_aplica_se_rechaza(self):
        with self.assertRaisesMessage(ErrorLectura, "no tiene la hoja «DIM LIMA»"):
            cargas.crear_borrador(archivo(libro_precios(hojas=("Todo Canal", "Foodserv")), "MASCOTAS.xlsx"),
                                  self.admin)

    def test_hoja_sin_igv_segun_configuracion(self):
        HojaPrecios.objects.filter(nombre="DIM LIMA").update(incluye_igv=False)
        carga = self.subir()
        self.assertTrue(any("Inc IGV" in a for a in carga.avisos))
        galleta = PrecioLista.objects.get(codigo="900101")
        self.assertFalse(galleta.incluye_igv)
        self.assertEqual(galleta.unitario(18), Decimal("0.5664"))      # 0.48 × 1.18

    def test_precio_vacio_se_rechaza(self):
        filas = FILAS_DIM + [["DEMO", "PE9", "x", 900199, "SIN PRECIO 10X1KG", "CAJ", None, None, None]]
        carga = self.subir(libro_precios(filas))
        self.assertEqual(carga.filas_rechazadas, 1)

    def test_misma_vigencia_reemplaza_solo_esos_productos(self):
        primera = self.subir()
        filas = [["DEMO", "PE00001", "x", 900101, "GALLETA PRUEBA 12X6X40GR", "DP", 3.00, 3.75, 0.2]]
        segunda = self.subir(libro_precios(filas), nombre="CORRECCION.xlsx")
        primera.refresh_from_db()
        self.assertEqual(primera.estado, EstadoCarga.VIGENTE)          # los otros 3 siguen
        al = servicios.precios_al(date(2026, 8, 31))
        self.assertEqual(len(al), 4)
        self.assertEqual(al["900101"].precio, Decimal("3.0000"))
        cargas.anular(segunda.pk, self.admin, "Era una prueba")
        self.assertEqual(servicios.precios_al(date(2026, 8, 31))["900101"].precio, Decimal("2.8800"))


class VariacionTests(BasePrecios):
    def test_variacion_frente_a_la_lista_anterior(self):
        self.subir(libro_precios(fecha="01.07.2026"), nombre="JULIO.xlsx")
        filas = [list(f) for f in FILAS_DIM]
        filas[1][6] = 3.168        # galleta sube 10%
        filas[2][6] = 27.00        # fideo baja 10%
        self.subir(libro_precios(filas, fecha="01.08.2026"), nombre="AGOSTO.xlsx")
        self.assertEqual(servicios.vigencias(), [date(2026, 8, 1), date(2026, 7, 1)])
        filas = {f["p"].codigo: f for f in servicios.lista(date(2026, 8, 1))}
        self.assertEqual(filas["900101"]["variacion_pct"], Decimal("10.00"))
        self.assertEqual(filas["900102"]["variacion_pct"], Decimal("-10.00"))
        self.assertEqual(filas["900103"]["variacion"], Decimal("0"))
        resumen = servicios.resumen_variacion(date(2026, 8, 1))
        self.assertEqual((resumen["subieron"], resumen["bajaron"], resumen["iguales"]), (1, 1, 2))
        # La lista de julio sigue guardada (RF-23)
        self.assertEqual(servicios.lista(date(2026, 7, 15))[0]["p"].vigencia, date(2026, 7, 1))


class VerificacionTests(BasePrecios):
    def test_precio_vendido_contra_lista(self):
        self.subir()
        self.subir_ventas()
        Configuracion.objects.filter(pk=1).update(tolerancia_precio_pct=Decimal("2"))
        datos = servicios.verificar_ventas(date(2026, 8, 1))
        filas = {f["producto"].codigo: f for f in datos["filas"]}
        # Galleta: 1,800.50 / 360 un = 5.0014 sin IGV → 5.9016 con IGV; sugerido 3.60/6 = 0.60: muy por encima
        self.assertEqual(filas["900101"]["estado"], servicios.Estado.ALTO)
        # Fideo: 300 / 100 = 3.00 → 3.54 con IGV; sugerido 36/20 = 1.80
        self.assertEqual(filas["900102"]["sugerido"], Decimal("1.8000"))
        # Bolsa: 50 / 10 = 5.00 → 5.90 con IGV; DIM 5.90 y sugerido 7.08 → debajo del sugerido
        self.assertEqual(filas["900103"]["vendido"], Decimal("5.9000"))
        self.assertEqual(filas["900103"]["estado"], servicios.Estado.BAJO)
        self.assertEqual(filas["900103"]["vendedores_bajo"], 1)

    def test_debajo_del_precio_dim_y_sin_precio(self):
        filas = [["DEMO", "PE3", "x", 900103, "BOLSA SURTIDA SIN PESO", "UN", 7.00, 8.00, 0.2]]
        self.subir(libro_precios(filas))
        self.subir_ventas()
        datos = servicios.verificar_ventas(date(2026, 8, 1))
        estados = {f["producto"].codigo: f["estado"] for f in datos["filas"]}
        self.assertEqual(estados["900103"], servicios.Estado.BAJO_COSTO)   # 5.90 < 7.00
        self.assertEqual(estados["900101"], servicios.Estado.SIN_PRECIO)
        self.assertEqual(datos["filas"][0]["estado"], servicios.Estado.BAJO_COSTO)  # lo más grave primero

    def test_dentro_de_la_tolerancia(self):
        filas = [["DEMO", "PE3", "x", 900103, "BOLSA SURTIDA SIN PESO", "UN", 5.00, 5.95, 0.2]]
        self.subir(libro_precios(filas))
        self.subir_ventas()
        Configuracion.objects.filter(pk=1).update(tolerancia_precio_pct=Decimal("1"))
        fila = next(f for f in servicios.verificar_ventas(date(2026, 8, 1))["filas"] if f["producto"].codigo == "900103")
        self.assertEqual(fila["estado"], servicios.Estado.OK)               # 5.90 vs 5.95: −0.84%


class PantallasTests(BasePrecios):
    def setUp(self):
        super().setUp()
        self.subir()
        self.subir_ventas()
        self.client.force_login(self.admin)

    def test_pantalla_precios_y_exportar(self):
        r = self.client.get(reverse("comercial:precios"))
        self.assertContains(r, "GALLETA PRUEBA")
        self.assertContains(r, "no está en ICON")
        r = self.client.get(reverse("comercial:precios") + "?q=fideo")
        self.assertNotContains(r, "GALLETA PRUEBA")
        r = self.client.get(reverse("comercial:precios") + "?vigencia=2026-08-01&exportar=1")
        self.assertIn("spreadsheetml", r["Content-Type"])

    def test_pantalla_verificacion(self):
        r = self.client.get(reverse("comercial:verificacion") + "?mes=2026-8&estado=")
        self.assertContains(r, "Debajo del precio sugerido")
        producto = Producto.objects.get(codigo="900103")
        r = self.client.get(reverse("comercial:verificacion") + f"?mes=2026-8&producto={producto.pk}")
        self.assertContains(r, "precio por vendedor")
        r = self.client.get(reverse("comercial:verificacion") + "?mes=2026-8&exportar=1")
        self.assertIn("spreadsheetml", r["Content-Type"])

    def test_consulta_puede_ver_precios(self):
        consulta = Usuario.objects.create_user("lectura", password="Clave.Segura.2026", rol=Rol.CONSULTA)
        self.client.force_login(consulta)
        self.assertEqual(self.client.get(reverse("comercial:precios")).status_code, 200)
