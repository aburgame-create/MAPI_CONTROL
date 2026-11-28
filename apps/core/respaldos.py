"""Respaldo diario de la base de datos (RNF-08, RF-36).

- Copia el archivo SQLite a la carpeta de respaldos con la fecha en el nombre,
  usando la copia en caliente de SQLite (segura aunque alguien esté usando el sistema).
- Borra los respaldos con más días de los configurados (30 por defecto).
- ``probar_restauracion`` abre una copia y verifica que esté sana y tenga datos.
"""

import logging
import re
import shutil
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.db import close_old_connections, connection
from django.utils import timezone

from .models import Configuracion, RegistroRespaldo

log = logging.getLogger("mapi")

PREFIJO = "mapi_"
PATRON = re.compile(r"^mapi_(\d{4}-\d{2}-\d{2})_(\d{6})\.sqlite3$")
_candado = threading.Lock()


def ruta_base_datos() -> Path:
    return Path(settings.DATABASES["default"]["NAME"])


def hacer_respaldo(*, manual=False, ahora=None) -> RegistroRespaldo:
    """Crea un respaldo y lo registra. Nunca lanza excepción: si falla, queda registrado."""
    ahora = timezone.localtime(ahora or timezone.now())
    config = Configuracion.actual()
    carpeta = config.ruta_respaldos()
    destino = carpeta / f"{PREFIJO}{ahora:%Y-%m-%d_%H%M%S}.sqlite3"
    try:
        if settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3":
            raise RuntimeError("El respaldo automático solo está preparado para SQLite.")
        carpeta.mkdir(parents=True, exist_ok=True)
        origen = sqlite3.connect(str(ruta_base_datos()))
        try:
            copia = sqlite3.connect(str(destino))
            try:
                origen.backup(copia)
            finally:
                copia.close()
        finally:
            origen.close()
        borrados = limpiar_antiguos(carpeta, config.dias_conservar_respaldos, ahora)
        mensaje = "Respaldo correcto."
        if borrados:
            mensaje += f" Se borraron {borrados} respaldo(s) con más de {config.dias_conservar_respaldos} días."
        registro = RegistroRespaldo.objects.create(
            correcto=True, archivo=str(destino), tamano_bytes=destino.stat().st_size,
            mensaje=mensaje, manual=manual,
        )
        log.info("Respaldo creado: %s", destino)
    except Exception as error:  # se registra el fallo para avisarlo en el inicio
        log.exception("Falló el respaldo")
        registro = RegistroRespaldo.objects.create(
            correcto=False, archivo=str(destino), mensaje=f"Falló el respaldo: {error}"[:500], manual=manual,
        )
    return registro


def limpiar_antiguos(carpeta: Path, dias: int, ahora=None) -> int:
    """Borra los respaldos cuya fecha (en el nombre) tenga más de ``dias`` días."""
    ahora = timezone.localtime(ahora or timezone.now())
    limite = ahora.date() - timedelta(days=dias)
    borrados = 0
    for archivo in carpeta.glob(f"{PREFIJO}*.sqlite3"):
        coincide = PATRON.match(archivo.name)
        if not coincide:
            continue
        fecha = datetime.strptime(coincide.group(1), "%Y-%m-%d").date()
        if fecha < limite:
            archivo.unlink(missing_ok=True)
            borrados += 1
    return borrados


def listar_archivos():
    carpeta = Configuracion.actual().ruta_respaldos()
    if not carpeta.exists():
        return []
    return sorted((a for a in carpeta.glob(f"{PREFIJO}*.sqlite3") if PATRON.match(a.name)), reverse=True)


