"""Pruebas de los avisos al celular (sin internet: app_notification se simula)."""

from __future__ import annotations

import argparse
import logging
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

import main
from src.app.config.loader import load_runtime_config
from src.app.utils import avisos
from src.app.utils.avisos import (
    AvisoError,
    InformeAviso,
    armar_mensaje,
    enviar_aviso,
    es_hora_de_avisar,
)


def _config(tmp_path, texto: str):
    ruta = tmp_path / "config.txt"
    ruta.write_text(texto, encoding="utf-8")
    return ruta


# ---------- config.txt: AVISO_HORAS, AVISO_CANALES y APP_NOTIFICATION ----------


def test_aviso_horas_por_defecto(tmp_path):
    assert load_runtime_config(_config(tmp_path, "")).aviso_horas == {6, 23}


def test_aviso_horas_configuradas_y_desactivadas(tmp_path):
    assert load_runtime_config(_config(tmp_path, "AVISO_HORAS= 5, 22\n")).aviso_horas == {5, 22}
    assert load_runtime_config(_config(tmp_path, "AVISO_HORAS=no\n")).aviso_horas == frozenset()
    assert load_runtime_config(_config(tmp_path, "AVISO_HORAS=\n")).aviso_horas == frozenset()


@pytest.mark.parametrize("valor", ["24", "-1", "6,x", "seis"])
def test_aviso_horas_invalidas(tmp_path, valor):
    with pytest.raises(ValueError, match="AVISO_HORAS"):
        load_runtime_config(_config(tmp_path, f"AVISO_HORAS={valor}\n"))


def test_app_notification_por_defecto_es_la_carpeta_hermana(tmp_path):
    proyecto = tmp_path / "api_divisas"
    proyecto.mkdir()
    cfg = load_runtime_config(_config(proyecto, ""))
    assert cfg.app_notification == (tmp_path / "app_notification").resolve()


def test_app_notification_configurada(tmp_path):
    absoluta = tmp_path / "otra" / "app_notification"
    cfg = load_runtime_config(_config(tmp_path, f"APP_NOTIFICATION={absoluta}\n"))
    assert cfg.app_notification == absoluta


def test_aviso_canales_por_defecto_telegram_y_whatsapp(tmp_path):
    assert load_runtime_config(_config(tmp_path, "")).aviso_canales == ("Telegram", "WhatsApp")


def test_aviso_canales_configurados(tmp_path):
    cfg = load_runtime_config(_config(tmp_path, "AVISO_CANALES= whatsapp , Telegram,WhatsApp\n"))
    assert cfg.aviso_canales == ("WhatsApp", "Telegram")


def test_aviso_canal_email(tmp_path):
    cfg = load_runtime_config(_config(tmp_path, "AVISO_CANALES=Telegram,email\n"))
    assert cfg.aviso_canales == ("Telegram", "Email")


@pytest.mark.parametrize("valor", ["", "Correo", "Telegram,SMS"])
def test_aviso_canales_invalidos(tmp_path, valor):
    with pytest.raises(ValueError, match="AVISO_CANALES"):
        load_runtime_config(_config(tmp_path, f"AVISO_CANALES={valor}\n"))


def test_es_hora_de_avisar():
    horas = frozenset({6, 23})
    assert es_hora_de_avisar(datetime(2026, 12, 5, 23, 3, 4), horas)
    assert es_hora_de_avisar(datetime(2026, 12, 5, 6, 30), horas)
    assert not es_hora_de_avisar(datetime(2026, 12, 5, 22, 59), horas)
    assert not es_hora_de_avisar(datetime(2026, 12, 5, 23, 0), frozenset())


# ---------- mensaje ----------

AHORA = datetime(2026, 12, 5, 23, 3)


def test_mensaje_con_dias_fallidos():
    informe = InformeAviso(
        problemas=[
            "Divisas 04/12/2026: xe.com respondió HTTP 403 (¿bloqueo?), tras 3 intentos",
            "Divisas 04/12/2026: xe.com respondió HTTP 403 (¿bloqueo?), tras 3 intentos",
        ]
    )
    texto = armar_mensaje(1, informe, AHORA, equipo="PC-PRUEBA")
    assert texto.startswith("⚠️ Necesita revisión (PC-PRUEBA, 05/12/2026 23:03)")
    assert "sigue con errores" in texto
    assert texto.count("Divisas 04/12/2026") == 1  # sin repetidos
    assert "logs\\divisas.log" in texto


