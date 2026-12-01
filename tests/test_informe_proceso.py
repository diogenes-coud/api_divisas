"""Pruebas de lo que informa el proceso: errores de acceso, días y conteos."""

import logging
import re
from datetime import date

import mssql_python
import pytest
import requests

from src.app.database import db
from src.app.jobs import load_divisas_job as job
from src.app.services.xe_service import SinTablaXe, XeRow, describir_error
from src.app.utils.informe import encabezado_dias, linea_detalle, linea_dia
from src.app.utils.logger import _FormatoPantalla


def _http_error(codigo: int, motivo: str = "") -> requests.HTTPError:
    respuesta = requests.Response()
    respuesta.status_code = codigo
    respuesta.reason = motivo
    return requests.HTTPError(response=respuesta)


@pytest.mark.parametrize(
    ("exc", "esperado"),
    [
        (_http_error(403, "Forbidden"), "HTTP 403 (¿bloqueo"),
        (_http_error(429), "HTTP 429 (¿bloqueo"),
        (_http_error(503, "Service Unavailable"), "HTTP 503 Service Unavailable"),
        (requests.Timeout("x" * 500), "no respondió a tiempo"),
        (requests.ConnectionError("HTTPSConnectionPool(...) " * 20), "(¿internet?)"),
        (SinTablaXe("la tabla de xe.com vino vacía"), "vino vacía"),
    ],
)
def test_describir_error_es_corto_y_claro(exc, esperado):
    texto = describir_error(exc)
    assert esperado in texto
    assert len(texto) < 80


def test_describir_error_sql_quita_prefijos_y_acorta():
    exc = mssql_python.Error(
        "[Microsoft][ODBC Driver 18 for SQL Server][SQL Server]Login failed for user 'x'. "
        + "detalle " * 50,
        "",
    )
    texto = db.describir_error_sql(exc)
    assert texto.startswith("Login failed") or "Login failed" in texto[:40]
    assert "[Microsoft]" not in texto and len(texto) <= 110
    assert "P2_configurar" in db.pista_conexion(exc)


def test_describir_error_sql_de_red():
    exc = mssql_python.Error(
        "Driver Error: Client unable to establish connection; DDBC Error: TCP Provider: "
        "No se puede establecer una conexión ya que el equipo de destino denegó la conexión.",
        "",
    )
    assert db.describir_error_sql(exc).startswith("No se puede establecer una conexión")
    assert "VPN" in db.pista_conexion(exc)


def _fila(symbol: str, rate: str = "1445.12", name: str | None = None) -> XeRow:
    return XeRow(symbol=symbol, name=name or symbol, units_per_base="0.001", base_per_unit=rate)


def _fetch_falso(monkeypatch, respuestas: dict):
    """respuestas: fecha -> lista de filas o excepción a lanzar."""
    pedidas: list[date] = []

    def fetch(lookup_date, from_currency, url_template, al_redirigir=None):
        pedidas.append(lookup_date)
        r = respuestas.get(lookup_date, SinTablaXe("la página de xe.com no trae la tabla"))
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(job, "fetch_xe_rows", fetch)
    monkeypatch.setattr(job, "sleep", lambda _s: None)
    return pedidas


def test_falla_de_acceso_no_retrocede_dias(monkeypatch, caplog):
    dia = date(2026, 11, 29)
    pedidas = _fetch_falso(monkeypatch, {dia: _http_error(403, "Forbidden")})
    with caplog.at_level(logging.INFO):
        filas, usada, error = job._descargar_dia(dia, "ARS", 3, 0, 30, "u")

    assert filas is None and usada is None
    assert pedidas == [dia, dia, dia]  # 3 intentos del mismo día, ninguno anterior
    assert "HTTP 403" in error and "3 intentos" in error
    avisos = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(avisos) == 2 and all("se reintenta" in a for a in avisos)


def test_sin_tabla_usa_el_dia_anterior(monkeypatch):
    dia = date(2026, 11, 29)
    anterior = date(2026, 11, 28)
    _fetch_falso(monkeypatch, {anterior: [_fila("USD")]})
    filas, usada, error = job._descargar_dia(dia, "ARS", 1, 0, 30, "u")
    assert usada == anterior and len(filas) == 1 and error == ""


