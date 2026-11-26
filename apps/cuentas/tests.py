from datetime import timedelta

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.auditoria.models import Accion, RegistroAuditoria

from .models import Rol, Usuario

CLAVE = "Clave.Segura.2026"


def crear(username, rol=Rol.CONSULTA, **extra):
    return Usuario.objects.create_user(username=username, password=CLAVE, rol=rol, **extra)


class LoginYBloqueoTests(TestCase):
    def setUp(self):
        self.ana = crear("ana", Rol.VENTAS)

    def entrar(self, clave, usuario="ana"):
        return self.client.post(reverse("cuentas:login"), {"username": usuario, "password": clave})

    def test_login_correcto_y_auditoria(self):
        r = self.entrar(CLAVE)
        self.assertRedirects(r, reverse("core:inicio"))
        self.assertTrue(RegistroAuditoria.objects.filter(accion=Accion.LOGIN, usuario=self.ana).exists())

    def test_cinco_intentos_bloquean_15_minutos(self):
        for _ in range(4):
            self.entrar("mala")
        self.ana.refresh_from_db()
        self.assertFalse(self.ana.esta_bloqueado())
        r = self.entrar("mala")
        self.assertContains(r, "bloqueada 15 minutos")
        self.ana.refresh_from_db()
        self.assertTrue(self.ana.esta_bloqueado())
        restante = self.ana.bloqueado_hasta - timezone.now()
        self.assertGreater(restante, timedelta(minutes=14))
        self.assertLessEqual(restante, timedelta(minutes=15))
        # Bloqueada: ni con la contraseña correcta entra
        r = self.entrar(CLAVE)
        self.assertContains(r, "está bloqueada")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertTrue(RegistroAuditoria.objects.filter(accion=Accion.BLOQUEO, usuario=self.ana).exists())

    def test_pasado_el_bloqueo_puede_entrar(self):
        self.ana.bloqueado_hasta = timezone.now() - timedelta(seconds=1)
        self.ana.save()
        r = self.entrar(CLAVE)
        self.assertRedirects(r, reverse("core:inicio"))

    def test_login_correcto_reinicia_contador(self):
        for _ in range(3):
            self.entrar("mala")
        self.entrar(CLAVE)
        self.ana.refresh_from_db()
        self.assertEqual(self.ana.intentos_fallidos, 0)

    def test_usuario_inexistente_queda_en_auditoria(self):
        self.entrar("x", usuario="fantasma")
        self.assertTrue(RegistroAuditoria.objects.filter(accion=Accion.LOGIN_FALLIDO,
                                                         nombre_usuario="fantasma").exists())

    def test_sesion_expira_a_los_30_minutos_sin_uso(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, 30 * 60)
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)

    def test_sin_sesion_redirige_al_login(self):
        r = self.client.get(reverse("core:inicio"))
        self.assertRedirects(r, reverse("cuentas:login") + "?next=/", fetch_redirect_response=False)


class ContrasenasTests(TestCase):
    def test_contrasena_guardada_con_hash_argon2(self):
        u = crear("hugo")
        self.assertNotIn(CLAVE, u.password)
        self.assertTrue(u.password.startswith("argon2"))

    def test_cambiar_mi_contrasena(self):
        u = crear("gustavo", Rol.OPERACIONES)
        self.client.force_login(u)
        r = self.client.post(reverse("cuentas:cambiar_clave"), {
            "old_password": CLAVE, "new_password1": "Otra.Clave.99", "new_password2": "Otra.Clave.99"})
        self.assertRedirects(r, reverse("core:inicio"))
        u.refresh_from_db()
        self.assertTrue(u.check_password("Otra.Clave.99"))
        self.assertTrue(RegistroAuditoria.objects.filter(accion=Accion.CLAVE_CAMBIADA).exists())

    def test_contrasena_corta_rechazada(self):
        u = crear("gustavo")
        self.client.force_login(u)
        r = self.client.post(reverse("cuentas:cambiar_clave"), {
            "old_password": CLAVE, "new_password1": "Ab.1", "new_password2": "Ab.1"})
        self.assertEqual(r.status_code, 200)
        u.refresh_from_db()
        self.assertTrue(u.check_password(CLAVE))


