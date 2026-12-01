from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from time import sleep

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

INSERT_SQL = """
INSERT INTO GJO_CCO.[dbo].[Divisas]
    (Fecha, Fuente, Simbolo, Divisa, Compra, Venta, Promedio, DivisasMasterId,
     TipoCotizacion, MonedaReferencia, UnidadReferencia, CodigoMoneda)
SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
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
) -> LoadStats:
    """Carga el rango día por día. Con maestro, mantiene dbo.DivisasMaster y registra
    los eventos (alta, cambio de nombre, baja, reaparición, cambio de URL)."""
    cursor = conn.cursor()
    processed_days = 0
    inserted_rows = 0
    existing_rows = 0
    skipped_rows = 0
    rejected_rows = 0
    failed_dates: list[date] = []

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

            if symbol == "ARS" and maestro and base_currency == "ARS":
                # La moneda base no se guarda en dbo.Divisas (vale 1), pero su serie de la
                # maestra (usada por la vista DivisasUSD) se mantiene al día: si no, a los
                # 30 días se daría de baja.
                maestro.nombre_para(symbol, row.name, current_date)

            if skip_reason is not None:
                salteadas += 1
                detalle = linea_detalle(
                    current_date, f"fila {idx}", f"salteada {symbol} ({row.name}): {skip_reason}"
                )
                if dato_invalido:
                    # Dato inesperado de XE: siempre se avisa.
                    logger.warning(detalle)
                elif log_skipped_rows and symbol != "ARS":
                    # ARS es la moneda base: se saltea siempre, no hace falta avisarlo.
                    logger.info(detalle)
                continue

            # La maestra da el nombre vigente (y registra alta o cambio de nombre).
            nombre = maestro.nombre_para(symbol, row.name, current_date) if maestro else row.name
            a_insertar.append((idx, symbol, nombre, rate))

        if maestro:
            # Antes de insertar: la relación exige que la serie exista con ese nombre,
            # y guardar() da el DivisasMasterId de las series nuevas.
            _informar_eventos(maestro.guardar(cursor))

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
            resultado = safe_execute_insert(cursor, INSERT_SQL, params, f"{day_str}:{idx}")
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
