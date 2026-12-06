from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from time import sleep

import mssql_python
import requests

from src.app.database.db import EXISTENTE, NUEVA, safe_execute_insert
from src.app.database.maestro import DETALLE_URL_REDIRECCION, ETIQUETAS, Evento, MaestroDivisas
from src.app.services.xe_service import (
    DEFAULT_XE_URL,
    XeRow,
    describir_error,
    es_falla_de_acceso,
    fetch_xe_rows,
    normalize_rate,
)
from src.app.utils.dates import iter_dates
from src.app.utils.informe import encabezado_dias, fmt_fecha, linea_detalle, linea_dia


@dataclass(frozen=True)
class LoadStats:
    processed_days: int
    inserted_rows: int
    skipped_rows: int
    failed_days: int
    existing_rows: int = 0
    rejected_rows: int = 0
    failed_dates: tuple[date, ...] = ()
    # Motivo de cada día que falló (para el aviso al celular), en el orden de failed_dates.
    motivos_fallas: tuple[str, ...] = ()


logger = logging.getLogger(__name__)

# Límites de las columnas de GJO_CCO.dbo.Divisas: Compra/Venta/Promedio son
# decimal(38,26) (hasta 12 dígitos enteros), Simbolo nvarchar(10), Divisa nvarchar(50).
MAX_DIGITOS_ENTEROS = 38 - 26
MAX_LARGO_SIMBOLO = 10
MAX_LARGO_DIVISA = 50

# xe.com publica un valor medio de referencia (no compra/venta), por 1 unidad, en la
# moneda base de la consulta (MonedaReferencia). Mismas columnas que dbo.DivisasBlue.
TIPO_COTIZACION = "REFERENCIAL"
UNIDAD_REFERENCIA = 1


@dataclass(frozen=True)
class Destino:
    """Tabla donde se guardan las cotizaciones y con qué base se consulta xe.com."""

    tabla: str  # nombre fijo de TABLAS (nunca viene de un dato externo)
    base: str | None  # None: USD antes del 16/11/2001 y ARS después (dbo.Divisas)


# La moneda base de cada tabla también se guarda (vale 1, como la publica xe.com):
# es redundante, pero deja cada día completo (decisión del dueño, 01/12/2026).
DIVISAS = Destino("Divisas", None)
DIVISAS_USD = Destino("DivisasUSD", "USD")
TABLAS = {"divisas": DIVISAS, "usd": DIVISAS_USD}


def insert_sql(destino: Destino) -> str:
    tabla = {"Divisas": "Divisas", "DivisasUSD": "DivisasUSD"}[destino.tabla]
    return f"""
INSERT INTO GJO_CCO.[dbo].[{tabla}]
    (Fecha, Fuente, Simbolo, Divisa, Compra, Venta, Promedio, DivisasMasterId,
     TipoCotizacion, MonedaReferencia, UnidadReferencia, CodigoMoneda)
SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
WHERE NOT EXISTS (
    SELECT 1
    FROM GJO_CCO.[dbo].[{tabla}]
    WHERE Fecha = ? AND Fuente = ? AND Simbolo = ? AND Divisa = ?
)
""".strip()


INSERT_SQL = insert_sql(DIVISAS)

# SQL Server admite hasta 2100 parámetros por sentencia: 4 por fila + 5 fijos.
FILAS_POR_LOTE = 400


