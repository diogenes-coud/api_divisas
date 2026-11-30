"""Pruebas de las reglas del job que no necesitan base de datos."""

from datetime import date

import pytest

from src.app.jobs.load_divisas_job import _motivo_dato_invalido, _resolve_base_currency


@pytest.mark.parametrize(
    ("fecha", "esperada"),
    [
        (date(2001, 11, 15), "USD"),  # antes del 16/11/2001 la base es USD
        (date(2001, 11, 16), "ARS"),
        (date(2026, 11, 29), "ARS"),
    ],
)
def test_base_segun_fecha(fecha, esperada):
    assert _resolve_base_currency(fecha) == esperada


def test_base_forzada():
    assert _resolve_base_currency(date(2026, 11, 29), "usd") == "USD"


@pytest.mark.parametrize(
    "rate",
    ["0.00104", "1445.12", "0.00000012", "123456789012.5", "0"],
)
def test_cotizacion_valida(rate):
    assert _motivo_dato_invalido("USD", "Dólar", rate) is None


@pytest.mark.parametrize(
    ("symbol", "name", "rate", "motivo"),
    [
        ("USD", "Dólar", "abc", "no numérica"),
        ("USD", "Dólar", "NaN", "no numérica"),
        ("USD", "Dólar", "1234567890123", "fuera de rango"),  # 13 dígitos enteros
        ("ABCDEFGHIJK", "Dólar", "1", "Simbolo"),  # 11 caracteres
        ("", "Dólar", "1", "Simbolo"),
        ("USD", "x" * 51, "1", "Divisa"),
        ("USD", "", "1", "Divisa"),
    ],
)
def test_cotizacion_invalida(symbol, name, rate, motivo):
    resultado = _motivo_dato_invalido(symbol, name, rate)
    assert resultado is not None and motivo in resultado


def test_limites_exactos_son_validos():
    assert _motivo_dato_invalido("X" * 10, "y" * 50, "999999999999.99") is None
