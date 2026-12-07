"""Avisos al celular cuando la carga necesita que el dueño intervenga.

La tarea programada corre cada hora en dos franjas. Si en el último intento de una
franja (AVISO_HORAS de config.txt, por defecto 06 y 23) todavía hay errores, se manda
un solo mensaje con lo que falló (días de xe.com, conexión a SQL Server, inserts).

El envío lo hace app_notification (otro proyecto, común a todos) por los canales de
AVISO_CANALES (por defecto Telegram y WhatsApp): api_divisas solo decide cuándo avisar
y qué decir. El token del bot, la sesión de WhatsApp y la cuenta de correo viven
allá, no acá.
(Mismo esquema que api_blue 1.6.0.)
"""

from __future__ import annotations

import codecs
import platform
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

ORIGEN = "api_divisas"
LARGO_MAXIMO = 3500  # app_notification recorta en 4000; se deja margen para el origen.
MAX_LINEAS_POR_SECCION = 10
# WhatsApp Web puede esperar hasta 180 s a otro envío y 150 s al suyo; Telegram, unos
# segundos. app_notification corta antes por su cuenta: esto es solo la última red.
TIMEOUT_SEGUNDOS = 420

# Códigos de salida de app_notification\notificar.ps1 (con varios canales, el peor).
# Se usan solo si app_notification no explicó el error.
_MOTIVOS = {
    1: "canal sin configurar en app_notification",
    2: "no se pudo enviar (¿sin internet?)",
}


class AvisoError(Exception):
    """No se pudo enviar el aviso."""


@dataclass
class InformeAviso:
    """Lo que se junta durante la corrida para armar el aviso."""

    problemas: list[str] = field(default_factory=list)


def es_hora_de_avisar(ahora: datetime, horas: frozenset[int]) -> bool:
    """True si la corrida empezó en una de las horas de aviso (último intento de la franja)."""
    return ahora.hour in horas


def _seccion(titulo: str, lineas: list[str]) -> list[str]:
    if not lineas:
        return []
    unicas = list(dict.fromkeys(lineas))
    texto = [titulo, *(f"• {linea}" for linea in unicas[:MAX_LINEAS_POR_SECCION])]
    if len(unicas) > MAX_LINEAS_POR_SECCION:
        texto.append(f"• … y {len(unicas) - MAX_LINEAS_POR_SECCION} más")
    return [*texto, ""]


def armar_mensaje(codigo: int, informe: InformeAviso, ahora: datetime, equipo: str = "") -> str:
    """Texto plano del aviso. app_notification le antepone "[api_divisas]"."""
    equipo = equipo or platform.node() or "PC sin nombre"
    if codigo == 2:
        resumen = "La carga no se pudo completar (error general)."
    else:
        resumen = "La carga sigue con errores en el último intento de la franja."

    partes = [
        f"⚠️ Necesita revisión ({equipo}, {ahora:%d/%m/%Y %H:%M})",
        resumen,
        "",
        *_seccion("Qué falló:", informe.problemas or ["sin detalle (ver log)"]),
        "Detalle en logs\\divisas.log. La tarea reintenta en la próxima franja.",
    ]
    texto = "\n".join(partes)
    if len(texto) > LARGO_MAXIMO:
        texto = texto[: LARGO_MAXIMO - 1] + "…"
    return texto


def _lineas(datos: bytes | None) -> list[str]:
    """Salida de PowerShell 5.1 redirigida: viene en la página de códigos OEM de la consola."""
    try:
        codificacion = codecs.lookup("oem").name
    except LookupError:  # fuera de Windows
        codificacion = "utf-8"
    texto = (datos or b"").decode(codificacion, errors="replace")
    return [linea.strip() for linea in texto.splitlines() if linea.strip()]


def enviar_aviso(carpeta: Path, texto: str, canales: tuple[str, ...] = ("Telegram",)) -> list[str]:
    """Manda el texto con app_notification por cada canal y devuelve por cuáles salió.

    Lanza AvisoError si falló algún canal; el mensaje dice cuáles salieron y por qué
    fallaron los otros (app_notification ya oculta el token en sus errores).
    El texto va en un archivo temporal UTF-8 (-Path): por línea de comandos se
    pierden los saltos de línea y algunos caracteres.
    """
    script = carpeta / "notificar.ps1"
    if not script.is_file():
        raise AvisoError(f"no se encontró app_notification en {carpeta} (APP_NOTIFICATION)")

    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", suffix=".txt", prefix="api_divisas_aviso_", delete=False
    ) as archivo:
        archivo.write(texto)
    try:
        resultado = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
                "-Path",
                archivo.name,
                "-Source",
                ORIGEN,
                "-Channel",
                ",".join(canales),
            ],
            capture_output=True,
            timeout=TIMEOUT_SEGUNDOS,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise AvisoError(f"no se pudo ejecutar app_notification ({type(exc).__name__})") from exc
    finally:
        Path(archivo.name).unlink(missing_ok=True)

    sufijo = ": mensaje enviado."
    enviados = [
        linea[: -len(sufijo)] for linea in _lineas(resultado.stdout) if linea.endswith(sufijo)
    ]
    if resultado.returncode == 0:
        return enviados

    errores = [linea.removeprefix("ERROR:").strip() for linea in _lineas(resultado.stderr)]
    motivo = "; ".join(errores) or _MOTIVOS.get(
        resultado.returncode, f"app_notification salió con {resultado.returncode}"
    )
    if enviados:
        motivo = f"enviado solo por {', '.join(enviados)}; {motivo}"
    raise AvisoError(motivo)