def test_mensaje_error_general_sin_detalle():
    texto = armar_mensaje(2, InformeAviso(), AHORA, equipo="PC")
    assert "error general" in texto
    assert "sin detalle (ver log)" in texto


def test_mensaje_largo_se_recorta():
    informe = InformeAviso(problemas=[f"día {i}: " + "x" * 400 for i in range(30)])
    texto = armar_mensaje(1, informe, AHORA, equipo="PC")
    assert len(texto) <= avisos.LARGO_MAXIMO
    assert "… y 20 más" in texto or texto.endswith("…")


# ---------- envío con app_notification ----------


@pytest.fixture
def app_notification(tmp_path):
    carpeta = tmp_path / "app_notification"
    carpeta.mkdir()
    (carpeta / "notificar.ps1").write_text("# falso", encoding="utf-8")
    return carpeta


def _simular(monkeypatch, codigo: int, llamadas: list, salida: str = "", errores: str = ""):
    codificacion = avisos.codecs.lookup("oem").name

    def _run(cmd, **kwargs):
        ruta = Path(cmd[cmd.index("-Path") + 1])
        llamadas.append((cmd, ruta.read_text(encoding="utf-8"), kwargs))
        return subprocess.CompletedProcess(
            cmd, codigo, salida.encode(codificacion), errores.encode(codificacion)
        )

    monkeypatch.setattr(subprocess, "run", _run)


def test_envio_ok_pasa_el_texto_por_archivo_utf8(monkeypatch, app_notification):
    llamadas: list = []
    _simular(monkeypatch, 0, llamadas)
    enviar_aviso(app_notification, "línea 1\nñandú ⚠️")

    cmd, texto, kwargs = llamadas[0]
    assert cmd[cmd.index("-File") + 1] == str(app_notification / "notificar.ps1")
    assert cmd[cmd.index("-Source") + 1] == "api_divisas"
    assert texto == "línea 1\nñandú ⚠️"
    assert cmd[cmd.index("-Channel") + 1] == "Telegram"
    assert kwargs["timeout"] > 0
    # El archivo temporal se borra.
    assert not Path(cmd[cmd.index("-Path") + 1]).exists()


def test_envio_por_los_dos_canales(monkeypatch, app_notification):
    llamadas: list = []
    salida = "Telegram: mensaje enviado.\r\nWhatsApp: mensaje enviado.\r\n"
    _simular(monkeypatch, 0, llamadas, salida=salida)
    enviados = enviar_aviso(app_notification, "hola", ("Telegram", "WhatsApp"))

    cmd = llamadas[0][0]
    # Un solo texto con coma: powershell -File no arma listas y app_notification lo separa.
    assert cmd[cmd.index("-Channel") + 1] == "Telegram,WhatsApp"
    assert enviados == ["Telegram", "WhatsApp"]
    # WhatsApp Web puede tardar minutos: no cortarlo antes que app_notification.
    assert llamadas[0][2]["timeout"] >= 330


def test_envio_parcial_dice_que_salio_y_que_fallo(monkeypatch, app_notification):
    errores = "ERROR: WhatsApp: la sesión venció: ejecutar P4_vincular_whatsapp_web.bat\r\n"
    _simular(monkeypatch, 1, [], salida="Telegram: mensaje enviado.\r\n", errores=errores)
    with pytest.raises(AvisoError) as exc:
        enviar_aviso(app_notification, "hola", ("Telegram", "WhatsApp"))
    assert str(exc.value) == (
        "enviado solo por Telegram; "
        "WhatsApp: la sesión venció: ejecutar P4_vincular_whatsapp_web.bat"
    )