def probar_restauracion(archivo: Path) -> tuple[bool, str]:
    """Abre la copia como si se fuera a restaurar y revisa que esté sana."""
    archivo = Path(archivo)
    if not archivo.exists():
        return False, f"No existe el archivo {archivo}"
    try:
        con = sqlite3.connect(f"file:{archivo}?mode=ro", uri=True)
        try:
            estado = con.execute("PRAGMA integrity_check").fetchone()[0]
            if estado != "ok":
                return False, f"La copia está dañada: {estado}"
            tablas = {f[0] for f in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "cuentas_usuario" not in tablas:
                return False, "La copia no tiene las tablas de Mapi Control."
            usuarios = con.execute("SELECT COUNT(*) FROM cuentas_usuario").fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error as error:
        return False, f"No se pudo abrir la copia: {error}"
    return True, f"La copia está sana: {len(tablas)} tablas y {usuarios} usuario(s)."


def restaurar(archivo: Path) -> Path:
    """Reemplaza la base de datos actual por la copia. Antes guarda la actual
    como «antes_de_restaurar_...». Solo se usa desde la línea de comandos con el
    sistema detenido."""
    archivo = Path(archivo)
    ok, mensaje = probar_restauracion(archivo)
    if not ok:
        raise RuntimeError(mensaje)
    actual = ruta_base_datos()
    connection.close()
    seguridad = actual.with_name(f"antes_de_restaurar_{datetime.now():%Y-%m-%d_%H%M%S}.sqlite3")
    if actual.exists():
        shutil.copy2(actual, seguridad)
    shutil.copy2(archivo, actual)
    return seguridad


# --- Respaldo automático diario ---------------------------------------------

def respaldo_de_hoy_hecho(ahora=None) -> bool:
    hoy = timezone.localtime(ahora or timezone.now()).date()
    ultimo = RegistroRespaldo.objects.filter(correcto=True).order_by("-fecha").first()
    return ultimo is not None and timezone.localtime(ultimo.fecha).date() == hoy


_ultimo_intento = None


def lanzar_si_toca():
    """Si hoy no hay respaldo correcto, lo hace en segundo plano.
    Si falla, reintenta como máximo una vez por hora."""
    global _ultimo_intento
    ahora = timezone.now()
    if _ultimo_intento is not None and ahora - _ultimo_intento < timedelta(hours=1):
        return
    if not _candado.acquire(blocking=False):
        return
    try:
        _ultimo_intento = ahora
        if respaldo_de_hoy_hecho(ahora):
            return
    except Exception:
        _candado.release()
        raise

    def tarea():
        try:
            hacer_respaldo()
        finally:
            close_old_connections()
            connection.close()
            _candado.release()

    threading.Thread(target=tarea, name="respaldo-diario", daemon=True).start()


def estado_respaldo():
    """Datos para el aviso del inicio."""
    ultimo_ok = RegistroRespaldo.objects.filter(correcto=True).order_by("-fecha").first()
    ultimo = RegistroRespaldo.objects.order_by("-fecha").first()
    ahora = timezone.now()
    if ultimo_ok is None:
        nivel = "rojo"
        texto = "Todavía no hay ningún respaldo correcto."
    elif ahora - ultimo_ok.fecha > timedelta(days=2):
        nivel = "rojo"
        texto = "El último respaldo correcto tiene más de 2 días."
    elif ahora - ultimo_ok.fecha > timedelta(hours=26):
        nivel = "ambar"
        texto = "Hoy todavía no se hizo el respaldo."
    else:
        nivel = "verde"
        texto = "Respaldo al día."
    fallo = ultimo if ultimo is not None and not ultimo.correcto else None
    if fallo is not None and nivel == "verde":
        nivel = "ambar"
    # RNF-08: se prueba una restauración al mes.
    ultima_prueba = (RegistroRespaldo.objects.filter(restauracion_probada_el__isnull=False)
                     .order_by("-restauracion_probada_el").first())
    prueba_pendiente = ultimo_ok is not None and (
        ultima_prueba is None or ahora - ultima_prueba.restauracion_probada_el > timedelta(days=30))
    return {"nivel": nivel, "texto": texto, "ultimo_ok": ultimo_ok, "fallo": fallo,
            "ultima_prueba": ultima_prueba, "prueba_pendiente": prueba_pendiente}