def test_sin_tabla_no_reintenta_el_mismo_dia(monkeypatch):
    # Fin de semana: la página responde sin tabla; se pasa al día anterior sin reintentos.
    dia, anterior = date(2026, 11, 29), date(2026, 11, 28)
    pedidas = _fetch_falso(monkeypatch, {anterior: [_fila("USD")]})
    job._descargar_dia(dia, "ARS", 3, 0, 30, "u")
    assert pedidas == [dia, anterior]


def test_sin_tabla_en_ningun_dia(monkeypatch):
    _fetch_falso(monkeypatch, {})
    filas, _usada, error = job._descargar_dia(date(2026, 11, 29), "ARS", 1, 0, 2, "u")
    assert filas is None and "2 días anteriores" in error


class _CursorFalso:
    """Simula el INSERT ... WHERE NOT EXISTS: USD ya está, EUR es nueva, XXX la rechaza.

    Acepta el INSERT de una fila y el de todo el día (lote): un lote con XXX falla
    entero, como en SQL Server. `ejecutados` guarda cada fila insertada con los
    parámetros del INSERT de una fila; `lotes` cuenta los lotes que entraron.
    """

    ejecutados: list[tuple[str, tuple]] = []
    lotes: list[str] = []

    def __init__(self):
        self.rowcount = 0

    def execute(self, sql, params):
        if "FROM (VALUES" in sql:
            fecha, fuente, tipo, moneda, unidad = params[-5:]
            filas = [params[i : i + 4] for i in range(0, len(params) - 5, 4)]
            if any(f[0] == "XXX" for f in filas):
                raise mssql_python.Error("Arithmetic overflow", "")
            _CursorFalso.lotes.append(sql)
            for sim, div, valor, id_ in filas:
                fila = (
                    fecha,
                    fuente,
                    sim,
                    div,
                    valor,
                    valor,
                    valor,
                    id_,
                    tipo,
                    moneda,
                    unidad,
                    sim,
                )
                _CursorFalso.ejecutados.append((sql, fila))
            self.rowcount = sum(1 for f in filas if f[0] != "USD")
            return
        _CursorFalso.ejecutados.append((sql, params))
        simbolo = params[2]
        if simbolo == "XXX":
            raise mssql_python.Error("Arithmetic overflow", "")
        self.rowcount = 0 if simbolo == "USD" else 1

    def close(self):
        pass


class _ConexionFalsa:
    def cursor(self):
        return _CursorFalso()

    def commit(self):
        pass


def test_conteos_del_dia_y_linea_del_log(monkeypatch, caplog):
    dia = date(2026, 11, 29)
    filas = [
        _fila("USD"),
        _fila("EUR"),
        _fila("XXX"),
        XeRow("ARS", "Peso argentino", "1", "1"),
        XeRow("ZZZ", "Sin unidades", "0", "5"),
        _fila("BTC", "abc"),
    ]
    _fetch_falso(monkeypatch, {dia: filas, date(2026, 11, 30): _http_error(403)})
    db.insert_report.clear()

    with caplog.at_level(logging.INFO):
        stats = job.load_divisas_range(
            _ConexionFalsa(),
            dia,
            date(2026, 11, 30),
            retries_per_day=1,
            sleep_between_dates_seconds=0,
        )

    assert (stats.inserted_rows, stats.existing_rows, stats.rejected_rows) == (2, 1, 1)
    assert stats.skipped_rows == 2  # ZZZ (unidades 0) y BTC (cotización no numérica)
    assert stats.failed_dates == (date(2026, 11, 30),)

    mensajes = [r.getMessage() for r in caplog.records]
    assert mensajes[0] == encabezado_dias()
    fila = next(m for m in mensajes if m.startswith("29/11/2026  CON ERRORES"))
    assert fila.split()[3:] == ["6", "2", "1", "2", "1"]  # leídas nuevas existían salt. rech.
    assert any(m.startswith("30/11/2026  FALLÓ        xe.com respondió HTTP 403") for m in mensajes)
    # La moneda base se guarda (vale 1): redundante, pero completa el día.
    assert any(p[2] == "ARS" and p[6] == "1" for _s, p in _CursorFalso.ejecutados)
    assert all(len(m) < 90 for m in mensajes)

    # Mismas columnas que DivisasBlue: tipo, moneda de referencia, unidad y código ISO.
    sql, params = next(e for e in _CursorFalso.ejecutados if e[1][2] == "EUR")
    assert sql.count("?") == len(params)  # el lote falló (XXX): se insertó fila por fila
    assert params[8:12] == ("REFERENCIAL", "ARS", 1, "EUR")


