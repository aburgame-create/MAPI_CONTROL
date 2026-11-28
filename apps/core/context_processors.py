from apps.cuentas.models import Rol

TODOS = tuple(Rol.values)
SOLO_ADMIN = (Rol.ADMINISTRADOR,)

# (texto, nombre de la url o None si aún no existe, roles que la ven, entrega en que llega)
MENU = [
    ("Principal", [
        ("Inicio", "core:inicio", TODOS, None),
        ("Indicadores", "tablero:indicadores", TODOS, None),
    ]),
    ("Consultas", [
        ("Productos", "productos:lista", TODOS, None),
        ("Kardex", "inventario:kardex", (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.CONSULTA), None),
        ("Resumen mensual", "inventario:resumen", (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.CONSULTA), None),
        ("Peso vendido", "ventas:peso", (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS), None),
        ("Precios", "comercial:precios", TODOS, None),
        ("Verificar precios", "comercial:verificacion", TODOS, None),
        ("Bonificaciones", "comercial:bonificaciones", TODOS, None),
        ("Malla de bonificaciones", "comercial:malla", TODOS, None),
    ]),
    ("Cargas", [
        ("Subir archivo", "cargas:subir", (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS), None),
        ("Historial de cargas", "cargas:historial", (Rol.ADMINISTRADOR, Rol.OPERACIONES, Rol.VENTAS), None),
    ]),
    ("Ayuda", [
        ("Glosario", "catalogo:glosario", TODOS, None),
        ("Mi contraseña", "cuentas:cambiar_clave", TODOS, None),
    ]),
    ("Administración", [
        ("Usuarios", "cuentas:usuarios", SOLO_ADMIN, None),
        ("Auditoría", "auditoria:lista", SOLO_ADMIN, None),
        ("Marcas", "productos:marcas", (Rol.ADMINISTRADOR, Rol.OPERACIONES), None),
        ("Diccionario de columnas", "cargas:diccionario", SOLO_ADMIN, None),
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