@pytest.mark.parametrize(
    ("codigo", "motivo"), [(1, "sin configurar"), (2, "no se pudo enviar"), (5, "salió con 5")]
)
def test_envio_fallido_explica_el_motivo(monkeypatch, app_notification, codigo, motivo):
    _simular(monkeypatch, codigo, [])
    with pytest.raises(AvisoError, match=motivo):
        enviar_aviso(app_notification, "hola")


def test_sin_app_notification(tmp_path):
    with pytest.raises(AvisoError, match="no se encontró app_notification"):
        enviar_aviso(tmp_path / "no_existe", "hola")


def test_powershell_que_no_responde(monkeypatch, app_notification):
    def _run(cmd, **_kwargs):
        raise subprocess.TimeoutExpired(cmd, 60)

    monkeypatch.setattr(subprocess, "run", _run)
    with pytest.raises(AvisoError, match="TimeoutExpired"):
        enviar_aviso(app_notification, "hola")


def test_falla_de_envio_queda_en_el_log(tmp_path, caplog):
    cfg = load_runtime_config(_config(tmp_path, f"APP_NOTIFICATION={tmp_path / 'no'}\n"))
    with caplog.at_level(logging.INFO):
        assert main._avisar(cfg, logging.getLogger("prueba"), "hola") is False
    assert "Aviso al celular con problemas" in caplog.text


def test_envio_ok_queda_en_el_log_con_los_canales(monkeypatch, tmp_path, app_notification, caplog):
    salida = "Telegram: mensaje enviado.\r\nWhatsApp: mensaje enviado.\r\n"
    _simular(monkeypatch, 0, [], salida=salida)
    cfg = load_runtime_config(_config(tmp_path, f"APP_NOTIFICATION={app_notification}\n"))
    with caplog.at_level(logging.INFO):
        assert main._avisar(cfg, logging.getLogger("prueba"), "hola") is True
    assert "Aviso enviado al celular por Telegram, WhatsApp" in caplog.text


# ---------- cuándo avisa main() ----------


class _Reloj(datetime):
    hora = 23

    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 5, cls.hora, 3, 0)


def _preparar_main(monkeypatch, tmp_path, saltar_si_ok: bool, cargar, enviados: list[str]):
    args = argparse.Namespace(
        config=str(_config(tmp_path, "")), probar_aviso=False, saltar_si_ok=saltar_si_ok
    )
    monkeypatch.setattr(main, "parse_args", lambda: args)
    monkeypatch.setattr(main, "setup_logging", lambda _base: logging.getLogger("prueba"))
    monkeypatch.setattr(main, "datetime", _Reloj)
    monkeypatch.setattr(main, "_cargar", cargar)
    monkeypatch.setattr(main, "_avisar", lambda _c, _l, texto: enviados.append(texto) or True)


@pytest.mark.parametrize(
    ("saltar_si_ok", "hora", "codigo", "avisa"),
    [
        (True, 23, 1, True),
        (True, 6, 2, True),
        (True, 23, 0, False),  # salió bien: no hay nada que avisar
        (True, 22, 1, False),  # no es el último intento de la franja
        (False, 23, 1, False),  # carga manual (P3)
    ],
)
def test_main_avisa_solo_en_el_ultimo_intento(
    monkeypatch, tmp_path, saltar_si_ok, hora, codigo, avisa
):
    enviados: list[str] = []

    def _cargar(_args, _base, _cfg, _logger, informe):
        informe.problemas.append("Divisas 04/12/2026: xe.com respondió HTTP 403")
        return codigo

    monkeypatch.setattr(_Reloj, "hora", hora)
    _preparar_main(monkeypatch, tmp_path, saltar_si_ok, _cargar, enviados)

    assert main.main() == codigo
    assert bool(enviados) is avisa
    if avisa:
        assert "Divisas 04/12/2026: xe.com respondió HTTP 403" in enviados[0]


def test_main_error_general_avisa_y_relanza(monkeypatch, tmp_path):
    enviados: list[str] = []

    def _cargar(*_a):
        raise RuntimeError("se cortó todo")

    _preparar_main(monkeypatch, tmp_path, True, _cargar, enviados)

    with pytest.raises(RuntimeError):
        main.main()
    assert "Error general: se cortó todo" in enviados[0]
    assert "error general" in enviados[0]
