from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from time import sleep

import requests

from src.app.database.db import safe_execute_insert
from src.app.services.xe_service import DEFAULT_XE_URL, fetch_xe_rows, normalize_rate
from src.app.utils.dates import iter_dates


@dataclass(frozen=True)
class LoadStats:
    processed_days: int
    inserted_rows: int
    skipped_rows: int
    failed_days: int


logger = logging.getLogger(__name__)

# Límites de las columnas de GJO_CCO.dbo.Divisas: Compra/Venta/Promedio son
# decimal(38,26) (hasta 12 dígitos enteros), Simbolo nvarchar(10), Divisa nvarchar(50).
MAX_DIGITOS_ENTEROS = 38 - 26
MAX_LARGO_SIMBOLO = 10
MAX_LARGO_DIVISA = 50

INSERT_SQL = """
INSERT INTO GJO_CCO.[dbo].[Divisas] (Fecha, Fuente, Simbolo, Divisa, Compra, Venta, Promedio)
SELECT ?, ?, ?, ?, ?, ?, ?
WHERE NOT EXISTS (
    SELECT 1
    FROM GJO_CCO.[dbo].[Divisas]
    WHERE Fecha = ? AND Fuente = ? AND Simbolo = ? AND Divisa = ?
)
""".strip()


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
        return f"Cotizacion no numérica ({rate!r})"
    if not valor.is_finite():
        return f"Cotizacion no numérica ({rate!r})"
    if len(str(abs(int(valor)))) > MAX_DIGITOS_ENTEROS:
        return f"Cotizacion fuera de rango para decimal(38,26) ({rate})"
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
) -> LoadStats:
    cursor = conn.cursor()
    processed_days = 0
    inserted_rows = 0
    skipped_rows = 0
    failed_days = 0

    for current_date in iter_dates(start_date, end_date):
        processed_days += 1
        day_str = current_date.strftime("%Y-%m-%d")
        base_currency = _resolve_base_currency(current_date, from_currency)
        inserted_this_day = 0
        skipped_this_day = 0

        day_rows = None
        last_error = None
        source_date_used: date | None = None
        fallback_limit = max(0, int(fallback_previous_days))

        for back_days in range(0, fallback_limit + 1):
            lookup_date = current_date - timedelta(days=back_days)
            lookup_str = lookup_date.strftime("%Y-%m-%d")
            for attempt in range(1, retries_per_day + 1):
                try:
                    logger.info(
                        f"Descargando XE objetivo={day_str} "
                        f"consulta={lookup_str} (base={base_currency}) "
                        f"intento {attempt}/{retries_per_day}"
                    )
                    day_rows = fetch_xe_rows(
                        lookup_date, from_currency=base_currency, url_template=xe_url_template
                    )
                    source_date_used = lookup_date
                    break
                except (requests.RequestException, ValueError) as exc:
                    # Error de red/HTTP o tabla de XE sin datos: se reintenta.
                    # Cualquier otro error es de programación y corta la corrida.
                    last_error = exc
                    if attempt < retries_per_day:
                        sleep(retry_sleep_seconds)

            if day_rows is not None:
                break

        if day_rows is None:
            failed_days += 1
            logger.warning(f"Sin datos para {day_str}: {last_error}")
            continue

        if source_date_used and source_date_used != current_date:
            logger.info(
                f"[INFO] {day_str} sin cotización directa, "
                f"se usa cotización disponible de {source_date_used.strftime('%Y-%m-%d')}"
            )

        for idx, row in enumerate(day_rows, start=1):
            symbol = row.symbol
            if row.units_per_base == "0":
                symbol = "ARS"

            rate = normalize_rate(row.base_per_unit)
            skip_reason = None
            dato_invalido = False
            if symbol == "ARS":
                skip_reason = "Simbolo ARS"
            elif rate == "Infinity":
                skip_reason = "Cotizacion Infinity"
            elif not rate:
                skip_reason = "Cotizacion vacía/no válida"
            else:
                skip_reason = _motivo_dato_invalido(symbol, row.name, rate)
                dato_invalido = skip_reason is not None

            if skip_reason is not None:
                skipped_rows += 1
                skipped_this_day += 1
                detalle = (
                    f"fecha_objetivo={day_str} "
                    f"fila={idx} simbolo={symbol} divisa={row.name} "
                    f"units_per_base={row.units_per_base} base_per_unit={row.base_per_unit} "
                    f"motivo={skip_reason}"
                )
                if dato_invalido:
                    # Dato inesperado de XE: siempre se avisa.
                    logger.warning(f"[SKIP] {detalle}")
                elif log_skipped_rows:
                    logger.info(f"[SKIP] {detalle}")
                continue

            params = (
                day_str,
                fuente,
                symbol,
                row.name,
                rate,
                rate,
                rate,
                day_str,
                fuente,
                symbol,
                row.name,
            )
            did_insert = safe_execute_insert(cursor, INSERT_SQL, params, f"{day_str}:{idx}")
            if did_insert:
                inserted_rows += 1
                inserted_this_day += 1

        conn.commit()
        logger.info(
            f"OK {day_str} -> "
            f"insertadas_dia={inserted_this_day} saltadas_dia={skipped_this_day} "
            f"insertadas_total={inserted_rows} saltadas_total={skipped_rows}"
        )

        if sleep_between_dates_seconds > 0:
            sleep(sleep_between_dates_seconds)

    cursor.close()
    return LoadStats(
        processed_days=processed_days,
        inserted_rows=inserted_rows,
        skipped_rows=skipped_rows,
        failed_days=failed_days,
    )