class AdministracionUsuariosTests(TestCase):
    def setUp(self):
        self.admin = crear("rodrigo", Rol.ADMINISTRADOR)
        self.client.force_login(self.admin)

    def test_crear_usuario_obliga_a_cambiar_clave(self):
        r = self.client.post(reverse("cuentas:usuario_crear"), {
            "username": "ana.perez", "first_name": "Ana", "last_name": "Pérez", "rol": Rol.VENTAS,
            "password1": "Temporal.2026", "password2": "Temporal.2026"})
        self.assertRedirects(r, reverse("cuentas:usuarios"))
        ana = Usuario.objects.get(username="ana.perez")
        self.assertTrue(ana.debe_cambiar_clave)
        self.assertEqual(ana.rol, Rol.VENTAS)
        reg = RegistroAuditoria.objects.get(accion=Accion.USUARIO_CREADO)
        self.assertEqual(reg.usuario, self.admin)
        self.assertEqual(reg.valor_nuevo["rol"], "Ventas y peso")
        # Al entrar, se le pide cambiar la contraseña antes de seguir
        self.client.force_login(ana)
        r = self.client.get(reverse("core:inicio"))
        self.assertRedirects(r, reverse("cuentas:cambiar_clave"))

    def test_usuario_con_simbolos_rechazado(self):
        r = self.client.post(reverse("cuentas:usuario_crear"), {
            "username": "ana pérez!", "rol": Rol.VENTAS,
            "password1": "Temporal.2026", "password2": "Temporal.2026"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Usuario.objects.filter(first_name="ana").exists())
        self.assertContains(r, "letras, números y punto")

    def test_editar_usuario_guarda_antes_y_despues(self):
        hugo = crear("hugo", Rol.CONSULTA)
        self.client.post(reverse("cuentas:usuario_editar", args=[hugo.pk]), {
            "first_name": "Hugo", "last_name": "", "rol": Rol.OPERACIONES, "is_active": "on"})
        reg = RegistroAuditoria.objects.get(accion=Accion.USUARIO_EDITADO)
        self.assertEqual(reg.valor_anterior["rol"], "Consulta")
        self.assertEqual(reg.valor_nuevo["rol"], "Operaciones")

    def test_admin_no_puede_quitarse_su_rol(self):
        self.client.post(reverse("cuentas:usuario_editar", args=[self.admin.pk]), {
            "first_name": "", "last_name": "", "rol": Rol.CONSULTA, "is_active": "on"})
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rol, Rol.ADMINISTRADOR)

    def test_restablecer_clave_sin_verla(self):
        hugo = crear("hugo")
        r = self.client.get(reverse("cuentas:usuario_clave", args=[hugo.pk]))
        self.assertNotContains(r, hugo.password)
        self.client.post(reverse("cuentas:usuario_clave", args=[hugo.pk]), {
            "new_password1": "Nueva.Clave.77", "new_password2": "Nueva.Clave.77"})
        hugo.refresh_from_db()
        self.assertTrue(hugo.check_password("Nueva.Clave.77"))
        self.assertTrue(hugo.debe_cambiar_clave)
        self.assertTrue(RegistroAuditoria.objects.filter(accion=Accion.CLAVE_RESTABLECIDA).exists())

    def test_desbloquear(self):
        hugo = crear("hugo", bloqueado_hasta=timezone.now() + timedelta(minutes=10))
        self.client.post(reverse("cuentas:usuario_desbloquear", args=[hugo.pk]))
        hugo.refresh_from_db()
        self.assertFalse(hugo.esta_bloqueado())


class PermisosPorRolTests(TestCase):
    """Un usuario que no es Administrador no abre pantallas de Administrador
    ni escribiendo la dirección (tarea 1.3)."""

    PANTALLAS_ADMIN = [
        ("cuentas:usuarios", []),
        ("cuentas:usuario_crear", []),
        ("auditoria:lista", []),
        ("core:configuracion", []),
        ("core:respaldos", []),
        ("catalogo:termino_nuevo", []),
    ]

    def test_roles_no_admin_reciben_403(self):
        for rol in (Rol.CONSULTA, Rol.VENTAS, Rol.OPERACIONES):
            usuario = crear(f"u{rol}", rol)
            self.client.force_login(usuario)
            for nombre, args in self.PANTALLAS_ADMIN:
                with self.subTest(rol=rol, pantalla=nombre):
                    r = self.client.get(reverse(nombre, args=args))
                    self.assertEqual(r.status_code, 403)
            # Tampoco puede restablecer la clave de otro por POST directo
            otro = crear(f"otro{rol}")
            r = self.client.post(reverse("cuentas:usuario_clave", args=[otro.pk]),
                                 {"new_password1": "Hack.1234.x", "new_password2": "Hack.1234.x"})
            self.assertEqual(r.status_code, 403)
            otro.refresh_from_db()
            self.assertTrue(otro.check_password(CLAVE))
        self.assertTrue(RegistroAuditoria.objects.filter(accion=Accion.ACCESO_DENEGADO).exists())

    def test_todos_ven_inicio_y_glosario(self):
        for rol in Rol.values:
            self.client.force_login(crear(f"v{rol}", rol))
            for nombre in ("core:inicio", "catalogo:glosario", "cuentas:cambiar_clave"):
                with self.subTest(rol=rol, pantalla=nombre):
                    self.assertEqual(self.client.get(reverse(nombre)).status_code, 200)

    def test_menu_de_consulta_no_muestra_administracion(self):
        self.client.force_login(crear("consulta1", Rol.CONSULTA))
        r = self.client.get(reverse("core:inicio"))
        self.assertNotContains(r, reverse("cuentas:usuarios"))
        self.assertNotContains(r, "Auditoría")