def insert_lote_sql(destino: Destino, filas: int) -> str:
    """INSERT de varias filas del mismo día; no repite las que ya existen."""
    tabla = {"Divisas": "Divisas", "DivisasUSD": "DivisasUSD"}[destino.tabla]
    valores = ", ".join(["(?, ?, ?, ?)"] * filas)
    return f"""
INSERT INTO GJO_CCO.[dbo].[{tabla}]
    (Fecha, Fuente, Simbolo, Divisa, Compra, Venta, Promedio, DivisasMasterId,
     TipoCotizacion, MonedaReferencia, UnidadReferencia, CodigoMoneda)
SELECT p.Fecha, p.Fuente, v.Simbolo, v.Divisa,
       CAST(v.Valor AS DECIMAL(38, 26)), CAST(v.Valor AS DECIMAL(38, 26)),
       CAST(v.Valor AS DECIMAL(38, 26)), v.Id, p.Tipo, p.Moneda, p.Unidad, v.Simbolo
FROM (VALUES {valores}) AS v (Simbolo, Divisa, Valor, Id)
CROSS JOIN (
    SELECT CAST(? AS DATE) AS Fecha, CAST(? AS NVARCHAR(50)) AS Fuente,
           CAST(? AS NVARCHAR(20)) AS Tipo, CAST(? AS NVARCHAR(10)) AS Moneda,
           CAST(? AS INT) AS Unidad
) AS p
WHERE NOT EXISTS (
    SELECT 1
    FROM GJO_CCO.[dbo].[{tabla}] AS t
    WHERE t.Fecha = p.Fecha AND t.Fuente = p.Fuente
      AND t.Simbolo = v.Simbolo AND t.Divisa = v.Divisa
)
""".strip()


def _insertar_lote(
    cursor,
    destino: Destino,
    day_str: str,
    fuente: str,
    base_currency: str,
    filas: list[tuple[str, str, str, int | None]],
) -> int:
    """Inserta las filas (simbolo, divisa, valor, id) del día; devuelve cuántas eran nuevas.

    Lanza mssql_python.Error si la base rechaza alguna: el error corta solo la
    sentencia (no la transacción), así que se puede seguir fila por fila.
    """
    nuevas = 0
    for i in range(0, len(filas), FILAS_POR_LOTE):
        parte = filas[i : i + FILAS_POR_LOTE]
        params = [valor for fila in parte for valor in fila]
        params += [day_str, fuente, TIPO_COTIZACION, base_currency, UNIDAD_REFERENCIA]
        cursor.execute(insert_lote_sql(destino, len(parte)), tuple(params))
        nuevas += max(0, cursor.rowcount)
    return nuevas


def _resolve_base_currency(target_date: date, forced_currency: str | None = None) -> str:
    if forced_currency:
        return forced_currency.upper()
    threshold = date(2001, 11, 16)
    return "USD" if target_date < threshold else "ARS"


def _motivo_dato_invalido(symbol: str, name: str, rate: str) -> str | None:
    """Valida la fila de XE antes de mandarla a la base (GEN-020, SEC-010).

    Devuelve el motivo si no entra en las columnas de dbo.Divisas, o None si
    es válida. Así un dato raro de XE se saltea con aviso en vez de que la
    base lo rechace y la tarea reintente todas las horas.
    """
    try:
        valor = Decimal(rate)
    except InvalidOperation:
        return f"cotización no numérica ({rate[:20]!r})"
    if not valor.is_finite():
        return f"cotización no numérica ({rate[:20]!r})"
    if len(str(abs(int(valor)))) > MAX_DIGITOS_ENTEROS:
        return f"cotización fuera de rango para decimal(38,26) ({rate})"
    if not symbol or len(symbol) > MAX_LARGO_SIMBOLO:
        return f"Simbolo vacío o de más de {MAX_LARGO_SIMBOLO} caracteres"
    if not name or len(name) > MAX_LARGO_DIVISA:
        return f"Divisa vacía o de más de {MAX_LARGO_DIVISA} caracteres"
    return None


