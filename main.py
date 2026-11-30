from __future__ import annotations

import argparse
import logging
from datetime import date, timedelta
from pathlib import Path

from src.app.config.env import bootstrap_db_environment, read_db_settings_from_env
from src.app.config.loader import load_runtime_config
from src.app.database.db import connect, get_last_divisas_date, insert_report
from src.app.jobs.load_divisas_job import load_divisas_range
from src.app.utils.dates import parse_ddmmyyyy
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
            logger.info(
                "Ya hubo una ejecución exitosa hasta %s; no se vuelve a procesar.",
                fecha_objetivo.isoformat(),
            )
            return 0

    bootstrap_db_environment(base_dir)

    db_settings = read_db_settings_from_env()
    logger.info("Servidor SQL: %s / base %s", db_settings.server, db_settings.database)

    if args.probar_conexion:
        with connect(db_settings) as conn:
            ultima = get_last_divisas_date(conn)
        logger.info(
            "Conexión OK: servidor=%s base=%s usuario=%s última fecha cargada=%s",
            db_settings.server,
            db_settings.database,
            db_settings.user,
            ultima,
        )
        return 0

    with connect(db_settings) as conn:
        start_date = (
            parse_ddmmyyyy(args.fecha_inicial) if args.fecha_inicial else runtime_cfg.fecha_inicial
        )
        end_date = parse_ddmmyyyy(args.fecha_final) if args.fecha_final else runtime_cfg.fecha_final
        from_currency = (
            args.from_currency.upper() if args.from_currency else runtime_cfg.from_currency
        )
        reintentos = max(1, args.reintentos) if args.reintentos else runtime_cfg.reintentos

        if (
            start_date is None
            and runtime_cfg.usar_fecha_inicial_base_datos
            and runtime_cfg.auto_desde_ultima_fecha_db
        ):
            last_date = get_last_divisas_date(conn)
            if last_date is not None:
                start_date = last_date + timedelta(days=1)
                logger.info(
                    f"Fecha inicial resuelta desde DB: {start_date.isoformat()} "
                    f"(día siguiente a última cargada {last_date.isoformat()})"
                )

        if start_date is None:
            raise ValueError(
                "No se pudo resolver FECHA_INICIAL. "
                "Usá 'base_datos' o una fecha explícita en config.txt"
            )

        if end_date is None and runtime_cfg.usar_fecha_final_ayer:
            end_date = date.today() - timedelta(days=1)
            logger.info(f"Fecha final resuelta automáticamente: {end_date.isoformat()} (ayer)")

        if end_date is None:
            raise ValueError(
                "No se pudo resolver FECHA_FINAL. Usá 'ayer' o una fecha explícita en config.txt"
            )

        if end_date < start_date:
            logger.info(
                "No hay rango para procesar: "
                f"fecha_inicial={start_date.isoformat()} fecha_final={end_date.isoformat()}"
            )
            _guardar_marca_ok(base_dir, end_date)
            return 0

        logger.info(f"Rango a procesar: {start_date.isoformat()} -> {end_date.isoformat()}")
        logger.info(
            f"Fallback hacia días anteriores activo: {runtime_cfg.fallback_dias_anteriores} días"
        )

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
        )

    errores_insert = _errores_de_insert()
    for err in errores_insert[:20]:
        logger.error("Insert fallido %s: %s", err["row"], err["detail"])

    logger.info(
        "Proceso finalizado. "
        f"días={stats.processed_days}, insertadas={stats.inserted_rows}, "
        f"saltadas={stats.skipped_rows}, días_fallidos={stats.failed_days}, "
        f"inserts_fallidos={len(errores_insert)}"
    )

    if stats.failed_days or errores_insert:
        logger.warning("Hubo errores: la ejecución no se marca como exitosa y se reintentará.")
        return 1

    _guardar_marca_ok(base_dir, end_date)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        # Deja el error en logs/divisas.log (la tarea programada corre
        # con pythonw, sin consola).
        if not logging.getLogger().handlers:
            setup_logging(BASE_DIR)
        logging.getLogger(LOGGER_NAME).exception("Error general: la ejecución no se completó.")
        # "from None": el error ya quedó en el log; acá solo se fija el código 2.
        raise SystemExit(2) from None
