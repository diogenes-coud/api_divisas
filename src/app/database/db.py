"""Conexión a SQL Server con mssql-python (de Microsoft).

mssql-python trae el driver ODBC 18 dentro del paquete de Python: la PC no
necesita instalar el "ODBC Driver for SQL Server" ni permisos de
administrador. Esto permite que el proyecto sea portable.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

import mssql_python

from src.app.config.env import DbSettings

Connection = mssql_python.Connection

APP_NAME = "api_divisas"


def describir_error_sql(exc: Exception | str, largo: int = 110) -> str:
    """Error de SQL Server en una línea corta, sin los prefijos técnicos del driver."""
    texto = " ".join(str(exc).split())
    if "DDBC Error:" in texto:  # mssql-python: "Driver Error: ...; DDBC Error: <el real>"
        texto = texto.split("DDBC Error:", 1)[1]
    texto = re.sub(
        r"\[Microsoft\]|\[ODBC Driver [^\]]*\]|\[SQL Server\]|TCP Provider:|SQL Server Network "
        r"Interfaces:",
        "",
        texto,
    ).strip()
    return texto if len(texto) <= largo else texto[: largo - 3] + "..."


def pista_conexion(exc: Exception) -> str:
    """Qué revisar cuando no se puede conectar a SQL Server."""
    texto = str(exc).lower()
    if "login failed" in texto or "error de inicio de sesión" in texto or "18456" in texto:
        return "usuario o clave rechazados: revisar con P2_configurar.bat"
    return "¿VPN encendida? ¿servidor correcto en config.txt?"


def _odbc_value(value: str) -> str:
    # Entre llaves, una '}' se escapa duplicándola (regla de cadenas ODBC).
    return "{" + value.replace("}", "}}") + "}"


def connect(db: DbSettings) -> Connection:
    # TrustServerCertificate=yes por defecto: el certificado del servidor no es
    # de una entidad de confianza y con "no" no conecta (igual que api_blue).
    conn_str = (
        f"SERVER={db.server};"
        f"DATABASE={_odbc_value(db.database)};"
        f"UID={_odbc_value(db.user)};"
        f"PWD={_odbc_value(db.password)};"
        f"Encrypt={db.encrypt};"
        f"TrustServerCertificate={db.trust_server_certificate};"
        f"APP={APP_NAME};"
    )
    conn = mssql_python.connect(conn_str, timeout=30, autocommit=False)
    conn.timeout = 30
    return conn


insert_report: list[dict[str, str]] = []

# Resultado de safe_execute_insert.
NUEVA = "nueva"  # se insertó
EXISTENTE = "existente"  # ya estaba en la tabla (no se duplica)
RECHAZADA = "rechazada"  # SQL Server dio error


def safe_execute_insert(cursor, sql: str, params: tuple, row_ref: str | int) -> str:
    try:
        cursor.execute(sql, params)
        affected = cursor.rowcount if cursor.rowcount is not None else 0
        if affected > 0:
            insert_report.append(
                {
                    "row": str(row_ref),
                    "status": "INSERTED",
                    "detail": "Insert ejecutado correctamente",
                }
            )
            return NUEVA

        insert_report.append(
            {
                "row": str(row_ref),
                "status": "NOT_INSERTED",
                "detail": "Registro ya existente (omitido por condición)",
            }
        )
        return EXISTENTE
    except mssql_python.Error as exc:
        # Solo errores de la base (dato rechazado, conversión, conexión): se
        # registran y la corrida termina con código 1. Un error de programación
        # no se atrapa acá y corta la ejecución con su causa (código 2).
        insert_report.append(
            {
                "row": str(row_ref),
                "status": "NOT_INSERTED",
                "detail": str(exc),
            }
        )
        return RECHAZADA


def calcular_faltantes(cargadas: set[date], desde: date, hasta: date) -> list[date]:
    """Días entre desde y hasta (inclusive) que no están en cargadas."""
    faltan = []
    dia = desde
    while dia <= hasta:
        if dia not in cargadas:
            faltan.append(dia)
        dia += timedelta(days=1)
    return faltan


# Tablas de cotizaciones de XE (nombres fijos: nunca vienen de un dato externo).
_TABLAS = {"Divisas": "Divisas", "DivisasUSD": "DivisasUSD"}


def dias_faltantes(
    conn: Connection, desde: date, hasta: date, tabla: str = "Divisas"
) -> list[date]:
    """Días sin ninguna cotización en la tabla (dbo.Divisas o dbo.DivisasUSD).

    xe.com tiene tabla todos los días (y si no, se usa la del día anterior), así que
    un día sin filas es un día que falló y quedó atrás de la última fecha cargada.
    """
    cursor = conn.cursor()
    # NOLOCK justificado (MSS-012): otra sesión bloquea dbo.Divisas a ratos y esta
    # consulta tardaba de 2 a 48 s (con NOLOCK, 3 a 5 s). Tolera lecturas inconsistentes:
    # en el peor caso pide un día que ya estaba (el INSERT no duplica) o encuentra el
    # hueco en la corrida siguiente.
    cursor.execute(
        f"SELECT DISTINCT Fecha FROM GJO_CCO.dbo.{_TABLAS[tabla]} WITH (NOLOCK) "
        "WHERE Fecha BETWEEN ? AND ?",
        (desde, hasta),
    )
    cargadas = {
        r[0] if isinstance(r[0], date) else date.fromisoformat(str(r[0])[:10])
        for r in cursor.fetchall()
    }
    cursor.close()
    return calcular_faltantes(cargadas, desde, hasta)


def get_last_divisas_date(conn: Connection, tabla: str = "Divisas") -> date | None:
    sql = f"""
    SELECT TOP (1) [Fecha]
    FROM [GJO_CCO].[dbo].[{_TABLAS[tabla]}]
    ORDER BY [Fecha] DESC
    """.strip()
    cursor = conn.cursor()
    cursor.execute(sql)
    row = cursor.fetchone()
    cursor.close()

    if not row or row[0] is None:
        return None

    raw = row[0]
    if isinstance(raw, date):
        return raw
    if isinstance(raw, datetime):
        return raw.date()
    return datetime.strptime(str(raw), "%Y-%m-%d").date()
