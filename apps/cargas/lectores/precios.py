"""Lector de las listas de precios de Molitalia (tarea 5.1).

Cada archivo (Confites; Fanny, avenas y tomates; Mascotas) trae una hoja por canal.
Se usa la hoja marcada en Configuración como «la que aplica a Mapi» (DIM LIMA).
El encabezado ocupa 3 o 4 filas y varias columnas no tienen nombre, así que todo se
ubica alrededor de la columna «uni vta»:

    … | código («material») | descripción | uni vta | precio (cred2) | precio sugerido | % …

Las filas separadoras («CATEGORIA CHOCOLATES», «PESCADOS») dan la categoría.
La fecha de vigencia («01.08.2026») está en las primeras filas.
"""

import re
from datetime import date, datetime

import pandas as pd

from apps.core.texto import a_decimal, codigo_limpio, sin_tildes

from ..lectura import ErrorLectura, normalizar_columna
from .base import Analisis, texto

UNIDAD_VENTA = {"uni vta", "unid vta", "unidad venta", "unidad de venta"}
POR_UNIDAD = {"UN", "UND", "UNI", "BOL", "BLS", "SAC", "SCO", "PAQ", "LAT", "BOT", "FCO"}
CAJA = {"CAJ", "CJA", "CJ", "CAJA"}
DISPLAY = {"DP", "DIS", "DSP", "DISPLAY"}


def _norm_hoja(nombre):
    return re.sub(r"\s+", " ", sin_tildes(nombre)).strip()


def hojas_que_aplican():
    from apps.core.models import HojaPrecios

    return list(HojaPrecios.objects.filter(usar=True))


def _fila_unidad_venta(tabla, max_filas=12):
    """(fila, columna) de la celda «uni vta», o None."""
    for i in range(min(max_filas, len(tabla))):
        for j, v in enumerate(tabla.iloc[i].tolist()):
            if v is not None and normalizar_columna(v) in UNIDAD_VENTA:
                return i, j
    return None


def elegir_tabla(tablas):
    """Elige la hoja que aplica a Mapi y arma el mapa de columnas por posición.
    Devuelve (hoja, tabla, fila de encabezado, mapa)."""
    hojas = hojas_que_aplican()
    nombres = {_norm_hoja(h.nombre): h for h in hojas}
    for hoja, tabla in tablas:
        config = nombres.get(_norm_hoja(hoja))
        if config is None:
            continue
        ubicada = _fila_unidad_venta(tabla)
        if ubicada is None:
            raise ErrorLectura(f"La hoja «{hoja.strip()}» no tiene la columna «uni vta». Revisa que sea la lista de "
                               "precios de Molitalia.")
        fila, u = ubicada
        if u < 2:
            raise ErrorLectura(f"En la hoja «{hoja.strip()}» no encuentro el código y la descripción antes de «uni vta».")
        mapa = {"codigo": u - 2, "nombre": u - 1, "unidad_venta": u, "precio": u + 1}
        # «Precio Sugerido» va en la fila de arriba, dos columnas después de «uni vta».
        for i in range(max(0, fila - 2), fila + 1):
            if u + 2 < tabla.shape[1] and "sugerido" in sin_tildes(texto(tabla.iloc[i, u + 2])):
                mapa["sugerido"] = u + 2
        tabla.attrs["hoja"] = hoja.strip()
        tabla.attrs["incluye_igv"] = config.incluye_igv
        return hoja, tabla, fila, mapa
    disponibles = ", ".join(f"«{h.strip()}»" for h, _ in tablas)
    buscadas = " o ".join(f"«{h.nombre}»" for h in hojas) or "(ninguna marcada)"
    raise ErrorLectura(
        f"Este archivo no tiene la hoja {buscadas}, que es la que aplica a Mapi según Configuración. "
        f"Hojas del archivo: {disponibles}. Si para este archivo corresponde otra hoja, márcala en Configuración."
    )


def _fecha(valor):
    if isinstance(valor, (datetime, pd.Timestamp)):
        return valor.date()
    if isinstance(valor, date):
        return valor
    m = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", texto(valor))
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    return None


def vigencia(tabla, fila_encabezado):
    """La fecha más reciente escrita en las filas del encabezado («01.08.2026»)."""
    fechas = [f for i in range(fila_encabezado + 1) for f in map(_fecha, tabla.iloc[i].tolist()) if f]
    return max(fechas) if fechas else None


