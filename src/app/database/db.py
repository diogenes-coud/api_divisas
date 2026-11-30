"""Conexión a SQL Server con mssql-python (de Microsoft).

mssql-python trae el driver ODBC 18 dentro del paquete de Python: la PC no
necesita instalar el "ODBC Driver for SQL Server" ni permisos de
administrador. Esto permite que el proyecto sea portable.
"""

from __future__ import annotations

from datetime import date, datetime

import mssql_python

from src.app.config.env import DbSettings

Connection = mssql_python.Connection

APP_NAME = "api_divisas"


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


def safe_execute_insert(cursor, sql: str, params: tuple, row_ref: str | int) -> bool:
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
            return True

        insert_report.append(
            {
                "row": str(row_ref),
                "status": "NOT_INSERTED",
                "detail": "Registro ya existente (omitido por condición)",
            }
        )
        return False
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
        return False


def get_last_divisas_date(conn: Connection) -> date | None:
    sql = """
    SELECT TOP (1) [Fecha]
    FROM [GJO_CCO].[dbo].[Divisas]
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
