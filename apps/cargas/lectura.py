"""Lectura de los Excel: detecta el formato (xlsx, xls o página HTML con extensión
.xls, como exporta ICON), ubica la fila de encabezados y traduce las columnas con
el diccionario."""

import difflib
import io
import re

import pandas as pd

from apps.core.texto import sin_tildes

from .tipos import TIPOS


class ErrorLectura(Exception):
    """Error que se muestra tal cual al usuario."""


def normalizar_columna(texto) -> str:
    texto = sin_tildes(texto).replace("\n", " ")
    texto = re.sub(r"[^a-z0-9%]+", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def leer_tablas(contenido: bytes) -> list[tuple[str, pd.DataFrame]]:
    """Devuelve [(nombre de hoja, tabla sin encabezado)]. Todo se lee como texto u
    objeto, sin que pandas adivine tipos."""
    inicio = contenido[:8]
    try:
        if inicio.startswith(b"PK"):
            hojas = pd.read_excel(io.BytesIO(contenido), sheet_name=None, header=None, dtype=object,
                                  engine="openpyxl")
        elif inicio.startswith(b"\xd0\xcf\x11\xe0"):
            hojas = pd.read_excel(io.BytesIO(contenido), sheet_name=None, header=None, dtype=object,
                                  engine="xlrd")
        else:
            texto = _decodificar(contenido)
            if "<table" not in texto[:200000].lower():
                raise ErrorLectura("El archivo no parece un Excel. Exporta de nuevo el reporte y vuelve a subirlo.")
            hojas = {f"Tabla {i + 1}": t for i, t in enumerate(_tablas_html(texto))}
    except ErrorLectura:
        raise
    except Exception as error:
        raise ErrorLectura(f"No se pudo abrir el archivo ({error}). ¿Está dañado o protegido con contraseña?")
    return [(str(nombre), tabla) for nombre, tabla in hojas.items() if not tabla.empty]


def _tablas_html(texto: str) -> list[pd.DataFrame]:
    """Lee cada <table> de la página celda por celda, como texto (así «01» sigue
    siendo «01» y no se convierte en 1)."""
    from lxml import html as lxml_html

    documento = lxml_html.fromstring(texto)
    tablas = []
    for tabla in documento.iter("table"):
        filas = []
        for tr in tabla.iter("tr"):
            celdas = []
            for celda in tr:
                if celda.tag not in ("td", "th"):
                    continue
                valor = " ".join(celda.text_content().split())
                celdas.append(valor)
                celdas.extend([""] * (int(celda.get("colspan", "1") or 1) - 1))
            if celdas:
                filas.append(celdas)
        if filas:
            ancho = max(len(f) for f in filas)
            tablas.append(pd.DataFrame([f + [""] * (ancho - len(f)) for f in filas], dtype=object))
    return tablas


def _decodificar(contenido: bytes) -> str:
    for codificacion in ("utf-8", "cp1252", "latin-1"):
        try:
            return contenido.decode(codificacion)
        except UnicodeDecodeError:
            continue
    return contenido.decode("latin-1", errors="replace")


def nombres_por_campo(tipo, sinonimos_extra=None):
    """{campo: {nombres normalizados}} con los sinónimos fijos y los agregados en pantalla."""
    nombres = {c.campo: {normalizar_columna(c.campo), normalizar_columna(c.nombre_claro)}
               | {normalizar_columna(s) for s in c.sinonimos} for c in tipo.columnas}
    for campo, nombre in sinonimos_extra or []:
        if campo in nombres:
            nombres[campo].add(normalizar_columna(nombre))
    return nombres


def _sinonimos_bd(tipo_clave):
    from .models import SinonimoColumna

    return list(SinonimoColumna.objects.filter(tipo=tipo_clave).values_list("campo", "nombre"))


def ubicar_encabezado(tabla: pd.DataFrame, nombres: dict, max_filas=25):
    """Busca en las primeras filas la que más nombres de columna reconoce.
    Devuelve (índice de fila, {campo: índice de columna}, cantidad reconocida)."""
    mejor = (None, {}, 0)
    for i in range(min(max_filas, len(tabla))):
        celdas = [normalizar_columna(v) if v is not None and str(v) != "nan" else "" for v in tabla.iloc[i].tolist()]
        mapa = {}
        for campo, opciones in nombres.items():
            for j, celda in enumerate(celdas):
                if celda and celda in opciones and j not in mapa.values():
                    mapa[campo] = j
                    break
        if len(mapa) > mejor[2]:
            mejor = (i, mapa, len(mapa))
    return mejor


def detectar_tipo(tablas, tipo_forzado=None):
    """Reconoce el tipo de archivo por sus columnas. Devuelve
    (tipo, hoja, tabla, fila de encabezado, mapa de columnas)."""
    candidatos = [TIPOS[tipo_forzado]] if tipo_forzado else list(TIPOS.values())
    mejor = None
    for tipo in candidatos:
        nombres = nombres_por_campo(tipo, _sinonimos_bd(tipo.clave))
        obligatorias = {c.campo for c in tipo.columnas if c.obligatoria}
        for hoja, tabla in tablas:
            fila, mapa, cuantas = ubicar_encabezado(tabla, nombres)
            if fila is None:
                continue
            completas = len(obligatorias & set(mapa))
            puntaje = (completas / len(obligatorias), cuantas)
            if mejor is None or puntaje > mejor[0]:
                mejor = (puntaje, tipo, hoja, tabla, fila, mapa)
    if mejor is None or mejor[0][0] < 0.5:
        raise ErrorLectura(
            "No reconozco este archivo: no encuentro las columnas de ninguno de los tipos conocidos. "
            "Revisa que sea el reporte correcto de ICON o Molitalia."
        )
    _, tipo, hoja, tabla, fila, mapa = mejor
    return tipo, hoja, tabla, fila, mapa


def revisar_columnas(tipo, tabla, fila, mapa):
    """Errores por columnas obligatorias que faltan (con la más parecida) y avisos
    por columnas desconocidas."""
    encabezados = [str(v).strip() for v in tabla.iloc[fila].tolist() if v is not None and str(v).strip()
                   and str(v) != "nan"]
    usados = {str(tabla.iloc[fila, j]).strip() for j in mapa.values()}
    libres = [e for e in encabezados if e not in usados]
    errores = []
    for col in tipo.columnas:
        if col.obligatoria and col.campo not in mapa:
            parecida = difflib.get_close_matches(
                normalizar_columna(col.sinonimos[0]), [normalizar_columna(e) for e in libres], n=1, cutoff=0.5)
            original = next((e for e in libres if parecida and normalizar_columna(e) == parecida[0]), None)
            errores.append({
                "campo": col.campo,
                "esperada": col.sinonimos[0],
                "parecida": original,
                "texto": f"No encuentro la columna «{col.sinonimos[0]}» ({col.nombre_claro})"
                         + (f"; ¿es «{original}»?" if original else "."),
            })
    ignoradas = {normalizar_columna(i) for i in tipo.ignorar}
    desconocidas = [e for e in libres if normalizar_columna(e) not in ignoradas]
    return errores, desconocidas


def aviso_archivo_cortado(cantidad_filas: int):
    """RF-31: ICON corta los reportes por su campo «Límite»."""
    if cantidad_filas >= 500 and cantidad_filas % 500 == 0:
        return (f"El archivo tiene exactamente {cantidad_filas:,} filas de datos. ICON corta los reportes por su "
                f"campo «Límite»: revisa que no falten filas y exporta de nuevo con un límite mayor si hace falta.")
    return None
