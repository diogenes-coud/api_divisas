from __future__ import annotations

import logging
import os
import re
import socket
import subprocess
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DbSettings:
    server: str
    database: str
    user: str
    password: str
    encrypt: str = "yes"
    # "yes" por excepción SEC-017 (ver standards.lock.yaml): el certificado del
    # servidor no es de una entidad de confianza y con "no" no conecta.
    trust_server_certificate: str = "yes"


def _parse_key_value_config(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    if not path.exists():
        return data

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        data[key.strip()] = value.strip()
    return data


def _parse_sqlserver_candidates(project_config: Path) -> list[tuple[str, bool]]:
    candidates: list[tuple[str, bool]] = []
    if not project_config.exists():
        return candidates

    pattern = re.compile(r"^sqlserver\s*:\s*([^,]+)\s*,\s*(true|false)\s*$", re.IGNORECASE)
    for raw in project_config.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = pattern.match(line)
        if not match:
            continue
        server = match.group(1).strip().strip('"').strip("'")
        requires_vpn = match.group(2).lower() == "true"
        candidates.append((server, requires_vpn))

    candidates.sort(key=lambda item: (item[1], item[0]))
    return candidates


def credential_paths(base_dir: Path) -> list[Path]:
    r"""Dónde está la credencial de SQL Server: solo dentro del proyecto.

    credenciales\sqlserver.xml (la crea P2_configurar.bat). Es un archivo
    Export-Clixml cifrado con DPAPI: solo sirve para el usuario de Windows que
    lo creó, en esa PC. No se lee nada del perfil del usuario (~\.api_divisas,
    ~\.api_so): P2 puede importar esas credenciales viejas una sola vez.
    """
    return [base_dir / "credenciales" / "sqlserver.xml"]


def _load_credentials_from_windows_store(base_dir: Path) -> tuple[str | None, str | None]:
    cred_path = next((p for p in credential_paths(base_dir) if p.is_file()), None)
    if cred_path is None:
        return None, None

    ruta = str(cred_path).replace("'", "''")
    ps_script = (
        f"$c=Import-Clixml -LiteralPath '{ruta}';"
        "Write-Output $c.UserName;"
        "Write-Output $c.GetNetworkCredential().Password"
    )

    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        # Sin credencial se informa después con un mensaje claro
        # (read_db_settings_from_env: "Ejecutar P2_configurar.bat").
        return None, None

    if result.returncode != 0:
        return None, None

    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if len(lines) < 2:
        return None, None
    return lines[0], lines[1]


def _servidor_responde(server: str, timeout: float = 3.0) -> bool:
    """Prueba si el puerto de SQL Server acepta conexiones TCP."""
    host, _, port = server.partition(",")
    try:
        with socket.create_connection((host.strip(), int(port.strip() or 1433)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def bootstrap_db_environment(base_dir: Path) -> None:
    # Todo sale de la carpeta del proyecto (portable): config.txt y credenciales\.
    # No se lee nada del perfil del usuario (~\.api_divisas, ~\.api_so).
    local_cfg = _parse_key_value_config(base_dir / "config.txt")

    if not os.getenv("DB_SERVER"):
        candidates = _parse_sqlserver_candidates(base_dir / "config.txt")
        if candidates:
            # Se usa el primer servidor que responda; si ninguno responde,
            # se deja el primero para que el error de conexión sea claro.
            elegido = None
            for server, requires_vpn in candidates:
                via = "con VPN" if requires_vpn else "sin VPN"
                if _servidor_responde(server):
                    elegido = (server, requires_vpn)
                    break
                logger.info(f"Servidor SQL {server} ({via}): no responde, se prueba el siguiente")
            if elegido is None:
                logger.warning("Ningún servidor SQL responde en el puerto 1433 (¿VPN apagada?)")
                elegido = candidates[0]
            os.environ["DB_SERVER"] = elegido[0]
            os.environ["DB_REQUIRES_VPN"] = "true" if elegido[1] else "false"
        elif local_cfg.get("DB_SERVER"):
            os.environ["DB_SERVER"] = local_cfg["DB_SERVER"]

    if not os.getenv("DB_DATABASE"):
        os.environ["DB_DATABASE"] = local_cfg.get("DB_DATABASE", "GJO_CCO")

    if not os.getenv("DB_USER") or not os.getenv("DB_PASSWORD"):
        user, password = _load_credentials_from_windows_store(base_dir)
        if user and not os.getenv("DB_USER"):
            os.environ["DB_USER"] = user
        if password and not os.getenv("DB_PASSWORD"):
            os.environ["DB_PASSWORD"] = password


def read_db_settings_from_env() -> DbSettings:
    """Datos de conexión ya resueltos por bootstrap_db_environment, validados."""
    server = os.getenv("DB_SERVER")
    database = os.getenv("DB_DATABASE", "GJO_CCO")
    user = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")

    missing = [
        key
        for key, value in {
            "DB_SERVER": server,
            "DB_USER": user,
            "DB_PASSWORD": password,
        }.items()
        if not value
    ]

    if missing:
        detalle = ", ".join(missing)
        if "DB_USER" in missing or "DB_PASSWORD" in missing:
            raise OSError(
                f"Falta la credencial de SQL Server ({detalle}): no existe "
                "credenciales\\sqlserver.xml o no es de este usuario/PC. "
                "Ejecutar P2_configurar.bat."
            )
        raise OSError(f"Faltan datos de conexión: {detalle}")

    return DbSettings(
        server=server,
        database=database,
        user=user,
        password=password,
        encrypt=os.getenv("DB_ENCRYPT", "yes"),
        trust_server_certificate=os.getenv("DB_TRUST_SERVER_CERTIFICATE", "yes"),
    )
