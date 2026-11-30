"""Arma (o actualiza) el Python portable del proyecto en la carpeta python\\.

Uso (P1_armar_python_portable.bat):
  * Si python\\ NO existe: hace falta un Python 3.13 en esta PC solo esta vez.
    Se copia lo mínimo (sin pruebas, documentación, IDLE ni tkinter) y se instalan
    las dependencias de requirements.txt + pip dentro de python\\Lib\\site-packages.
  * Si python\\ ya existe: lo usa a él mismo para actualizar las dependencias
    (no hace falta ningún Python instalado).

El resultado no depende de nada instalado en la PC: ni Python, ni el ODBC Driver
(mssql-python trae el driver de SQL Server adentro), ni permisos de administrador.
"""

from __future__ import annotations

import compileall
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "python"
REQ = ROOT / "requirements.txt"
VERSION = (3, 13)

PY_FILES = [
    "python.exe",
    "pythonw.exe",
    "python3.dll",
    f"python3{VERSION[1]}.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
    "LICENSE.txt",
]
PY_LIB_SKIP = {
    "test",
    "idlelib",
    "tkinter",
    "turtledemo",
    "site-packages",
    "ensurepip",
    "__pycache__",
    "turtle.py",
}
PY_DLL_SKIP = ("_tkinter", "tcl", "tk")


def _pip_target(python: Path, site: Path, extra: list[str]) -> None:
    subprocess.run(
        [
            str(python),
            "-s",
            "-m",
            "pip",
            "install",
            "-r",
            str(REQ),
            "pip",
            "--target",
            str(site),
            "--upgrade",
            "--no-compile",
            "-q",
            "--disable-pip-version-check",
            *extra,
        ],
        check=True,
    )
    shutil.rmtree(site / "bin", ignore_errors=True)  # lanzadores .exe que no se usan
    _borrar_metadatos_viejos(site)


def _borrar_metadatos_viejos(site: Path) -> None:
    """Borra el *.dist-info de la versión anterior de un paquete actualizado.

    Con --target, pip reemplaza el código del paquete pero deja la carpeta
    <paquete>-<versión vieja>.dist-info. Esa carpeta hace que pip-audit (y
    pip list) informen la versión vieja. Se conserva la más reciente.
    """
    por_paquete: dict[str, list[Path]] = {}
    for d in site.glob("*.dist-info"):
        nombre = d.name[: -len(".dist-info")].rsplit("-", 1)[0].lower().replace("-", "_")
        por_paquete.setdefault(nombre, []).append(d)
    for carpetas in por_paquete.values():
        if len(carpetas) > 1:
            carpetas.sort(key=lambda p: p.stat().st_mtime)
            for vieja in carpetas[:-1]:
                print(f"Borrando metadatos viejos: {vieja.name}")
                shutil.rmtree(vieja)


def armar() -> None:
    if sys.version_info[:2] != VERSION:
        raise SystemExit(
            f"Para armar python\\ hace falta Python {VERSION[0]}.{VERSION[1]} "
            f"(se está usando {sys.version.split()[0]})."
        )
    base = Path(sys.base_prefix)
    print(f"Copiando Python {sys.version.split()[0]} desde {base} ...")
    DEST.mkdir(parents=True)
    for name in PY_FILES:
        if (base / name).is_file():
            shutil.copy2(base / name, DEST / name)
    shutil.copytree(
        base / "DLLs",
        DEST / "DLLs",
        ignore=lambda _d, names: [n for n in names if n.lower().startswith(PY_DLL_SKIP)],
    )
    shutil.copytree(
        base / "Lib",
        DEST / "Lib",
        ignore=lambda d, names: [
            n for n in names if (Path(d) == base / "Lib" and n in PY_LIB_SKIP) or n == "__pycache__"
        ],
    )
    site = DEST / "Lib" / "site-packages"
    site.mkdir()
    print("Instalando dependencias en python\\Lib\\site-packages ...")
    _pip_target(
        Path(sys.executable),
        site,
        [
            "--only-binary=:all:",
            "--platform",
            "win_amd64",
            "--python-version",
            f"{VERSION[0]}.{VERSION[1]}",
            "--implementation",
            "cp",
        ],
    )
    print("Precompilando ...")
    compileall.compile_dir(str(DEST / "Lib"), quiet=1, workers=0)


def actualizar() -> None:
    print("python\\ ya existe: actualizando dependencias con el Python portable ...")
    _pip_target(DEST / "python.exe", DEST / "Lib" / "site-packages", [])


def main() -> int:
    if (DEST / "python.exe").is_file():
        if Path(sys.executable).resolve().parent != DEST.resolve():
            # Se llamó con otro Python: delegar en el portable.
            return subprocess.run([str(DEST / "python.exe"), "-s", __file__]).returncode
        actualizar()
    else:
        if DEST.exists():
            shutil.rmtree(DEST)
        armar()
    out = subprocess.run(
        [
            str(DEST / "python.exe"),
            "-s",
            "-c",
            "import sys, mssql_python, requests, bs4; print(sys.version.split()[0])",
        ],
        capture_output=True,
        text=True,
    )
    if out.returncode != 0:
        print(out.stderr)
        raise SystemExit("El Python portable no quedó bien armado.")
    size = sum(p.stat().st_size for p in DEST.rglob("*") if p.is_file()) / 1024 / 1024
    print(f"OK - Python portable {out.stdout.strip()} en {DEST} ({size:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
