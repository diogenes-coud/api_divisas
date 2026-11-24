from __future__ import annotations

import logging
import sys
from pathlib import Path

LOGGER_NAME = "divisas"


def setup_logging(base_dir: Path, log_level: str = "INFO") -> logging.Logger:
    """Log a consola (si existe) y a logs/divisas.log.

    La tarea programada usa pythonw (sin consola): ahí sys.stdout es None
    y solo queda el archivo.
    """
    logs_dir = base_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    handlers: list[logging.Handler] = [
        logging.FileHandler(logs_dir / "divisas.log", encoding="utf-8"),
    ]
    if sys.stdout is not None:
        handlers.append(logging.StreamHandler(sys.stdout))

    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=handlers,
        force=True,
    )
    return logging.getLogger(LOGGER_NAME)