def analizar(tabla, fila_encabezado, mapa, nombre_archivo) -> Analisis:
    res = Analisis()
    hoja = tabla.attrs.get("hoja", "")
    res.extra = {"hoja": hoja, "incluye_igv": tabla.attrs.get("incluye_igv", True)}
    categoria = ""
    vistos = set()
    dice_igv = False
    for i in range(fila_encabezado + 1, len(tabla)):
        valores = tabla.iloc[i].tolist()
        llenas = [texto(v) for v in valores if texto(v)]
        if not llenas:
            continue
        codigo = codigo_limpio(valores[mapa["codigo"]])
        unidad = texto(valores[mapa["unidad_venta"]]).upper()
        if not codigo.isdigit():
            if "igv" in sin_tildes(" ".join(llenas)):
                dice_igv = "inc" in sin_tildes(" ".join(llenas))
            elif len(llenas) == 1 and not unidad:
                categoria = re.sub(r"^categoria\s+", "", llenas[0], flags=re.IGNORECASE).strip()[:80]
            continue
        res.filas_leidas += 1
        fila_excel = i + 1
        try:
            precio = a_decimal(valores[mapa["precio"]])
            sugerido = a_decimal(valores[mapa["sugerido"]]) if "sugerido" in mapa else None
        except ValueError as error:
            res.rechazadas.append({"fila": fila_excel, "motivo": str(error).capitalize() + "."})
            continue
        if not unidad:
            res.rechazadas.append({"fila": fila_excel, "motivo": f"El producto {codigo} no tiene unidad de venta."})
            continue
        if precio is None or precio <= 0:
            res.rechazadas.append({"fila": fila_excel, "motivo": f"El producto {codigo} no tiene precio."})
            continue
        if codigo in vistos:
            res.rechazadas.append({"fila": fila_excel, "motivo": f"Repetida: el producto {codigo} ya aparece antes."})
            continue
        vistos.add(codigo)
        res.filas.append({
            "fila": fila_excel, "codigo": codigo,
            "nombre": re.sub(r"\s+", " ", texto(valores[mapa["nombre"]]).replace("\xa0", " ")).strip(),
            "unidad": unidad[:10], "precio": precio.quantize(precio.__class__("0.0001")),
            "sugerido": sugerido.quantize(sugerido.__class__("0.0001")) if sugerido and sugerido > 0 else None,
            "categoria": categoria,
        })
    if dice_igv and not res.extra["incluye_igv"]:
        res.avisos.append(f"La hoja «{hoja}» dice «Precios Inc IGV», pero en Configuración está marcada como "
                          "«sin IGV». Revisa la configuración antes de guardar.")
    res.avisos.insert(0, f"Se leyó la hoja «{hoja}» ({'incluye' if res.extra['incluye_igv'] else 'sin'} IGV, "
                         "según Configuración).")
    fecha = vigencia(tabla, fila_encabezado)
    if fecha:
        res.periodo_desde = res.periodo_hasta = fecha
        res.periodo_origen = "Fecha de vigencia escrita en la lista"
    else:
        res.periodo_obligatorio = True
        res.periodo_origen = "La lista no trae su fecha de vigencia: elígela"
    return res


_GRUPO_X = re.compile(r"\d+(?:[.,]\d+)?(?:\s*X\s*\d+(?:[.,]\d+)?)+", re.IGNORECASE)


def multiplos(nombre):
    """Números del último grupo «AxBxC» del nombre, sin el último (el peso):
    «16X6X32GR» → [16, 6]; «12 X 182 GR» → [12]; «6X24X22.5» → [6, 24]; «15KG» → []."""
    grupos = _GRUPO_X.findall(str(nombre or "").replace("\xa0", " "))
    if not grupos:
        return []
    numeros = re.findall(r"\d+(?:[.,]\d+)?", grupos[-1])[:-1]
    return [int(n) for n in numeros if n.isdigit() and int(n) > 0]


def _producto(numeros):
    total = 1
    for n in numeros:
        total *= n
    return total


