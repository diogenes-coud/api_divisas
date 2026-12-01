"""Pruebas de la lectura de config.txt (fechas, XE_URL y servidores SQL)."""

from datetime import date

import pytest

from src.app.config.env import _parse_sqlserver_candidates
from src.app.config.loader import load_runtime_config
from src.app.services.xe_service import DEFAULT_XE_URL


def _config(tmp_path, texto: str):
    ruta = tmp_path / "config.txt"
    ruta.write_text(texto, encoding="utf-8")
    return ruta


def test_valores_por_defecto(tmp_path):
    cfg = load_runtime_config(_config(tmp_path, "# vacío\n"))
    assert cfg.usar_fecha_inicial_base_datos and cfg.usar_fecha_final_ayer
    assert cfg.fecha_inicial is None and cfg.fecha_final is None
    assert cfg.reintentos == 3 and cfg.xe_url == DEFAULT_XE_URL
    assert cfg.revisar_huecos_dias == 60


def test_revisar_huecos_configurable(tmp_path):
    cfg = load_runtime_config(_config(tmp_path, "REVISAR_HUECOS_DIAS=0\n"))
    assert cfg.revisar_huecos_dias == 0


def test_fechas_en_los_dos_formatos(tmp_path):
    cfg = load_runtime_config(
        _config(tmp_path, "FECHA_INICIAL=01/11/2026\nFECHA_FINAL=2026-11-10\n")
    )
    assert cfg.fecha_inicial == date(2026, 11, 1)
    assert cfg.fecha_final == date(2026, 11, 10)


def test_xe_url_con_marcadores(tmp_path):
    url = "https://www.xe.com/currencytables/?from={base}&date={fecha}"
    cfg = load_runtime_config(_config(tmp_path, f'XE_URL="{url}"\n'))
    assert cfg.xe_url == url


def test_xe_url_sin_marcadores_es_error(tmp_path):
    with pytest.raises(ValueError, match="fecha"):
        load_runtime_config(_config(tmp_path, "XE_URL=https://www.xe.com/?from={base}\n"))


@pytest.mark.parametrize(
    "linea",
    [
        "FROM_CURRENCY=EUR",
        "REINTENTOS=muchos",
        "FECHA_INICIAL=31-12-2026",
        "REVISAR_HUECOS_DIAS=-1",
        "REVISAR_HUECOS_DIAS=x",
    ],
)
def test_valores_invalidos(tmp_path, linea):
    with pytest.raises(ValueError):
        load_runtime_config(_config(tmp_path, linea + "\n"))


def test_servidores_primero_sin_vpn(tmp_path):
    ruta = _config(
        tmp_path,
        'sqlserver: "CCODB-BI.ond.com.ar", true\n'
        "# sqlserver: comentado, false\n"
        'sqlserver: "159.138.115.230", false\n',
    )
    assert _parse_sqlserver_candidates(ruta) == [
        ("159.138.115.230", False),
        ("CCODB-BI.ond.com.ar", True),
    ]
