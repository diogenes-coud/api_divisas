from __future__ import annotations

import logging
import sys
from pathlib import Path

LOGGER_NAME = "divisas"

# En pantalla solo se marcan los avisos y errores, para que se vean de un vistazo.
# Todas las líneas dejan el mismo lugar para la marca, así quedan alineadas.
_MARCAS = {logging.WARNING: "AVISO  ", logging.ERROR: "ERROR  ", logging.CRITICAL: "ERROR  "}
_SIN_MARCA = " " * 7


class _FormatoPantalla(logging.Formatter):
    """Líneas cortas: hora, marca AVISO/ERROR y el mensaje, sin el traceback.

    El detalle técnico (traceback completo) queda solo en logs/divisas.log.
    """

    def format(self, record: logging.LogRecord) -> str:
        hora = self.formatTime(record, "%H:%M:%S")
        texto = f"{hora}  {_MARCAS.get(record.levelno, _SIN_MARCA)}{record.getMessage()}"
        if record.exc_info:
            # Corto, para que la línea no se parta en la consola; P3 indica el archivo.
            texto += "  (ver log)"
        return texto


def setup_logging(base_dir: Path, log_level: str = "INFO") -> logging.Logger:
    """Log a consola (si existe) y a logs/divisas.log.

    La tarea programada usa pythonw (sin consola): ahí sys.stdout es None
    y solo queda el archivo.
    """
    logs_dir = base_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    archivo = logging.FileHandler(logs_dir / "divisas.log", encoding="utf-8")
    archivo.setFormatter(logging.Formatter("%(asctime)s [%(levelname)-7s] %(message)s"))
    handlers: list[logging.Handler] = [archivo]
    if sys.stdout is not None:
        pantalla = logging.StreamHandler(sys.stdout)
        pantalla.setFormatter(_FormatoPantalla())
        handlers.append(pantalla)

    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.INFO),
        handlers=handlers,
        force=True,
    )
    return logging.getLogger(LOGGER_NAME)