def load_divisas_range(
    conn,
    start_date: date,
    end_date: date,
    fuente: str = "XE",
    from_currency: str | None = None,
    retries_per_day: int = 3,
    retry_sleep_seconds: float = 1.5,
    sleep_between_dates_seconds: float = 1.0,
    fallback_previous_days: int = 3,
    log_skipped_rows: bool = True,
    xe_url_template: str = DEFAULT_XE_URL,
    maestro: MaestroDivisas | None = None,
    dias_extra: list[date] | None = None,
    destino: Destino = DIVISAS,
) -> LoadStats:
    """Carga el rango día por día en destino.tabla. Con maestro, mantiene
    dbo.DivisasMaster y registra los eventos (alta, cambio de nombre, baja,
    reaparición, cambio de URL)."""
    if destino.base:
        from_currency = destino.base
    sql_insert = insert_sql(destino)
    cursor = conn.cursor()
    processed_days = 0
    inserted_rows = 0
    existing_rows = 0
    skipped_rows = 0
    rejected_rows = 0
    failed_dates: list[date] = []
    motivos_fallas: list[str] = []

    logger.info(encabezado_dias())
    # dias_extra: días faltantes anteriores al rango (huecos de corridas previas).
    fechas = sorted(set(dias_extra or []) | set(iter_dates(start_date, end_date)))
    for current_date in fechas:
        processed_days += 1
        day_str = current_date.strftime("%Y-%m-%d")
        base_currency = _resolve_base_currency(current_date, from_currency)
        nuevas = existentes = salteadas = rechazadas = 0

        day_rows, source_date_used, error = _descargar_dia(
            current_date,
            base_currency,
            retries_per_day,
            retry_sleep_seconds,
            max(0, int(fallback_previous_days)),
            xe_url_template,
            maestro,
        )

        if day_rows is None:
            failed_dates.append(current_date)
            motivos_fallas.append(error)
            logger.error(linea_detalle(current_date, "FALLÓ", error))
            continue

        if source_date_used != current_date:
            logger.info(
                linea_detalle(
                    current_date,
                    "OTRO DÍA",
                    f"sin tabla en xe.com; se usa la del {fmt_fecha(source_date_used)}",
                )
            )

        a_insertar: list[tuple[int, str, str, str]] = []
        for idx, row in enumerate(day_rows, start=1):
            symbol = row.symbol
            rate = normalize_rate(row.base_per_unit)
            skip_reason = None
            dato_invalido = False
            if row.units_per_base == "0":
                # Sin unidades por moneda base: no es una cotización (criterio histórico;
                # antes se rotulaba como ARS y se salteaba igual).
                skip_reason = "unidades por moneda base = 0"
            elif rate == "Infinity":
                skip_reason = "Cotizacion Infinity"
            elif not rate:
                skip_reason = "Cotizacion vacía/no válida"
            else:
                skip_reason = _motivo_dato_invalido(symbol, row.name, rate)
                dato_invalido = skip_reason is not None

            if skip_reason is not None:
                salteadas += 1
                detalle = linea_detalle(
                    current_date, f"fila {idx}", f"salteada {symbol} ({row.name}): {skip_reason}"
                )
                if dato_invalido:
                    # Dato inesperado de XE: siempre se avisa.
                    logger.warning(detalle)
                elif log_skipped_rows:
                    logger.info(detalle)
                continue

            # La maestra da el nombre vigente (y registra alta o cambio de nombre).
            nombre = maestro.nombre_para(symbol, row.name, current_date) if maestro else row.name
            a_insertar.append((idx, symbol, nombre, rate))

        if maestro:
            # Antes de insertar: la relación exige que la serie exista con ese nombre,
            # y guardar() da el DivisasMasterId de las series nuevas.
            _informar_eventos(maestro.guardar(cursor))

        # Primero todo el día en un solo INSERT (por la VPN, cada ida y vuelta a SQL
        # Server cuesta ~50 ms). Si la base rechaza alguna fila, el día se repite fila
        # por fila para saber cuál fue y guardar las demás.
        filas_lote = [
            (symbol, nombre, rate, maestro.id_de(symbol) if maestro else None)
            for _idx, symbol, nombre, rate in a_insertar
        ]
        try:
            nuevas = _insertar_lote(cursor, destino, day_str, fuente, base_currency, filas_lote)
            existentes = len(filas_lote) - nuevas
            a_insertar = []
        except mssql_python.Error as exc:
            logger.debug(f"{day_str}: el lote falló ({exc}); se inserta fila por fila")

        for idx, symbol, nombre, rate in a_insertar:
            params = (
                day_str,
                fuente,
                symbol,
                nombre,
                rate,
                rate,
                rate,
                maestro.id_de(symbol) if maestro else None,
                TIPO_COTIZACION,
                base_currency,
                UNIDAD_REFERENCIA,
                symbol,  # CodigoMoneda: en xe.com el símbolo es el código ISO
                day_str,
                fuente,
                symbol,
                nombre,
            )
            resultado = safe_execute_insert(cursor, sql_insert, params, f"{day_str}:{idx}")
            if resultado == NUEVA:
                nuevas += 1
            elif resultado == EXISTENTE:
                existentes += 1
            else:
                rechazadas += 1

        conn.commit()
        inserted_rows += nuevas
        existing_rows += existentes
        skipped_rows += salteadas
        rejected_rows += rechazadas

        linea = linea_dia(current_date, len(day_rows), nuevas, existentes, salteadas, rechazadas)
        if rechazadas:
            logger.warning(linea)
        else:
            logger.info(linea)

        if sleep_between_dates_seconds > 0:
            sleep(sleep_between_dates_seconds)

    if maestro:
        maestro.cerrar_bajas()
        _informar_eventos(maestro.guardar(cursor))
        conn.commit()

    cursor.close()
    return LoadStats(
        processed_days=processed_days,
        inserted_rows=inserted_rows,
        skipped_rows=skipped_rows,
        failed_days=len(failed_dates),
        existing_rows=existing_rows,
        rejected_rows=rejected_rows,
        failed_dates=tuple(failed_dates),
        motivos_fallas=tuple(motivos_fallas),
    )


