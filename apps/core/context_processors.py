from apps.cuentas.models import Rol

TODOS = tuple(Rol.values)
SOLO_ADMIN = (Rol.ADMINISTRADOR,)

# (texto, nombre de la url o None si aún no existe, roles que la ven, entrega en que llega)
MENU = [
    ("Principal", [
        ("Inicio", "core:inicio", TODOS, None),
    ]),
    ("Consultas", [
        ("Productos", None, TODOS, 2),
        ("Kardex", None, (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.CONSULTA), 3),
        ("Peso vendido", None, (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS), 4),
        ("Precios", None, TODOS, 5),
        ("Bonificaciones", None, TODOS, 6),
    ]),
    ("Cargas", [
        ("Subir archivo", None, (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS), 2),
        ("Historial de cargas", None, (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS), 2),
    ]),
    ("Ayuda", [
        ("Glosario", "catalogo:glosario", TODOS, None),
        ("Mi contraseña", "cuentas:cambiar_clave", TODOS, None),
    ]),
    ("Administración", [
        ("Usuarios", "cuentas:usuarios", SOLO_ADMIN, None),
        ("Auditoría", "auditoria:lista", SOLO_ADMIN, None),
        ("Configuración", "core:configuracion", SOLO_ADMIN, None),
        ("Respaldos", "core:respaldos", SOLO_ADMIN, None),
    ]),
]


def menu(request):
    usuario = getattr(request, "user", None)
    if usuario is None or not usuario.is_authenticated:
        return {}
    secciones = []
    for titulo, items in MENU:
        visibles = [
            {"texto": t, "url": u, "entrega": e}
            for t, u, roles, e in items
            if usuario.rol in roles
        ]
        if visibles:
            secciones.append({"titulo": titulo, "items": visibles})
    return {"menu_secciones": secciones}
