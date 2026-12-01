"""Reglas de la maestra de divisas (DivisasMaster) y sus eventos (DivisasEvent)."""

from datetime import date, timedelta

import pytest

from src.app.database.maestro import (
    DETALLE_URL_REDIRECCION,
    MaestroDivisas,
    Serie,
    base_url,
)

HOY = date(2026, 11, 29)


def _maestro(*series: Serie) -> MaestroDivisas:
    return MaestroDivisas(series={s.simbolo: s for s in series})


def _serie(simbolo="USD", divisa="Dólar", desde=date(2000, 1, 1), hasta=None, ultima=HOY, id=1):
    return Serie(simbolo, divisa, desde, hasta, ultima, id=id)


def _tipos(m: MaestroDivisas) -> list[str]:
    return [e.tipo for e in m.pendientes]


def test_divisa_nueva_es_alta():
    m = _maestro()
    assert m.nombre_para("XCG", "Florín caribeño", HOY) == "Florín caribeño"
    assert _tipos(m) == ["ALTA"]
    assert m.series["XCG"].fecha_desde == HOY and m.series["XCG"].id is None


def test_mismo_nombre_no_genera_eventos():
    m = _maestro(_serie(ultima=HOY - timedelta(days=1)))
    assert m.nombre_para("USD", "Dólar", HOY) == "Dólar"
    assert m.pendientes == [] and m.series["USD"].ultima_fecha == HOY


def test_cambio_de_nombre_con_el_dia_mas_reciente():
    m = _maestro(_serie(ultima=HOY - timedelta(days=1)))
    assert m.nombre_para("USD", "Dólar estadounidense", HOY) == "Dólar estadounidense"
    ev = m.pendientes[0]
    assert (ev.tipo, ev.anterior, ev.nuevo) == ("CAMBIO_NOMBRE", "Dólar", "Dólar estadounidense")


def test_fecha_vieja_no_cambia_el_nombre():
    # Al recargar 2019, xe.com muestra hoy otro nombre (pasó con CNH): se usa el vigente.
    m = _maestro(_serie(simbolo="CNH", divisa="Yuan renminbi chino offshore"))
    nombre = m.nombre_para("CNH", "Chinese Yuan Renminbi Offshore", date(2019, 4, 1))
    assert nombre == "Yuan renminbi chino offshore" and m.pendientes == []


def test_baja_despues_de_30_dias():
    m = _maestro(
        _serie("USD", ultima=HOY),
        _serie("RUB", "Rublo", ultima=HOY - timedelta(days=31), id=2),
        _serie("EUR", "Euro", ultima=HOY - timedelta(days=30), id=3),
    )
    m.cerrar_bajas()
    assert [(e.tipo, e.simbolo) for e in m.pendientes] == [("BAJA", "RUB")]
    assert m.series["RUB"].fecha_hasta == HOY - timedelta(days=31)
    assert m.series["EUR"].fecha_hasta is None


def test_sin_cargas_nuevas_no_hay_bajas_falsas():
    # Si xe.com no respondió en semanas, ninguna divisa avanza: no se da de baja a todas.
    vieja = HOY - timedelta(days=60)
    m = _maestro(_serie("USD", ultima=vieja), _serie("EUR", "Euro", ultima=vieja, id=2))
    m.cerrar_bajas()
    assert m.pendientes == []


def test_reaparece_despues_de_una_baja():
    m = _maestro(_serie("LTC", "Litecoin", hasta=date(2026, 5, 14), ultima=date(2026, 5, 14)))
    m.nombre_para("LTC", "Litecoin", HOY)
    assert _tipos(m) == ["REAPARECE"] and m.series["LTC"].fecha_hasta is None


def test_url_de_config_inicial_y_cambio():
    m = _maestro()
    m.revisar_url_config(HOY, "https://xe/a?{base}{fecha}")
    m.revisar_url_config(HOY, "https://xe/a?{base}{fecha}")  # igual: nada
    m.revisar_url_config(HOY, "https://xe/b?{base}{fecha}")
    assert [(e.anterior, e.nuevo) for e in m.pendientes] == [
        (None, "https://xe/a?{base}{fecha}"),
        ("https://xe/a?{base}{fecha}", "https://xe/b?{base}{fecha}"),
    ]
    assert m.pendientes[0].detalle.endswith("(inicial)")


def test_redireccion_se_registra_una_vez_por_direccion():
    m = _maestro()
    m.notar_redireccion(HOY, "https://www.xe.com/currencytables/?from=ARS&date=2026-11-29")
    m.notar_redireccion(HOY, "https://www.xe.com/currencytables/?from=ARS&date=2026-11-30")
    assert len(m.pendientes) == 1
    assert m.pendientes[0].nuevo == "https://www.xe.com/currencytables/"
    assert m.pendientes[0].detalle == DETALLE_URL_REDIRECCION


def test_base_url_sin_parametros():
    assert base_url("https://x.com/es/t/?a=1#s") == "https://x.com/es/t/"


class _CursorFalso:
    def __init__(self):
        self.sql: list[tuple[str, tuple]] = []

    def execute(self, sql, params=()):
        self.sql.append((" ".join(sql.split()), params))

    def fetchone(self):
        return (99,)  # DivisasMasterId de la serie nueva


def test_guardar_escribe_series_y_eventos_con_su_id():
    m = _maestro(_serie(ultima=HOY - timedelta(days=1)))
    m.nombre_para("USD", "Dólar estadounidense", HOY)
    m.nombre_para("XCG", "Florín caribeño", HOY)
    cur = _CursorFalso()
    escritos = m.guardar(cur)

    sentencias = [s for s, _ in cur.sql]
    assert sum(s.startswith("UPDATE GJO_CCO.dbo.DivisasMaster") for s in sentencias) == 1
    assert sum(s.startswith("INSERT INTO GJO_CCO.dbo.DivisasMaster") for s in sentencias) == 1
    eventos = [p for s, p in cur.sql if s.startswith("INSERT INTO GJO_CCO.dbo.DivisasEvent")]
    assert [(p[1], p[3]) for p in eventos] == [("CAMBIO_NOMBRE", 1), ("ALTA", 99)]
    assert [e.tipo for e in escritos] == ["CAMBIO_NOMBRE", "ALTA"]
    # Una segunda vez no escribe nada: quedó todo guardado.
    cur2 = _CursorFalso()
    assert m.guardar(cur2) == [] and cur2.sql == []


def test_id_de_la_serie_para_el_insert():
    m = _maestro(_serie(id=7))
    m.nombre_para("XCG", "Florín caribeño", HOY)
    assert m.id_de("USD") == 7
    with pytest.raises(ValueError, match="todavía no se guardó"):
        m.id_de("XCG")  # nueva: el id lo da guardar()
    m.guardar(_CursorFalso())
    assert m.id_de("XCG") == 99