def _descargar_dia(
    current_date: date,
    base_currency: str,
    retries: int,
    retry_sleep_seconds: float,
    fallback_limit: int,
    xe_url_template: str,
    maestro: MaestroDivisas | None = None,
) -> tuple[list[XeRow] | None, date | None, str]:
    """Lee la tabla de xe.com para el día; devuelve (filas, fecha usada, error).

    - Falla de acceso (red, HTTP): se reintenta y, si sigue, el día falla.
      No se retrocede de día: el problema no es la fecha y se cargaría la
      cotización de otro día.
    - Página sin tabla (feriado, fin de semana): se prueba con el día anterior,
      hasta fallback_limit días.
    """
    for back_days in range(0, fallback_limit + 1):
        lookup_date = current_date - timedelta(days=back_days)
        for attempt in range(1, retries + 1):
            try:
                rows = fetch_xe_rows(
                    lookup_date,
                    from_currency=base_currency,
                    url_template=xe_url_template,
                    al_redirigir=(
                        (lambda url: maestro.notar_redireccion(current_date, url))
                        if maestro
                        else None
                    ),
                )
                return rows, lookup_date, ""
            except (requests.RequestException, ValueError) as exc:
                # Cualquier otro error es de programación y corta la corrida.
                motivo = describir_error(exc)
                if not es_falla_de_acceso(exc):
                    # xe.com respondió bien pero ese día no tiene tabla (fin de semana,
                    # feriado): reintentar el mismo día no cambia nada; se pasa al anterior.
                    break
                if es_falla_de_acceso(exc):
                    if attempt == retries:
                        return (
                            None,
                            None,
                            f"{motivo}, tras {retries} intento{'s' if retries > 1 else ''}",
                        )
                    logger.warning(
                        linea_detalle(
                            current_date, f"intento {attempt}/{retries}", f"{motivo}; se reintenta"
                        )
                    )
                if attempt < retries:
                    sleep(retry_sleep_seconds)
    return None, None, f"xe.com no trae tabla ni en los {fallback_limit} días anteriores"


def _informar_eventos(eventos: list[Evento]) -> None:
    """Una fila de la tabla por cada hecho importante registrado en DivisasEvent."""
    for ev in eventos:
        linea = linea_detalle(ev.fecha, ETIQUETAS[ev.tipo], ev.texto())
        if ev.tipo == "CAMBIO_URL" and ev.detalle == DETALLE_URL_REDIRECCION:
            logger.warning(linea + " (actualizar XE_URL en config.txt)")
        else:
            logger.info(linea)