def unidades_por_presentacion(unidad, nombre, producto=None):
    """Cuántas unidades de ICON trae una unidad de venta de la lista. (cantidad, origen).

    Con datos reales: ICON cuenta la bolsa de 100 caramelos («18X100X5.5GR») como 1
    unidad, y la «BOL» de avena «12X270GR» trae 12. Por eso se usa primero el factor
    de empaque que sale del stock de ICON y solo después el nombre."""
    from apps.comercial.models import OrigenUnidades

    unidad = (unidad or "").upper()
    if unidad in POR_UNIDAD - {"BOL", "BLS"}:
        return 1, OrigenUnidades.UNIDAD
    numeros = multiplos(nombre)
    factor = producto.factor_caja if producto is not None and producto.factor_caja and not producto.factor_revisar \
        else None
    if unidad in DISPLAY:
        # La caja trae A displays: el display trae (unidades de la caja en ICON) / A.
        if factor and numeros and factor % numeros[0] == 0:
            return factor // numeros[0], OrigenUnidades.FACTOR
        if len(numeros) >= 2:
            return _producto(numeros[1:]), OrigenUnidades.NOMBRE
        if numeros:
            return 1, OrigenUnidades.NOMBRE
        return 1, OrigenUnidades.REVISAR
    if unidad in CAJA or unidad in {"BOL", "BLS"}:
        if factor:
            return factor, OrigenUnidades.FACTOR
        if numeros:
            return _producto(numeros), OrigenUnidades.NOMBRE
        if unidad in {"BOL", "BLS"}:
            return 1, OrigenUnidades.UNIDAD
        return 1, OrigenUnidades.REVISAR
    return 1, OrigenUnidades.REVISAR


def vista_previa(carga, analisis, desde, hasta):
    from apps.catalogo.models import Producto
    from apps.comercial.models import PrecioLista

    from ..models import Carga

    codigos = [f["codigo"] for f in analisis.filas]
    existentes = PrecioLista.objects.vigentes().filter(vigencia=desde, codigo__in=codigos)
    previos = dict(existentes.values_list("codigo", "precio"))
    anteriores = list(Carga.objects.filter(pk__in=set(existentes.values_list("carga_id", flat=True)))
                      .select_related("usuario"))
    reemplazos = [{"codigo": f["codigo"], "nombre": f["nombre"], "bodega": f["unidad"],
                   "antes": str(previos[f["codigo"]]), "despues": str(f["precio"])}
                  for f in analisis.filas if f["codigo"] in previos and previos[f["codigo"]] != f["precio"]]
    en_catalogo = set(Producto.objects.filter(codigo__in=codigos).values_list("codigo", flat=True))
    fuera = sorted({(f["codigo"], f["nombre"]) for f in analisis.filas if f["codigo"] not in en_catalogo})
    if fuera:
        analisis.avisos.append(f"{len(fuera)} productos de la lista todavía no están en ICON (no se crean; su "
                               "precio se guarda igual y se usará cuando el producto aparezca).")
    return {
        "anteriores": anteriores, "nuevas": len(analisis.filas) - len(previos), "reemplazadas": len(previos),
        "reemplazos_con_cambio": reemplazos[:300], "cantidad_con_cambio": len(reemplazos),
        "productos_nuevos": [], "cantidad_productos_nuevos": 0, "cambios_nombre": [],
        "etiqueta_bodega": "Unidad de venta", "fuera_de_catalogo": fuera[:300],
        "hoja": analisis.extra.get("hoja"), "incluye_igv": analisis.extra.get("incluye_igv"),
    }


def aplicar(carga, analisis, desde, hasta, previa):
    from apps.catalogo.models import Producto
    from apps.comercial.models import PrecioLista

    from ..models import EstadoCarga

    codigos = [f["codigo"] for f in analisis.filas]
    PrecioLista.objects.vigentes().filter(vigencia=desde, codigo__in=codigos).update(reemplazada_por=carga)
    for anterior in previa["anteriores"]:
        if not PrecioLista.objects.filter(carga=anterior, reemplazada_por__isnull=True).exists():
            anterior.estado = EstadoCarga.REEMPLAZADA
            anterior.save(update_fields=["estado"])
    productos = Producto.objects.in_bulk(codigos, field_name="codigo")
    filas = []
    for f in analisis.filas:
        cantidad, origen = unidades_por_presentacion(f["unidad"], f["nombre"], productos.get(f["codigo"]))
        filas.append(PrecioLista(
            carga=carga, vigencia=desde, hoja=analisis.extra.get("hoja", "")[:60], codigo=f["codigo"],
            descripcion=f["nombre"][:200], categoria=f["categoria"], unidad_venta=f["unidad"],
            unidades_presentacion=cantidad, unidades_origen=origen, precio=f["precio"],
            precio_sugerido=f["sugerido"], incluye_igv=analisis.extra.get("incluye_igv", True),
            fila_excel=f["fila"]))
    PrecioLista.objects.bulk_create(filas, batch_size=1000)
    return previa["anteriores"], []
