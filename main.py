from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import mssql_python

from src.app.config.env import bootstrap_db_environment, read_db_settings_from_env
from src.app.config.loader import load_runtime_config
from src.app.database.db import (
    connect,
    describir_error_sql,
    dias_faltantes,
    get_last_divisas_date,
    insert_report,
    pista_conexion,
)
from src.app.database.maestro import ETIQUETAS, MaestroDivisas
from src.app.jobs.load_divisas_job import _informar_eventos, load_divisas_range
from src.app.utils.dates import parse_ddmmyyyy
from src.app.utils.informe import fmt_fecha
from src.app.utils.logger import LOGGER_NAME, setup_logging

BASE_DIR = Path(__file__).resolve().parent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Carga histórica de divisas XE a SQL Server")
    parser.add_argument(
        "--config", default="config.txt", help="Ruta a config.txt (default: config.txt)"
    )
    parser.add_argument("--fecha-inicial", required=False, help="Formato dd/mm/yyyy")
    parser.add_argument("--fecha-final", required=False, help="Formato dd/mm/yyyy")
    parser.add_argument(
        "--from",
        dest="from_currency",
        default=None,
        choices=["ARS", "USD", "ars", "usd"],
        help="Moneda base forzada. Si no se indica: USD antes de 2001-11-16, ARS desde 2001-11-16.",
    )
    parser.add_argument(
        "--reintentos", type=int, default=3, help="Reintentos por fecha en caso de error"
    )
    parser.add_argument(
        "--probar-conexion",
        action="store_true",
        help="Solo prueba la conexión a SQL Server y termina (uso: P2_configurar.bat)",
    )
    parser.add_argument(
        "--saltar-si-ok",
        action="store_true",
        help=(
            "Termina sin hacer nada si ya hubo una ejecución exitosa para la misma "
            "fecha final (uso: tarea programada)"
        ),
    )
    return parser.parse_args()


# ============================================================
# MARCA DE EJECUCIÓN EXITOSA
#
# Guarda la fecha final de la última corrida sin errores.
# La tarea programada (--saltar-si-ok) la consulta para no
# repetir la carga cada hora una vez que ya salió bien.
# ============================================================


def _marca_ok_path(base_dir: Path) -> Path:
    return base_dir / "logs" / "ultima_ejecucion_ok.txt"


