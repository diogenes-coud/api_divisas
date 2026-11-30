"""Pruebas del parseo de la tabla de XE y de la conversión de cotizaciones.

No se conectan a internet: fetch_xe_rows recibe una respuesta falsa.
"""

from datetime import date

import pytest

from src.app.services import xe_service
from src.app.services.xe_service import fetch_xe_rows, normalize_rate


@pytest.mark.parametrize(
    ("crudo", "esperado"),
    [
        ("1,234.5600", "1234.56"),  # separador de miles y ceros finales
        ("1.2E-7", "0.00000012"),  # notación científica a decimal
        ("5e+3", "5000"),
        ("0.00000", "0"),
        ("\xa012.5\xa0", "12.5"),  # espacio duro de la página
        ("Infinity", "Infinity"),
        ("", ""),
        ("abc", "abc"),  # no se convierte: lo rechaza la validación del job
    ],
)
def test_normalize_rate(crudo, esperado):
    assert normalize_rate(crudo) == esperado


def test_normalize_rate_recorta_a_27_caracteres():
    assert len(normalize_rate("1.2345678901234567890123456789012345")) == 27


class _RespuestaFalsa:
    def __init__(self, html: str):
        self.text = html

    def raise_for_status(self):
        pass


def _con_html(monkeypatch, html: str) -> list[str]:
    urls: list[str] = []

    def get_falso(url, headers, timeout):
        urls.append(url)
        return _RespuestaFalsa(html)

    monkeypatch.setattr(xe_service.requests, "get", get_falso)
    return urls


def test_fetch_xe_rows_formato_con_th(monkeypatch):
    html = """
    <table>
      <tr><th>Moneda</th><th>Nombre</th><th>Unidades</th><th>Inversa</th></tr>
      <tr><th>USD</th><td>Dólar estadounidense</td><td>0.00069</td><td>1,445.12</td></tr>
      <tr><th>CNY</th><td>Yuan d'China</td><td>0.0049</td><td>203.7</td></tr>
    </table>
    """
    urls = _con_html(monkeypatch, html)
    filas = fetch_xe_rows(date(2026, 11, 29), "ars", url_template="https://x/?b={base}&d={fecha}")

    assert urls == ["https://x/?b=ARS&d=2026-11-29"]
    assert [(f.symbol, f.name, f.base_per_unit) for f in filas] == [
        ("USD", "Dólar estadounidense", "1,445.12"),
        ("CNY", "Yuan d_China", "203.7"),  # el apóstrofo se reemplaza por "_"
    ]


def test_fetch_xe_rows_formato_con_cuatro_td(monkeypatch):
    html = "<table><tr><td>EUR</td><td>Euro</td><td>0.0006</td><td>1666.6</td></tr></table>"
    _con_html(monkeypatch, html)
    filas = fetch_xe_rows(date(2000, 1, 3), "USD")
    assert filas[0].symbol == "EUR" and filas[0].units_per_base == "0.0006"


@pytest.mark.parametrize("html", ["<p>sin tabla</p>", "<table><tr><th>x</th></tr></table>"])
def test_fetch_xe_rows_sin_datos_lanza_value_error(monkeypatch, html):
    # ValueError es lo que el job reintenta y, si persiste, cuenta como día fallido.
    _con_html(monkeypatch, html)
    with pytest.raises(ValueError):
        fetch_xe_rows(date(2026, 11, 29))


@pytest.mark.parametrize("apostrofo", ["'", "’", "‘", "ʼ", "ʻ", "´", "`"])
def test_cualquier_apostrofo_se_guarda_como_guion_bajo(monkeypatch, apostrofo):
    # xe.com escribió "Pa’anga" (U+2019) en abril de 2026 y partió la serie de TOP.
    fila = f"<td>TOP</td><td>Pa{apostrofo}anga tonganés</td><td>1</td><td>579.1</td>"
    html = f"<table><tr>{fila}</tr></table>"
    _con_html(monkeypatch, html)
    assert fetch_xe_rows(date(2026, 4, 25))[0].name == "Pa_anga tonganés"