def test_columnas_alineadas_bajo_el_encabezado():
    encabezado = encabezado_dias()
    filas = [
        linea_dia(date(2026, 11, 28), 186, 0, 185, 1, 0),
        linea_dia(date(2026, 11, 29), 99999, 99999, 99999, 99999, 99999),
        linea_dia(date(2026, 11, 30), 5, 1, 1, 2, 1),
    ]
    assert all(len(f) == len(encabezado) for f in filas)
    assert len(encabezado) < 90
    # Cada número termina justo donde termina su título (alineado a la derecha).
    finales = [m.end() for m in re.finditer(r"\S+", encabezado)]
    for f in filas:
        assert all(f[fin - 1].isdigit() for fin in finales[-5:])
    assert filas[0].startswith("28/11/2026  OK          ")
    assert filas[2].startswith("30/11/2026  CON ERRORES ")


def test_detalle_largo_se_recorta():
    linea = linea_detalle(date(2026, 11, 29), "FALLÓ", "x" * 200)
    assert linea.endswith("…") and len(linea) < 90


def test_pantalla_info_deja_lugar_para_la_marca():
    info = logging.LogRecord("x", logging.INFO, "", 0, "mensaje", None, None)
    aviso = logging.LogRecord("x", logging.WARNING, "", 0, "mensaje", None, None)
    texto_info = _FormatoPantalla().format(info)
    texto_aviso = _FormatoPantalla().format(aviso)
    assert texto_info[8:] == "  " + " " * 7 + "mensaje"  # HH:MM:SS + 2 + 7 espacios
    assert texto_aviso[8:] == "  AVISO  mensaje"
    assert texto_info.index("mensaje") == texto_aviso.index("mensaje")


def test_pantalla_corta_sin_traceback():
    try:
        raise ValueError("falla de prueba")
    except ValueError:
        import sys

        registro = logging.LogRecord(
            "x", logging.ERROR, "", 0, "Error general", None, sys.exc_info()
        )
    texto = _FormatoPantalla().format(registro)
    assert "ERROR  Error general" in texto
    assert "Traceback" not in texto and texto.endswith("  (ver log)")


def test_dias_faltantes_de_corridas_anteriores():
    # Corrida del 10 al 12 en la que falló el 11: la última fecha es el 12.
    cargadas = {date(2026, 11, 9), date(2026, 11, 10), date(2026, 11, 12)}
    assert db.calcular_faltantes(cargadas, date(2026, 11, 9), date(2026, 11, 12)) == [
        date(2026, 11, 11)
    ]
    assert db.calcular_faltantes(cargadas, date(2026, 11, 9), date(2026, 11, 10)) == []


def test_el_hueco_se_carga_junto_con_el_rango(monkeypatch):
    hueco, dia = date(2026, 11, 11), date(2026, 11, 13)
    pedidas = _fetch_falso(monkeypatch, {hueco: [_fila("EUR")], dia: [_fila("EUR")]})
    stats = job.load_divisas_range(
        _ConexionFalsa(),
        dia,
        dia,
        retries_per_day=1,
        sleep_between_dates_seconds=0,
        fallback_previous_days=0,
        dias_extra=[hueco],
    )
    assert pedidas == [hueco, dia]  # primero el hueco, en orden de fecha
    assert stats.processed_days == 2 and stats.inserted_rows == 2


