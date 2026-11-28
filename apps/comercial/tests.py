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
        self.assertContains(r, "Debajo del precio de referencia")
        producto = Producto.objects.get(codigo="900103")
        r = self.client.get(reverse("comercial:verificacion") + f"?mes=2026-8&producto={producto.pk}")
        self.assertContains(r, "precio por vendedor")
        r = self.client.get(reverse("comercial:verificacion") + "?mes=2026-8&exportar=1")
        self.assertIn("spreadsheetml", r["Content-Type"])

    def test_consulta_puede_ver_precios(self):
        consulta = Usuario.objects.create_user("lectura", password="Clave.Segura.2026", rol=Rol.CONSULTA)
        self.client.force_login(consulta)
        self.assertEqual(self.client.get(reverse("comercial:precios")).status_code, 200)


# --- Entrega 6: bonificaciones -------------------------------------------------

from apps.cargas.lectores.malla import codigos  # noqa: E402
from apps.cargas.pruebas_util import (fila_mov, html_bonificaciones, html_movimientos,  # noqa: E402
                                     movimientos_basicos)

from . import bonificaciones as bon  # noqa: E402
from .models import Mecanica  # noqa: E402

ENCABEZADO_MALLA = [None, "Número Mecánica ", "Estado", "Tipo", "Canal(es) Objetivo", "Ciudad", "División", "Categoría",
                    "código", "Por la compra de: (hasta 14 códigos)", "Cantidad", "UMD", "Código2", "En Bonificación:",
                    "Cantidad2", "Unidad", "Inicio", "Fin", "Monto por compra"]


def fila_malla(dts, compra, cantidad, umd, regalo, cantidad2, unidad="UN", ciudad="LIMA/PROVINCIA",
               inicio=date(2026, 11, 1), fin=date(2026, 11, 30)):
    return [None, dts, "VIGENTE", "SELL OUT", "DISTRIBUIDORAS", ciudad, "CONFITES", "CARAMELOS", compra,
            "PRODUCTOS DEMO", cantidad, umd, regalo, "REGALO DEMO", cantidad2, unidad, inicio, fin, 10.5]


FILAS_MALLA = [
    fila_malla("DTS09999", 900001, 10, "UN", 900004, 2),
    fila_malla("DTS00002", "900002/ 900003", 1, "CAJ", 900004, 1),
    fila_malla("DTS00003", 900001, 1, "UN", 900004, 1, ciudad="PROVINCIA"),
]


def libro_malla(filas=None):
    wb = Workbook()
    wb.active.append(ENCABEZADO_MALLA)
    for f in (FILAS_MALLA if filas is None else filas):
        wb.active.append(f)
    salida = io.BytesIO()
    wb.save(salida)
    return salida.getvalue()


def informe(unidades_regalo):
    fila = ["DISTRIBUIDORA DEMO", "004 - ALMACEN BONIFICACION", "70001", "VENDEDOR DEMO", "1001", "CLIENTE DEMO",
            "2026-11-05", "B103-9", "1510", "DTS09999", "900004", "GOMAS EJEMPLO 12X90GR", "Bonificación", "0",
            str(unidades_regalo), "0", "0", "0"]
    return html_bonificaciones([fila], desde="2026-11-01", hasta="2026-11-30")


class MallaTests(BasePrecios):
    def test_codigos_separados_por_barra(self):
        self.assertEqual(codigos("801783/801785/ 801962"), ["801783", "801785", "801962"])
        self.assertEqual(codigos(801149), ["801149"])

    def test_lee_la_malla_por_nombre_de_columna(self):
        carga = self.subir(libro_malla(), nombre="MALLA NOVIEMBRE.xlsx")
        self.assertEqual(carga.tipo, "malla")
        self.assertEqual((carga.periodo_desde, carga.periodo_hasta), (date(2026, 11, 1), date(2026, 11, 30)))
        self.assertEqual(Mecanica.objects.count(), 3)
        m = Mecanica.objects.get(codigo="DTS00002")
        self.assertEqual(m.codigos_compra, ["900002", "900003"])
        self.assertEqual((m.cantidad, m.unidad, m.cantidad_regalo, m.unidad_regalo), (1, "CAJ", 1, "UN"))
        self.assertFalse(Mecanica.objects.get(codigo="DTS00003").aplica_a_lima)
        self.assertTrue(any("no son para Lima" in a for a in carga.avisos))

    def test_columnas_en_otro_orden(self):
        # Octubre trae columnas de más y empieza una columna antes: se lee igual.
        filas = [f[1:] + ["x"] for f in FILAS_MALLA]
        wb = Workbook()
        wb.active.append(ENCABEZADO_MALLA[1:] + ["Monto de bonificación"])
        for f in filas:
            wb.active.append(f)
        salida = io.BytesIO()
        wb.save(salida)
        self.subir(salida.getvalue(), nombre="MALLA OCTUBRE.xlsx")
        self.assertEqual(Mecanica.objects.count(), 3)

    def test_volver_a_subir_reemplaza_la_mecanica(self):
        primera = self.subir(libro_malla(), nombre="MALLA.xlsx")
        self.subir(libro_malla([fila_malla("DTS09999", 900001, 5, "UN", 900004, 1)]), nombre="MALLA CORREGIDA.xlsx")
        vigentes = Mecanica.objects.vigentes()
        self.assertEqual(vigentes.count(), 3)
        self.assertEqual(vigentes.get(codigo="DTS09999").cantidad, 5)
        primera.refresh_from_db()
        self.assertEqual(primera.estado, EstadoCarga.VIGENTE)   # sus otras 2 mecánicas siguen

    def test_fila_sin_codigos_se_rechaza(self):
        carga = self.subir(libro_malla(FILAS_MALLA + [fila_malla("DTS00009", None, 1, "UN", 900004, 1)]),
                           nombre="MALLA.xlsx")
        self.assertEqual(carga.filas_rechazadas, 1)


