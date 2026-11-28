from io import BytesIO

from django.core.exceptions import PermissionDenied
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from apps.cuentas.models import Rol, Usuario

from .models import Accion, RegistroAuditoria
from .servicios import registrar


class AuditoriaTests(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("rodrigo", password="Clave.Segura.2026", rol=Rol.ADMINISTRADOR)
        self.client.force_login(self.admin)

    def test_no_se_puede_editar_ni_borrar(self):
        reg = registrar(Accion.CONFIGURACION, "prueba", usuario=self.admin)
        reg.descripcion = "cambiado"
        with self.assertRaises(PermissionDenied):
            reg.save()
        with self.assertRaises(PermissionDenied):
            reg.delete()

    def test_filtros_por_usuario_y_accion(self):
        otro = Usuario.objects.create_user("hugo", password="x", rol=Rol.CONSULTA)
        registrar(Accion.CONFIGURACION, "cambio A", usuario=self.admin)
        registrar(Accion.GLOSARIO, "cambio B", usuario=otro)
        r = self.client.get(reverse("auditoria:lista"), {"usuario": "hugo"})
        self.assertContains(r, "cambio B")
        self.assertNotContains(r, "cambio A")
        r = self.client.get(reverse("auditoria:lista"), {"accion": Accion.CONFIGURACION})
        self.assertContains(r, "cambio A")
        self.assertNotContains(r, "cambio B")

    def test_filtro_por_fecha(self):
        registrar(Accion.CONFIGURACION, "de hoy", usuario=self.admin)
        r = self.client.get(reverse("auditoria:lista"), {"desde": "2000-01-01", "hasta": "2000-01-31"})
        self.assertNotContains(r, "de hoy")

    def test_exportar_excel(self):
        registrar(Accion.CONFIGURACION, "para exportar", usuario=self.admin,
                  antes={"x": 1}, despues={"x": 2})
        r = self.client.get(reverse("auditoria:lista"), {"exportar": "excel"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("spreadsheetml", r["Content-Type"])
        hoja = load_workbook(BytesIO(r.content)).active
        self.assertEqual(hoja["A1"].value, "Fecha")
        descripciones = [c.value for c in hoja["D"]]
        self.assertIn("para exportar", descripciones)
