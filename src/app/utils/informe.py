"""Formato de las líneas que informan el proceso: una tabla con una fila por día.

Todas las columnas tienen ancho fijo, para que en pantalla queden alineadas
bajo el encabezado (igual que api_blue 1.2.0):

    fecha       estado      leídas nuevas existían salteadas rechazadas
    28/11/2026  OK             186      0      185         1          0
    29/11/2026  FALLÓ       xe.com respondió HTTP 403 (¿bloqueo?), tras 3 intentos
"""

from __future__ import annotations

from datetime import date

ANCHO_FECHA = 10  # dd/mm/aaaa
ANCHO_ESTADO = 11  # CON ERRORES, intento 1/3
COLUMNAS_NUMEROS = (
    ("leídas", 6),
    ("nuevas", 6),
    ("existían", 8),
    ("salteadas", 9),
    ("rechazadas", 10),
)
# Largo máximo del texto libre (motivo de un error) en una línea.
ANCHO_DETALLE = 64


def fmt_fecha(d: date) -> str:
    """Fecha como la escribe el usuario (dd/mm/aaaa)."""
    return d.strftime("%d/%m/%Y")


def recortar(texto: str, ancho: int) -> str:
    """Recorta con "…" lo que no entra en la columna."""
    return texto if len(texto) <= ancho else texto[: ancho - 1] + "…"


def con_estado(primera: str, estado: str, resto: str = "") -> str:
    """Fila de la tabla: primera columna, estado y el resto (números o un motivo)."""
    return f"{primera:<{ANCHO_FECHA}}  {estado:<{ANCHO_ESTADO}}  {resto}".rstrip()


def encabezado_dias() -> str:
    numeros = " ".join(f"{titulo:>{ancho}}" for titulo, ancho in COLUMNAS_NUMEROS)
    return con_estado("fecha", "estado", numeros)


def linea_dia(
    dia: date, leidas: int, nuevas: int, existian: int, salteadas: int, rechazadas: int
) -> str:
    """Día leído: OK, o CON ERRORES si la base rechazó alguna fila."""
    valores = (leidas, nuevas, existian, salteadas, rechazadas)
    numeros = " ".join(
        f"{valor:>{ancho}}" for valor, (_t, ancho) in zip(valores, COLUMNAS_NUMEROS, strict=True)
    )
    return con_estado(fmt_fecha(dia), "CON ERRORES" if rechazadas else "OK", numeros)


def linea_detalle(dia: date, estado: str, detalle: str) -> str:
    """Fila con un texto en lugar de números (falla, reintento, aviso)."""
    return con_estado(fmt_fecha(dia), estado, recortar(detalle, ANCHO_DETALLE))
