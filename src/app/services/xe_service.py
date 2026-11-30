from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, getcontext

import requests
from bs4 import BeautifulSoup

getcontext().prec = 40

# Plantilla de URL de la tabla diaria de XE. Se puede reemplazar con XE_URL
# en config.txt. Marcadores: {base} (ARS/USD) y {fecha} (yyyy-mm-dd).
DEFAULT_XE_URL = "https://www.xe.com/es/currencytables/?from={base}&date={fecha}#table-section"


class SinTablaXe(ValueError):
    """xe.com respondió, pero la página no trae cotizaciones para esa fecha.

    Pasa en feriados o fines de semana: ahí se prueba con el día anterior.
    No es un problema de acceso.
    """


def describir_error(exc: Exception) -> str:
    """Frase corta y entendible para un error al leer xe.com."""
    if isinstance(exc, SinTablaXe):
        return str(exc)
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        codigo = exc.response.status_code
        if codigo in (401, 403, 429):
            return f"xe.com respondió HTTP {codigo} (¿bloqueo?)"
        return f"xe.com respondió HTTP {codigo} {exc.response.reason or ''}".rstrip()
    if isinstance(exc, requests.Timeout):
        return "xe.com no respondió a tiempo"
    if isinstance(exc, requests.ConnectionError):
        return "no se pudo conectar con xe.com (¿internet?)"
    if isinstance(exc, requests.RequestException):
        return f"error al leer xe.com: {type(exc).__name__}"
    texto = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
    return texto[:120]


def es_falla_de_acceso(exc: Exception) -> bool:
    """True si no se pudo leer xe.com (red, HTTP); False si solo faltan datos."""
    return not isinstance(exc, SinTablaXe)


@dataclass(frozen=True)
class XeRow:
    symbol: str
    name: str
    units_per_base: str
    base_per_unit: str


def _clean_text(value: str) -> str:
    return value.replace("\xa0", " ").strip()


# Apóstrofos que xe.com usa según la época: ' ’ ‘ ʼ ʻ ´ `. Siempre se guardan
# como "_" (criterio histórico de la tabla), así el nombre de la divisa no
# cambia y no se parte su serie (pasó con TOP "Pa’anga" en abril de 2026).
_APOSTROFOS = str.maketrans({c: "_" for c in "'’‘ʼʻ´`"})


def _normalizar_nombre(value: str) -> str:
    return _clean_text(value).translate(_APOSTROFOS)


def _decimal_to_plain(raw: str) -> str:
    value = _clean_text(raw).replace(",", "")
    if value in {"", "Infinity"}:
        return value

    try:
        as_decimal = Decimal(value)
    except InvalidOperation:
        return value

    plain = format(as_decimal, "f")
    if "." in plain:
        plain = plain.rstrip("0").rstrip(".")
    return plain if plain else "0"


def normalize_rate(raw: str) -> str:
    plain = _decimal_to_plain(raw)
    return plain[:27] if len(plain) > 27 else plain


def fetch_xe_rows(
    target_date: date,
    from_currency: str = "ARS",
    timeout: int = 30,
    url_template: str = DEFAULT_XE_URL,
    al_redirigir: Callable[[str], None] | None = None,
) -> list[XeRow]:
    """Tabla de xe.com del día. al_redirigir(url_final) se llama si xe.com redirige
    de forma permanente (301/308): la dirección cambió y conviene actualizar XE_URL.
    """
    date_str = target_date.strftime("%Y-%m-%d")
    base = from_currency.upper()
    url = url_template.replace("{base}", base).replace("{fecha}", date_str)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    }

    response = requests.get(url, headers=headers, timeout=timeout)
    response.raise_for_status()
    historial = getattr(response, "history", None) or []
    if al_redirigir and any(r.status_code in (301, 308) for r in historial):
        al_redirigir(response.url)

    soup = BeautifulSoup(response.text, "html.parser")
    table = soup.find("table")
    if table is None:
        raise SinTablaXe("la página de xe.com no trae la tabla")

    rows: list[XeRow] = []
    body_rows = table.find_all("tr")
    for tr in body_rows:
        cols = tr.find_all("td")
        if not cols:
            continue

        row_header = tr.find("th")
        if len(cols) >= 4:
            symbol = _clean_text(cols[0].get_text(" ", strip=True))
            name = _normalizar_nombre(cols[1].get_text(" ", strip=True))
            units = _clean_text(cols[2].get_text(" ", strip=True))
            inverse = _clean_text(cols[3].get_text(" ", strip=True))
        elif len(cols) >= 3 and row_header is not None:
            symbol = _clean_text(row_header.get_text(" ", strip=True))
            name = _normalizar_nombre(cols[0].get_text(" ", strip=True))
            units = _clean_text(cols[1].get_text(" ", strip=True))
            inverse = _clean_text(cols[2].get_text(" ", strip=True))
        else:
            continue

        rows.append(XeRow(symbol=symbol, name=name, units_per_base=units, base_per_unit=inverse))

    if not rows:
        raise SinTablaXe("la tabla de xe.com vino vacía")
    return rows
