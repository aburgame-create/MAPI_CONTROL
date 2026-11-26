"""
Configuración de Mapi Control.

Los datos (base de datos, respaldos, Excel subidos y clave secreta) viven FUERA
de la carpeta del código, para que nunca se mezclen con el repositorio:

- Windows: C:\\MapiControl\\datos   (lo crea instalar.bat)
- Otros sistemas: ~/MapiControl/datos

Se puede cambiar con un archivo .env en la carpeta del sistema (ver .env.ejemplo):

- MAPI_DATOS: carpeta de datos (por ejemplo D:\\MapiControl\\datos).
- MAPI_DB: ruta del archivo de base de datos (por defecto, MAPI_DATOS\\db.sqlite3).
- MAPI_DEBUG: "1" para desarrollo (errores detallados), "0" en la PC de la oficina.
- MAPI_HOSTS: direcciones permitidas, separadas por coma (por ejemplo "192.168.1.20,localhost").
  El nombre y las direcciones de red de esta PC se agregan solos.
- MAPI_PUERTO: puerto del servidor de la oficina (por defecto 8000).
"""

import os
import secrets
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _cargar_env(archivo: Path):
    """Lee líneas CLAVE=valor del archivo .env (sin librerías extra).
    Las variables que ya existen en el sistema tienen prioridad."""
    if not archivo.exists():
        return
    for linea in archivo.read_text(encoding="utf-8-sig").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


_cargar_env(BASE_DIR / ".env")

PRUEBAS = "test" in sys.argv
_DATOS_POR_DEFECTO = Path("C:/MapiControl/datos") if os.name == "nt" else Path.home() / "MapiControl" / "datos"
DATOS_DIR = Path(os.environ.get("MAPI_DATOS") or _DATOS_POR_DEFECTO)
DATOS_DIR.mkdir(parents=True, exist_ok=True)


def _leer_clave_secreta() -> str:
    """La clave secreta se genera la primera vez y se guarda en la carpeta de datos."""
    clave = os.environ.get("MAPI_SECRET_KEY")
    if clave:
        return clave
    archivo = DATOS_DIR / "secret_key.txt"
    if not archivo.exists():
        archivo.write_text(secrets.token_urlsafe(50), encoding="utf-8")
    return archivo.read_text(encoding="utf-8").strip()


SECRET_KEY = _leer_clave_secreta()
DEBUG = os.environ.get("MAPI_DEBUG", "1") == "1"
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("MAPI_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
if DEBUG:
    ALLOWED_HOSTS.append("*")
else:
    # Para abrirlo desde otras PCs de la oficina con el nombre o la IP de esta PC.
    import socket

    try:
        _nombre = socket.gethostname()
        ALLOWED_HOSTS += [_nombre, _nombre.lower(), *socket.gethostbyname_ex(_nombre)[2]]
    except OSError:
        pass
MAPI_PUERTO = int(os.environ.get("MAPI_PUERTO") or 8000)

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # Módulos de Mapi Control
    "apps.core",
    "apps.cuentas",
    "apps.auditoria",
    "apps.catalogo",
    "apps.inventario",
    "apps.cargas",
    "apps.ventas",
    "apps.comercial",
    "apps.tablero",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Sirve los archivos estáticos (CSS, JS) sin depender del modo de desarrollo.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Obliga a iniciar sesión en todas las pantallas salvo el login.
    "apps.cuentas.middleware.LoginObligatorioMiddleware",
    # Lanza el respaldo diario si todavía no se hizo hoy.
    "apps.core.middleware.RespaldoDiarioMiddleware",
]

ROOT_URLCONF = "mapi.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.menu",
            ],
            "builtins": ["apps.catalogo.templatetags.glosario"],
        },
    },
]

WSGI_APPLICATION = "mapi.wsgi.application"

# Base de datos: un solo archivo SQLite. El acceso pasa siempre por el ORM de
# Django, así que más adelante se puede cambiar a PostgreSQL sin reescribir.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("MAPI_DB") or str(DATOS_DIR / "db.sqlite3"),
        "OPTIONS": {"timeout": 20},
    }
}

# --- Usuarios y contraseñas -------------------------------------------------
AUTH_USER_MODEL = "cuentas.Usuario"

# Argon2 primero (el más seguro); PBKDF2 queda como respaldo.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "cuentas:login"
LOGIN_REDIRECT_URL = "core:inicio"
LOGOUT_REDIRECT_URL = "cuentas:login"

# Bloqueo por intentos fallidos (RNF-02)
MAPI_INTENTOS_MAXIMOS = 5
MAPI_MINUTOS_BLOQUEO = 15

# Sesión: se cierra sola tras 30 minutos sin uso (RNF-03)
SESSION_COOKIE_AGE = 30 * 60
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True

# --- Idioma, hora y formatos (RNF-19) ----------------------------------------
LANGUAGE_CODE = "es-pe"
TIME_ZONE = "America/Lima"
USE_I18N = True
USE_TZ = True
FORMAT_MODULE_PATH = ["mapi.formats"]

# --- Archivos estáticos -----------------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
WHITENOISE_USE_FINDERS = True  # funciona aunque no se haya corrido collectstatic
STATIC_ROOT.mkdir(exist_ok=True)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Respaldos (RNF-08) ------------------------------------------------------
# La carpeta y los días se cambian desde la pantalla Configuración; esto es
# solo el valor inicial.
MAPI_CARPETA_RESPALDOS = DATOS_DIR / "respaldos"
MAPI_RESPALDO_AUTOMATICO = True

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"consola": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "loggers": {
        "mapi": {"handlers": ["consola"], "level": "INFO"},
        "django.request": {"handlers": ["consola"], "level": "ERROR", "propagate": False},
    },
}

# Durante las pruebas automáticas no se lanzan respaldos en segundo plano.
if PRUEBAS:
    MAPI_RESPALDO_AUTOMATICO = False

# Excel originales de cada carga (trazabilidad), en la carpeta de datos.
MEDIA_ROOT = DATOS_DIR / "archivos"
MEDIA_URL = "media/"
# Tamaño máximo de un archivo subido (los movimientos de ICON pesan unos 20 MB).
DATA_UPLOAD_MAX_MEMORY_SIZE = 60 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

if PRUEBAS:
    import tempfile  # noqa: E402

    # Las pruebas guardan los Excel subidos en una carpeta temporal.
    MEDIA_ROOT = Path(tempfile.mkdtemp(prefix="mapi_pruebas_"))
    LOGGING["loggers"]["mapi"]["level"] = "CRITICAL"  # los fallos simulados no ensucian la salida