def test_solo_huecos_sin_dias_nuevos(monkeypatch):
    # Base al día (rango vacío: desde > hasta) pero con un hueco atrás.
    hueco = date(2026, 11, 11)
    pedidas = _fetch_falso(monkeypatch, {hueco: [_fila("EUR")]})
    stats = job.load_divisas_range(
        _ConexionFalsa(),
        date(2026, 11, 30),
        date(2026, 11, 29),
        retries_per_day=1,
        sleep_between_dates_seconds=0,
        dias_extra=[hueco],
    )
    assert pedidas == [hueco] and stats.processed_days == 1


def test_la_moneda_base_mantiene_su_serie_en_la_maestra(monkeypatch):
    from src.app.database.maestro import MaestroDivisas, Serie

    dia = date(2026, 11, 30)
    ars = Serie("ARS", "Peso argentino", date(2001, 11, 16), None, date(2026, 11, 29), id=311)
    eur = Serie("EUR", "EUR", date(2000, 1, 1), None, date(2026, 11, 29), id=2)
    maestro = MaestroDivisas(series={"ARS": ars, "EUR": eur})
    filas = [_fila("EUR"), XeRow("ARS", "Peso argentino", "1", "1")]
    _fetch_falso(monkeypatch, {dia: filas})
    _CursorFalso.ejecutados.clear()
    stats = job.load_divisas_range(
        _ConexionFalsa(),
        dia,
        dia,
        retries_per_day=1,
        sleep_between_dates_seconds=0,
        maestro=maestro,
    )
    assert maestro.series["ARS"].ultima_fecha == dia  # no se dará de baja
    assert stats.skipped_rows == 0  # ARS se guarda en Divisas con valor 1
    assert any(p[2] == "ARS" for _s, p in _CursorFalso.ejecutados)


def test_divisas_usd_guarda_ars_y_usd(monkeypatch):
    dia = date(2026, 11, 30)
    bases: list[str] = []

    def fetch(lookup_date, from_currency, url_template, al_redirigir=None):
        bases.append(from_currency)
        return [
            XeRow("USD", "Dólar estadounidense", "1", "1"),
            XeRow("ARS", "Peso argentino", "1604.8", "0.000623"),
            _fila("EUR", "1.093"),
        ]

    monkeypatch.setattr(job, "fetch_xe_rows", fetch)
    _CursorFalso.ejecutados.clear()
    _CursorFalso.lotes.clear()
    stats = job.load_divisas_range(
        _ConexionFalsa(),
        dia,
        dia,
        from_currency="ARS",  # se ignora: DivisasUSD siempre consulta con base USD
        retries_per_day=1,
        sleep_between_dates_seconds=0,
        destino=job.DIVISAS_USD,
    )
    assert bases == ["USD"]
    assert len(_CursorFalso.lotes) == 1  # todo el día en un solo INSERT
    # El cursor falso da USD como existente: ARS y EUR nuevas, ninguna salteada.
    assert (stats.inserted_rows, stats.existing_rows, stats.skipped_rows) == (2, 1, 0)
    insertadas = {p[2]: (sql, p) for sql, p in _CursorFalso.ejecutados}
    assert set(insertadas) == {"ARS", "EUR", "USD"}
    assert insertadas["USD"][1][6] == "1"  # la moneda base, como la publica xe.com
    sql, params = insertadas["ARS"]
    assert "[DivisasUSD]" in sql and "[Divisas]" not in sql
    assert params[9] == "USD" and params[11] == "ARS"


def test_insert_sql_solo_tablas_conocidas():
    assert "[Divisas]" in job.insert_sql(job.DIVISAS)
    assert "[DivisasUSD]" in job.insert_sql(job.DIVISAS_USD)
    with pytest.raises(KeyError):
        job.insert_sql(job.Destino("Otra; DROP TABLE x", "USD"))


def test_lote_respeta_el_limite_de_parametros():
    sql = job.insert_lote_sql(job.DIVISAS, job.FILAS_POR_LOTE)
    assert sql.count("?") == 4 * job.FILAS_POR_LOTE + 5 <= 2100
