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
