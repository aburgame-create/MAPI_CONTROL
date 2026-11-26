"""Utilidades de texto y números para leer los Excel de ICON y Molitalia."""

import re
import unicodedata
from decimal import Decimal, InvalidOperation


def sin_tildes(texto) -> str:
    """Minúsculas y sin tildes, para buscar: «GRETEL Fresa» → «gretel fresa»."""
    texto = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def a_decimal(valor):
    """Convierte «11,786.00», 3528, «  14 » o «-1,5» a Decimal. Vacío → None.
    Lanza ValueError si no es un número."""
    if valor is None:
        return None
    if isinstance(valor, float):
        if valor != valor:  # NaN
            return None
        return Decimal(str(valor))
    if isinstance(valor, (int, Decimal)):
        return Decimal(valor)
    texto = str(valor).strip().replace("\xa0", "").replace(" ", "")
    if texto in ("", "-", "nan", "None"):
        return None
    if "," in texto and "." in texto:
        texto = texto.replace(",", "")  # 11,786.00
    elif "," in texto:
        partes = texto.split(",")
        # 1,234 o 12,345,678 = miles; 1,5 = decimal
        texto = texto.replace(",", "") if all(len(p) == 3 for p in partes[1:]) else texto.replace(",", ".")
    try:
        return Decimal(texto)
    except InvalidOperation:
        raise ValueError(f"«{valor}» no es un número")


def codigo_limpio(valor) -> str:
    """Código de producto como texto de solo dígitos: 801775.0 → «801775», « 801775 » → «801775»."""
    if valor is None:
        return ""
    if isinstance(valor, float):
        if valor != valor:
            return ""
        if valor.is_integer():
            return str(int(valor))
    texto = str(valor).strip().replace(" ", "")
    if re.fullmatch(r"\d+\.0+", texto):
        texto = texto.split(".")[0]
    return texto


_UNIDAD = r"(KG|KGS|KILOS?|K|GR|GRS|GRAMOS|G|ML|LT|L)"
_PESO = re.compile(r"(\d+(?:[.,]\d+)?)\s*" + _UNIDAD + r"\b\.?", re.IGNORECASE)
_MULTIPLOS = re.compile(r"((?:\d+\s*X\s*)+)(\d+(?:[.,]\d+)?)\s*" + _UNIDAD + r"\b", re.IGNORECASE)


_SIN_UNIDAD = re.compile(r"\d+\s*X\s*(\d+(?:[.,]\d+)?)\s*$", re.IGNORECASE)


def peso_desde_nombre(nombre):
    """Peso por unidad en kg leído del nombre: «MARCO POLO SPAGHETTI 12X1 KG» → 1.000;
    «AMBRUJOS ... 25 X 252 GR» → 0.252. Si termina en «12X210» sin unidad, se asume
    gramos (o kilos si el número es menor que 10, como «24X0.567»). None si no se puede leer."""
    texto = str(nombre or "").replace("\xa0", " ").strip()
    coincidencias = list(_PESO.finditer(texto))
    if not coincidencias:
        m = _SIN_UNIDAD.search(texto)
        if not m:
            return None
        valor = Decimal(m.group(1).replace(",", "."))
        if valor <= 0:
            return None
        return (valor if valor < 10 else valor / 1000).quantize(Decimal("0.0001"))
    numero, unidad = coincidencias[-1].group(1), coincidencias[-1].group(2).upper()
    valor = Decimal(numero.replace(",", "."))
    if valor <= 0:
        return None
    if unidad.startswith(("K", "L")):
        return valor.quantize(Decimal("0.0001"))
    return (valor / 1000).quantize(Decimal("0.0001"))


def factor_desde_nombre(nombre):
    """Unidades por caja leídas del nombre: «25 X 252 GR» → 25; «16X12X25 GR» → 192.
    None si el nombre no lo dice."""
    coincidencia = None
    for coincidencia in _MULTIPLOS.finditer(str(nombre or "")):
        pass
    if coincidencia is None:
        return None
    numeros = [int(n) for n in re.findall(r"\d+", coincidencia.group(1))]
    factor = 1
    for n in numeros:
        factor *= n
    return factor if factor > 0 else None
