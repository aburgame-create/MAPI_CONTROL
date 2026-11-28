import os
import io
import tempfile
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.auditoria.models import Accion, RegistroAuditoria
from apps.cuentas.models import Rol, Usuario

from . import respaldos
from .models import Configuracion, HojaPrecios, RegistroRespaldo


class RespaldoTests(TestCase):
    """Los tests usan una base SQLite en memoria; para probar la copia real
    se respalda un archivo SQLite temporal."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.carpeta = Path(self.tmp.name) / "respaldos"
        config = Configuracion.actual()
        config.carpeta_respaldos = str(self.carpeta)
        config.save()
        # Base de datos falsa con la tabla de usuarios, para la prueba de restauración
        import sqlite3

        self.db = Path(self.tmp.name) / "mapi.sqlite3"
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE cuentas_usuario (id INTEGER PRIMARY KEY, username TEXT)")
        con.execute("INSERT INTO cuentas_usuario (username) VALUES ('rodrigo')")
        con.commit()
        con.close()
        self._original = respaldos.ruta_base_datos
        respaldos.ruta_base_datos = lambda: self.db

    def tearDown(self):
        respaldos.ruta_base_datos = self._original
        self.tmp.cleanup()

    def test_crea_copia_y_se_puede_restaurar(self):
        registro = respaldos.hacer_respaldo()
        self.assertTrue(registro.correcto, registro.mensaje)
        archivo = Path(registro.archivo)
        self.assertTrue(archivo.exists())
        ok, mensaje = respaldos.probar_restauracion(archivo)
        self.assertTrue(ok, mensaje)
        self.assertIn("1 usuario", mensaje)

    def test_conserva_solo_30_dias(self):
        self.carpeta.mkdir(parents=True)
        hoy = timezone.localdate()
        viejo = self.carpeta / f"mapi_{hoy - timedelta(days=31):%Y-%m-%d}_080000.sqlite3"
        reciente = self.carpeta / f"mapi_{hoy - timedelta(days=29):%Y-%m-%d}_080000.sqlite3"
        ajeno = self.carpeta / "otro_archivo.sqlite3"
        for a in (viejo, reciente, ajeno):
            a.write_text("x")
        registro = respaldos.hacer_respaldo()
        self.assertTrue(registro.correcto)
        self.assertFalse(viejo.exists())
        self.assertTrue(reciente.exists())
        self.assertTrue(ajeno.exists())  # nunca borra archivos que no son respaldos

    def test_fallo_queda_registrado_y_se_avisa(self):
        respaldos.ruta_base_datos = lambda: Path(self.tmp.name) / "no_existe" / "x.sqlite3"
        registro = respaldos.hacer_respaldo()
        self.assertFalse(registro.correcto)
        estado = respaldos.estado_respaldo()
        self.assertEqual(estado["nivel"], "rojo")
        self.assertIsNotNone(estado["fallo"])

    def test_estado_verde_con_respaldo_de_hoy(self):
        respaldos.hacer_respaldo()
        self.assertEqual(respaldos.estado_respaldo()["nivel"], "verde")
        self.assertTrue(respaldos.respaldo_de_hoy_hecho())

    def test_copia_danada_no_pasa_la_prueba(self):
        self.carpeta.mkdir(parents=True)
        malo = self.carpeta / "mapi_2026-01-01_000000.sqlite3"
        malo.write_bytes(b"esto no es una base de datos")
        ok, _ = respaldos.probar_restauracion(malo)
        self.assertFalse(ok)

    def test_inicio_muestra_estado_del_respaldo(self):
        usuario = Usuario.objects.create_user("ana", password="Clave.Segura.2026", rol=Rol.VENTAS)
        self.client.force_login(usuario)
        r = self.client.get(reverse("core:inicio"))
        self.assertContains(r, "Todavía no hay ningún respaldo correcto")
        respaldos.hacer_respaldo()
        r = self.client.get(reverse("core:inicio"))
        self.assertContains(r, "Respaldo al día")

    def test_boton_respaldar_ahora(self):
        admin = Usuario.objects.create_user("rodrigo", password="Clave.Segura.2026", rol=Rol.ADMINISTRADOR)
        self.client.force_login(admin)
        r = self.client.post(reverse("core:respaldar_ahora"))
        self.assertRedirects(r, reverse("core:respaldos"))
        self.assertTrue(RegistroRespaldo.objects.filter(correcto=True, manual=True).exists())
        reg = RegistroRespaldo.objects.get()
        r = self.client.post(reverse("core:probar_respaldo", args=[reg.pk]))
        reg.refresh_from_db()
        self.assertTrue(reg.restauracion_probada)


class ConfiguracionTests(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("rodrigo", password="Clave.Segura.2026", rol=Rol.ADMINISTRADOR)
        self.client.force_login(self.admin)

    def datos(self, **cambios):
        config = Configuracion.actual()
        datos = {
            "cfg-tolerancia_precio_pct": str(config.tolerancia_precio_pct),
            "cfg-igv_pct": str(config.igv_pct),
            "cfg-precio_referencia": config.precio_referencia,
            "cfg-margen_sobre_dim_pct": str(config.margen_sobre_dim_pct),
            "cfg-unidad_peso_excel": config.unidad_peso_excel,
            "cfg-dias_sin_movimiento": config.dias_sin_movimiento,
            "cfg-dias_pocos_inventario": config.dias_pocos_inventario,
            "cfg-dias_sugerir_inactivo": config.dias_sugerir_inactivo,
            "cfg-carpeta_respaldos": "",
            "cfg-dias_conservar_respaldos": config.dias_conservar_respaldos,
        }
        hojas = list(HojaPrecios.objects.all())
        datos.update({"hojas-TOTAL_FORMS": len(hojas) + 1, "hojas-INITIAL_FORMS": len(hojas),
                      "hojas-MIN_NUM_FORMS": 0, "hojas-MAX_NUM_FORMS": 1000})
        for i, h in enumerate(hojas):
            datos[f"hojas-{i}-id"] = h.pk
            datos[f"hojas-{i}-nombre"] = h.nombre
            if h.incluye_igv:
                datos[f"hojas-{i}-incluye_igv"] = "on"
            if h.usar:
                datos[f"hojas-{i}-usar"] = "on"
        datos.update(cambios)
        return datos

    def test_valores_iniciales(self):
        config = Configuracion.actual()
        self.assertEqual(config.igv_pct, Decimal("18.00"))
        self.assertEqual(config.dias_sin_movimiento, 60)
        self.assertEqual(config.dias_pocos_inventario, 7)
        dim = HojaPrecios.objects.get(nombre="DIM LIMA")
        self.assertTrue(dim.incluye_igv and dim.usar)

    def test_cambiar_tolerancia_queda_en_auditoria(self):
        r = self.client.post(reverse("core:configuracion"), self.datos(**{"cfg-tolerancia_precio_pct": "3.50"}))
        self.assertRedirects(r, reverse("core:configuracion"))
        self.assertEqual(Configuracion.actual().tolerancia_precio_pct, Decimal("3.50"))
        reg = RegistroAuditoria.objects.get(accion=Accion.CONFIGURACION)
        self.assertEqual(reg.valor_anterior, {"tolerancia de precios (%)": "2.00"})
        self.assertEqual(reg.valor_nuevo, {"tolerancia de precios (%)": "3.50"})

    def test_cambiar_igv_de_una_hoja(self):
        datos = self.datos()
        indice = [k for k, v in datos.items() if v == "DIM LIMA"][0].split("-")[1]
        del datos[f"hojas-{indice}-incluye_igv"]
        self.client.post(reverse("core:configuracion"), datos)
        self.assertFalse(HojaPrecios.objects.get(nombre="DIM LIMA").incluye_igv)
        reg = RegistroAuditoria.objects.get(accion=Accion.CONFIGURACION)
        self.assertIn("hojas de precios", reg.valor_nuevo)

    def test_valores_fuera_de_rango_rechazados(self):
        r = self.client.post(reverse("core:configuracion"), self.datos(**{"cfg-tolerancia_precio_pct": "abc",
                                                                          "cfg-dias_sin_movimiento": "-5"}))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Configuracion.actual().tolerancia_precio_pct, Decimal("2.00"))
        self.assertFalse(RegistroAuditoria.objects.filter(accion=Accion.CONFIGURACION).exists())

    def test_carpeta_de_respaldos_valida(self):
        with tempfile.TemporaryDirectory() as tmp:
            destino = os.path.join(tmp, "Respaldos Mapi")
            self.client.post(reverse("core:configuracion"), self.datos(**{"cfg-carpeta_respaldos": destino}))
            self.assertEqual(Configuracion.actual().ruta_respaldos(), Path(destino))


class ServidorOficinaTests(TestCase):
    """Entrega 8: lo necesario para correr con MAPI_DEBUG=0 en la PC de la oficina."""

    def test_archivos_estaticos_sin_modo_desarrollo(self):
        r = self.client.get("/static/css/mapi.css")
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/css", r["Content-Type"])

    def test_pagina_de_error_500(self):
        from django.template.loader import render_to_string

        html = render_to_string("500.html")
        self.assertIn("Algo salió mal", html)

    def test_comando_servir_existe(self):
        from django.core.management import get_commands

        self.assertIn("servir", get_commands())


class PruebaRestauracionTests(TestCase):
    """RNF-08: el inicio avisa cuando pasó un mes sin probar una restauración."""

    def test_sin_respaldos_no_pide_prueba(self):
        self.assertFalse(respaldos.estado_respaldo()["prueba_pendiente"])

    def test_pide_prueba_si_nunca_se_probo_o_hace_mas_de_30_dias(self):
        r = RegistroRespaldo.objects.create(correcto=True, archivo="x.sqlite3")
        self.assertTrue(respaldos.estado_respaldo()["prueba_pendiente"])
        r.restauracion_probada_el = timezone.now() - timedelta(days=31)
        r.save()
        self.assertTrue(respaldos.estado_respaldo()["prueba_pendiente"])
        r.restauracion_probada_el = timezone.now() - timedelta(days=3)
        r.save()
        estado = respaldos.estado_respaldo()
        self.assertFalse(estado["prueba_pendiente"])
        self.assertEqual(estado["ultima_prueba"], r)


class FiltrosProductoTests(TestCase):
    def setUp(self):
        from apps.catalogo.models import Producto

        self.p = Producto.objects.create(codigo="900101", nombre="GALLETA PRUEBA 12X6X40GR",
                                         division="ALIMENTOS", familia="GALLETAS DEMO")

    def test_coincide(self):
        from . import filtros

        self.assertTrue(filtros.coincide(self.p, {}))
        self.assertTrue(filtros.coincide(self.p, {"q": "galleta 40gr"}))
        self.assertTrue(filtros.coincide(self.p, {"q": "900101"}))
        self.assertFalse(filtros.coincide(self.p, {"q": "fideo"}))
        self.assertTrue(filtros.coincide(self.p, {"division": "ALIMENTOS", "familia": "GALLETAS DEMO"}))
        self.assertFalse(filtros.coincide(self.p, {"familia": "PASTAS DEMO"}))
        # Un código que no está en ICON solo pasa si no se filtra por división, familia o marca
        self.assertTrue(filtros.coincide(None, {"q": "x"}))
        self.assertFalse(filtros.coincide(None, {"division": "ALIMENTOS"}))


class DatosDemoTests(TestCase):
    def test_llena_una_base_vacia_y_las_pantallas_abren(self):
        from django.core.management import call_command
        from django.core.management.base import CommandError

        call_command("datos_demo", stdout=io.StringIO())
        demo = Usuario.objects.get(username="demo")
        self.client.force_login(demo)
        for nombre in ("core:inicio", "tablero:indicadores", "cargas:historial", "inventario:kardex",
                       "inventario:resumen", "ventas:peso", "comercial:precios", "comercial:verificacion",
                       "comercial:bonificaciones", "comercial:malla", "catalogo:glosario", "auditoria:lista",
                       "core:respaldos", "core:configuracion", "cuentas:usuarios", "cargas:subir",
                       "cargas:diccionario", "productos:lista", "productos:marcas"):
            r = self.client.get(reverse(nombre))
            self.assertEqual(r.status_code, 200, nombre)
        with self.assertRaises(CommandError):        # no se mezcla con datos que ya existen
            call_command("datos_demo", stdout=io.StringIO())