class CruceBonificacionesTests(BasePrecios):
    def setUp(self):
        super().setUp()
        stock = cargas.crear_borrador(archivo(libro_stock(), "CONSOLIDADO 16-11-2026.xlsx"), self.admin)
        cargas.confirmar(stock.pk, self.admin, date(2026, 11, 16))
        # Ventas de 900001: 35 − 2 devueltas = 33. De la bodega 004 salen 5 gomas.
        filas = movimientos_basicos()[:-1]
        filas.append(fila_mov("900004", "B103-9", "2026-11-05", salidas="5", saldo="25", bodega="004",
                              nombre="GOMAS EJEMPLO 12X90GR"))
        self.subir(html_movimientos(filas), nombre="MOVIMIENTOS.xls")
        self.subir(libro_malla(), nombre="MALLA NOVIEMBRE.xlsx")
        self.periodo = (date(2026, 11, 1), date(2026, 11, 30))

    def test_regalo_dentro_de_lo_posible(self):
        self.subir(informe(6), nombre="informe bonificaciones.xls")
        filas = {f["m"].codigo: f for f in bon.cruce_mecanicas(*self.periodo)["filas"]}
        f = filas["DTS09999"]
        self.assertEqual(f["vendido"], Decimal("33"))
        self.assertEqual(f["maximo"], Decimal("6"))           # 33 / 10 = 3 promociones × 2
        self.assertEqual(f["entregado"], Decimal("6"))
        self.assertEqual(f["estado"], bon.Estado.OK)
        self.assertEqual(filas["DTS00002"]["estado"], bon.Estado.SIN_VENTAS)
        self.assertFalse(filas["DTS00003"]["aplica"])

    def test_se_regalo_de_mas(self):
        self.subir(informe(7), nombre="informe bonificaciones.xls")
        datos = bon.cruce_mecanicas(*self.periodo)
        self.assertEqual(datos["filas"][0]["m"].codigo, "DTS09999")      # las alertas primero
        self.assertEqual(datos["filas"][0]["estado"], bon.Estado.DE_MAS)
        self.assertEqual(datos["conteo"][bon.Estado.DE_MAS], 1)

    def test_sin_entregas(self):
        datos = bon.cruce_mecanicas(*self.periodo)
        estados = {f["m"].codigo: f["estado"] for f in datos["filas"]}
        self.assertEqual(estados["DTS09999"], bon.Estado.SIN_ENTREGAS)
        self.assertFalse(datos["hay_informe"])
        self.assertTrue(datos["cobertura_parcial"])          # los movimientos solo cubren del 3 al 5/11

    def test_caja_usa_el_factor_de_icon(self):
        filas = {f["m"].codigo: f for f in bon.cruce_mecanicas(*self.periodo)["filas"]}
        umbrales = {d["codigo"]: d["umbral"] for d in filas["DTS00002"]["detalle"]}
        self.assertEqual(umbrales["900002"], 96)             # 1 CAJ = 96 unidades según el stock

    def test_bodega_004_contra_informe(self):
        self.subir(informe(7), nombre="informe bonificaciones.xls")
        datos = bon.cruce_bodega(*self.periodo)
        fila = next(f for f in datos["filas"] if f["producto"].codigo == "900004")
        self.assertEqual((fila["salido"], fila["entregado"], fila["diferencia"]), (5, 7, -2))
        self.assertTrue(datos["hay_movimientos_004"])

    def test_pantallas(self):
        self.subir(informe(7), nombre="informe bonificaciones.xls")
        self.client.force_login(self.admin)
        r = self.client.get(reverse("comercial:bonificaciones") + "?desde=2026-11-01&hasta=2026-11-30")
        self.assertContains(r, "Se regaló más de lo posible")
        self.assertContains(r, "GOMAS EJEMPLO")
        r = self.client.get(reverse("comercial:bonificaciones"))      # periodo sugerido: noviembre
        self.assertContains(r, "DTS09999")
        for exportar in ("mecanicas", "bodega"):
            r = self.client.get(reverse("comercial:bonificaciones") + f"?desde=2026-11-01&hasta=2026-11-30&exportar={exportar}")
            self.assertIn("spreadsheetml", r["Content-Type"])
        r = self.client.get(reverse("comercial:malla") + "?q=900003")
        self.assertContains(r, "DTS00002")
        self.assertNotContains(r, "DTS09999")


class ReferenciaConfigurableTests(BasePrecios):
    """Mientras la empresa no confirme la regla, la referencia y la tolerancia se eligen en Configuración."""

    def test_precio_dim_mas_margen(self):
        filas = [["DEMO", "PE3", "x", 900103, "BOLSA SURTIDA SIN PESO", "UN", 5.00, 7.08, 0.2]]
        self.subir(libro_precios(filas))
        self.subir_ventas()
        Configuracion.objects.filter(pk=1).update(precio_referencia="dim", margen_sobre_dim_pct=Decimal("18"),
                                                  tolerancia_precio_pct=Decimal("1"))
        datos = servicios.verificar_ventas(date(2026, 8, 1))
        fila = next(f for f in datos["filas"] if f["producto"].codigo == "900103")
        self.assertEqual(fila["referencia"], Decimal("5.9000"))          # 5.00 × 1.18
        self.assertEqual(fila["estado"], servicios.Estado.OK)            # vendido a 5.90
        self.assertIn("DIM + 18", datos["referencia_nombre"])
