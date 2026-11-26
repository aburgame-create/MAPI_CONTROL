from django.template import Context, Template
from django.test import TestCase
from django.urls import reverse

from apps.auditoria.models import Accion, RegistroAuditoria
from apps.cuentas.models import Rol, Usuario

from .models import TerminoGlosario


class GlosarioTests(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("rodrigo", password="Clave.Segura.2026", rol=Rol.ADMINISTRADOR)

    def test_glosario_inicial_cargado(self):
        for abreviatura in ("CAJ", "UN", "PIC", "Factor", "IGV", "Kardex", "Días de inv."):
            self.assertTrue(TerminoGlosario.objects.filter(abreviatura=abreviatura).exists(), abreviatura)

    def test_admin_agrega_termino_y_queda_en_auditoria(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("catalogo:termino_nuevo"), {"abreviatura": "MER", "significado": "Merma"})
        self.assertRedirects(r, reverse("catalogo:glosario"))
        self.assertTrue(TerminoGlosario.objects.filter(abreviatura="MER").exists())
        self.assertTrue(RegistroAuditoria.objects.filter(accion=Accion.GLOSARIO).exists())

    def test_abreviatura_repetida_rechazada(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("catalogo:termino_nuevo"), {"abreviatura": "caj", "significado": "Otra"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "ya está en el glosario")

    def test_significado_con_simbolos_raros_rechazado(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("catalogo:termino_nuevo"), {"abreviatura": "XX", "significado": "<script>"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(TerminoGlosario.objects.filter(abreviatura="XX").exists())

    def test_etiqueta_abbr_muestra_significado(self):
        html = Template('{% abbr "CAJ" %} {% abbr "NOEXISTE" %}').render(Context())
        self.assertIn('<abbr title="Caja"', html)
        self.assertIn("NOEXISTE", html)

    def test_busqueda_sin_tildes(self):
        consulta = Usuario.objects.create_user("c", password="Clave.Segura.2026", rol=Rol.CONSULTA)
        self.client.force_login(consulta)
        r = self.client.get(reverse("catalogo:glosario"), {"q": "dias"})
        self.assertContains(r, "Días de inv.")
        self.assertNotContains(r, "<strong>CAJ</strong>")


import time  # noqa: E402
from datetime import date  # noqa: E402
from decimal import Decimal  # noqa: E402

from apps.cargas import servicios as cargas  # noqa: E402
from apps.cargas.pruebas_util import FILAS_STOCK, archivo, libro_stock  # noqa: E402

from .models import GrupoMarcaICON, Marca, OrigenDato, Producto  # noqa: E402


class ProductosTests(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("rodrigo", password="Clave.Segura.2026", rol=Rol.ADMINISTRADOR)
        self.cargar(libro_stock())
        self.client.force_login(self.admin)

    def cargar(self, contenido, nombre="CONSOLIDADO 16-11-2026.xlsx", fecha=date(2026, 11, 16)):
        c = cargas.crear_borrador(archivo(contenido, nombre), self.admin)
        return cargas.confirmar(c.pk, self.admin, fecha)[0]

    def test_busqueda_parcial_sin_mayusculas_ni_tildes(self):
        Producto.objects.filter(codigo="900002").update(nombre="GALLETA ENSAYO FRESA ÁCIDA")
        Producto.objects.get(codigo="900002").save()  # recalcula el texto de búsqueda
        r = self.client.get(reverse("productos:lista"), {"q": "acida"})
        self.assertContains(r, "900002")
        self.assertNotContains(r, "900001")
        r = self.client.get(reverse("productos:lista"), {"q": "9000"})
        self.assertContains(r, "900001")

    def test_lista_muestra_cajas_picos_y_total(self):
        r = self.client.get(reverse("productos:lista"))
        self.assertContains(r, "CARAMELOS PRUEBA")
        fila = r.context["filas"]
        caramelo = next(f for f in fila if f["p"].codigo == "900001")
        principal = caramelo["stock"][0]
        self.assertEqual((principal["cajas"], principal["picos"], principal["unidades"]), (11, 3, Decimal("278")))
        self.assertEqual(caramelo["total"], Decimal("292"))

    def test_exportar_productos(self):
        r = self.client.get(reverse("productos:lista"), {"exportar": "excel"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("spreadsheetml", r["Content-Type"])

    def test_editar_guarda_historial_y_la_carga_siguiente_no_lo_pisa(self):
        p = Producto.objects.get(codigo="900001")
        r = self.client.post(reverse("productos:detalle", args=[p.pk]), {
            "marca_nueva": "dulcera", "peso_unitario_kg": "0.250", "factor_caja": "24",
            "notas": "Revisado en almacén", "factor_revisar": ""})
        self.assertRedirects(r, reverse("productos:detalle", args=[p.pk]))
        p.refresh_from_db()
        self.assertEqual(p.marca.nombre, "DULCERA")
        self.assertEqual(p.peso_origen, OrigenDato.MANUAL)
        self.assertEqual(p.factor_caja, 24)
        reg = RegistroAuditoria.objects.get(accion=Accion.PRODUCTO)
        self.assertEqual(reg.valor_anterior["factor de empaque"], 25)
        self.assertEqual(reg.valor_nuevo["factor de empaque"], 24)
        # Una carga nueva de ICON no cambia lo escrito a mano
        self.cargar(libro_stock(FILAS_STOCK[:1]), nombre="CONSOLIDADO 17-11-2026.xlsx", fecha=date(2026, 11, 17))
        p.refresh_from_db()
        self.assertEqual(p.factor_caja, 24)
        self.assertEqual(p.peso_unitario_kg, Decimal("0.2500"))

    def test_validacion_de_campos(self):
        p = Producto.objects.get(codigo="900001")
        r = self.client.post(reverse("productos:detalle", args=[p.pk]), {
            "peso_unitario_kg": "-1", "factor_caja": "abc", "notas": "<script>"})
        self.assertEqual(r.status_code, 200)
        form = r.context["form"]
        self.assertIn("peso_unitario_kg", form.errors)
        self.assertIn("factor_caja", form.errors)
        self.assertIn("notas", form.errors)

    def test_ventas_solo_completa_el_peso(self):
        ana = Usuario.objects.create_user("ana", password="Clave.Segura.2026", rol=Rol.VENTAS)
        self.client.force_login(ana)
        p = Producto.objects.get(codigo="900001")
        self.client.post(reverse("productos:detalle", args=[p.pk]), {
            "peso_unitario_kg": "0.300", "factor_caja": "99", "inactivo_mapi": "on"})
        p.refresh_from_db()
        self.assertEqual(p.peso_unitario_kg, Decimal("0.3000"))
        self.assertEqual(p.factor_caja, 25)
        self.assertFalse(p.inactivo_mapi)

    def test_consulta_no_edita(self):
        consulta = Usuario.objects.create_user("c", password="Clave.Segura.2026", rol=Rol.CONSULTA)
        self.client.force_login(consulta)
        p = Producto.objects.get(codigo="900001")
        self.client.post(reverse("productos:detalle", args=[p.pk]), {"peso_unitario_kg": "9"})
        p.refresh_from_db()
        self.assertEqual(p.peso_unitario_kg, Decimal("0.2520"))
        self.assertEqual(self.client.get(reverse("productos:marcas")).status_code, 403)

    def test_marca_por_grupo_la_heredan_los_productos(self):
        grupo = GrupoMarcaICON.objects.get(nombre="DULCERA")
        self.client.post(reverse("productos:marcas"), {"grupo": grupo.pk, "marca": "Dulcera"})
        p = Producto.objects.get(codigo="900001")
        self.assertEqual(p.marca.nombre, "DULCERA")
        self.assertEqual(p.marca_origen, OrigenDato.GRUPO)
        self.assertTrue(RegistroAuditoria.objects.filter(accion=Accion.MARCA).exists())
        # Aceptar sugerencias asigna el resto
        self.client.post(reverse("productos:marcas"), {"aceptar_sugerencias": "1"})
        self.assertFalse(GrupoMarcaICON.objects.filter(marca__isnull=True).exists())

    def test_inactivos_sugeridos(self):
        r = self.client.get(reverse("productos:lista"), {"estado": "sugeridos"})
        codigos = {f["p"].codigo for f in r.context["filas"]}
        self.assertEqual(codigos, {"900003"})  # 1 unidad en el último stock
        p = Producto.objects.get(codigo="900003")
        self.client.post(reverse("productos:marcar_inactivos"), {"producto": [p.pk]})
        p.refresh_from_db()
        self.assertTrue(p.inactivo_mapi)
        r = self.client.get(reverse("productos:lista"))
        self.assertNotContains(r, "FIDEO MUESTRA")

    def test_busqueda_rapida_con_1000_productos(self):
        Producto.objects.bulk_create([Producto(codigo=str(700000 + i), nombre=f"PRODUCTO {i} 12X100GR",
                                               busqueda=f"{700000 + i} producto {i} 12x100gr") for i in range(1000)])
        inicio = time.monotonic()
        r = self.client.get(reverse("productos:lista"), {"q": "producto 99"})
        self.assertLess(time.monotonic() - inicio, 2)
        self.assertEqual(r.status_code, 200)