def _leer_marca_ok(base_dir: Path) -> str | None:
    try:
        return _marca_ok_path(base_dir).read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def _guardar_marca_ok(base_dir: Path, fecha_final: date) -> None:
    path = _marca_ok_path(base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(fecha_final.isoformat(), encoding="utf-8")


def _errores_de_insert() -> list[dict[str, str]]:
    """Inserts que fallaron por excepción (no los ya existentes)."""
    return [
        r
        for r in insert_report
        if r["status"] == "NOT_INSERTED" and not r["detail"].startswith("Registro ya existente")
    ]


def main() -> int:
    args = parse_args()
    base_dir = BASE_DIR
    logger = setup_logging(base_dir)
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = base_dir / config_path

    runtime_cfg = load_runtime_config(config_path)

    if args.saltar_si_ok and not (args.fecha_inicial or args.fecha_final):
        fecha_objetivo = runtime_cfg.fecha_final or (date.today() - timedelta(days=1))
        if _leer_marca_ok(base_dir) == fecha_objetivo.isoformat():
            logger.info(f"Ya se cargó bien hasta {fmt_fecha(fecha_objetivo)}; nada que hacer.")
            return 0

    bootstrap_db_environment(base_dir)

    db_settings = read_db_settings_from_env()
    via = {"true": " (con VPN)", "false": " (sin VPN)"}.get(os.getenv("DB_REQUIRES_VPN", ""), "")
    logger.info(f"Servidor SQL: {db_settings.server}{via}, base {db_settings.database}")

    try:
        conn = connect(db_settings)
    except mssql_python.Error as exc:
        logger.error(f"No se pudo conectar a SQL Server: {describir_error_sql(exc)}")
        logger.error(f"Qué revisar: {pista_conexion(exc)}")
        return 2

    if args.probar_conexion:
        with conn:
            ultima = get_last_divisas_date(conn)
            maestro = MaestroDivisas.cargar(conn)
        vigentes = sum(1 for s in maestro.series.values() if s.fecha_hasta is None)
        logger.info(
            f"Conexión OK (usuario {db_settings.user}). "
            f"Última fecha cargada: {fmt_fecha(ultima) if ultima else 'ninguna'}"
        )
        logger.info(f"Maestra: {len(maestro.series)} divisas de XE ({vigentes} vigentes)")
        return 0

    with conn:
        # Maestra de divisas y dirección de xe.com (evento si cambió en config.txt).
        maestro = MaestroDivisas.cargar(conn)
        maestro.revisar_url_config(date.today(), runtime_cfg.xe_url)
        cursor = conn.cursor()
        _informar_eventos(maestro.guardar(cursor))
        conn.commit()
        cursor.close()

        start_date = (
            parse_ddmmyyyy(args.fecha_inicial) if args.fecha_inicial else runtime_cfg.fecha_inicial
        )
        end_date = parse_ddmmyyyy(args.fecha_final) if args.fecha_final else runtime_cfg.fecha_final
        from_currency = (
            args.from_currency.upper() if args.from_currency else runtime_cfg.from_currency
        )
        reintentos = max(1, args.reintentos) if args.reintentos else runtime_cfg.reintentos

        huecos: list[date] = []
        if (
            start_date is None
            and runtime_cfg.usar_fecha_inicial_base_datos
            and runtime_cfg.auto_desde_ultima_fecha_db
        ):
            last_date = get_last_divisas_date(conn)
            if last_date is not None:
                start_date = last_date + timedelta(days=1)
                logger.info(f"Última fecha cargada en la base: {fmt_fecha(last_date)}")
                if runtime_cfg.revisar_huecos_dias:
                    # Un día que falló en una corrida de varios días queda atrás de la
                    # última fecha y no se volvería a pedir: se recupera acá.
                    desde = last_date - timedelta(days=runtime_cfg.revisar_huecos_dias)
                    try:
                        huecos = dias_faltantes(conn, desde, last_date)
                    except mssql_python.Error as exc:
                        # Es una revisión extra: si la tabla está bloqueada, se sigue
                        # con la carga normal y se revisa en la próxima corrida.
                        conn.rollback()
                        logger.warning(
                            f"No se pudieron revisar los días faltantes: "
                            f"{describir_error_sql(exc)}; se revisa en la próxima corrida"
                        )
                    if huecos:
                        lista = ", ".join(fmt_fecha(d) for d in huecos[:5])
                        mas = f" y {len(huecos) - 5} más" if len(huecos) > 5 else ""
                        if len(huecos) == 1:
                            aviso = f"Falta 1 día ya pasado: {lista}; se vuelve a pedir"
                        else:
                            aviso = (
                                f"Faltan {len(huecos)} días ya pasados: {lista}{mas}; "
                                "se vuelven a pedir"
                            )
                        logger.warning(aviso)

        if start_date is None:
            raise ValueError(
                "No se pudo resolver FECHA_INICIAL. "
                "Usá 'base_datos' o una fecha explícita en config.txt"
            )

        if end_date is None and runtime_cfg.usar_fecha_final_ayer:
            end_date = date.today() - timedelta(days=1)

        if end_date is None:
            raise ValueError(
                "No se pudo resolver FECHA_FINAL. Usá 'ayer' o una fecha explícita en config.txt"
            )

        if end_date < start_date and not huecos:
            logger.info(f"Nada para cargar: la base ya está al día hasta {fmt_fecha(end_date)}")
            _guardar_marca_ok(base_dir, end_date)
            return 0

        dias = max(0, (end_date - start_date).days + 1)
        cuantos = f"{dias} {'día' if dias == 1 else 'días'}"
        if dias:
            logger.info(f"Rango: {fmt_fecha(start_date)} a {fmt_fecha(end_date)} ({cuantos})")
        if huecos:
            logger.info(f"Días faltantes a recuperar: {len(huecos)}")

        stats = load_divisas_range(
            conn=conn,
            start_date=start_date,
            end_date=end_date,
            from_currency=from_currency,
            retries_per_day=reintentos,
            sleep_between_dates_seconds=runtime_cfg.sleep_entre_fechas_seg,
            fallback_previous_days=runtime_cfg.fallback_dias_anteriores,
            log_skipped_rows=runtime_cfg.log_filas_saltadas,
            xe_url_template=runtime_cfg.xe_url,
            maestro=maestro,
            dias_extra=huecos,
        )

    errores_insert = _errores_de_insert()
    for err in errores_insert[:20]:
        logger.error(f"Insert rechazado {err['row']}: {describir_error_sql(err['detail'])}")
    if len(errores_insert) > 20:
        logger.error(f"... y {len(errores_insert) - 20} inserts rechazados más")

    hay_errores = bool(stats.failed_days or errores_insert)
    _resumen(logger, stats, len(errores_insert), hay_errores, maestro)
    if hay_errores:
        return 1

    _guardar_marca_ok(base_dir, end_date)
    return 0


def _resumen(
    logger: logging.Logger,
    stats,
    rechazadas: int,
    hay_errores: bool,
    maestro: MaestroDivisas | None = None,
) -> None:
    dias_ok = stats.processed_days - stats.failed_days
    logger.info("=" * 22 + " RESUMEN " + "=" * 22)
    logger.info(f"Días leídos de xe.com: {dias_ok} de {stats.processed_days}")
    if stats.failed_dates:
        fechas = ", ".join(fmt_fecha(d) for d in stats.failed_dates[:5])
        if len(stats.failed_dates) > 5:
            fechas += f" y {len(stats.failed_dates) - 5} más"
        logger.error(f"Días que fallaron: {fechas}")
    logger.info(
        f"Filas: nuevas {stats.inserted_rows}, existían {stats.existing_rows}, "
        f"salteadas {stats.skipped_rows}"
    )
    if rechazadas:
        logger.error(f"Filas rechazadas por la base: {rechazadas}")
    if maestro and maestro.registrados:
        cuenta: dict[str, int] = {}
        for ev in maestro.registrados:
            cuenta[ETIQUETAS[ev.tipo]] = cuenta.get(ETIQUETAS[ev.tipo], 0) + 1
        detalle = ", ".join(f"{k.lower()} {v}" for k, v in cuenta.items())
        logger.info(f"Novedades en DivisasEvent: {detalle}")
    if hay_errores:
        logger.warning("Resultado: CON ERRORES. La tarea lo reintenta en la próxima hora.")
    else:
        logger.info("Resultado: OK")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        # Deja el error en logs/divisas.log (la tarea programada corre
        # con pythonw, sin consola).
        if not logging.getLogger().handlers:
            setup_logging(BASE_DIR)
        _exc = sys.exc_info()[1]
        logging.getLogger(LOGGER_NAME).exception(f"Error general: {describir_error_sql(_exc)}")
        # "from None": el error ya quedó en el log; acá solo se fija el código 2.
        raise SystemExit(2) from None
