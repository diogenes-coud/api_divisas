"""Arma dist\\api_divisas\\ y un .zip para instalar api_divisas en otra PC (100 % portable).

Uso: P7_empaquetar.bat

Incluye python\\ (Python 3.13 + dependencias, con el driver de SQL Server dentro de
mssql-python), el código, config.txt, los .bat P1-P7 y la documentación.
No incluye: credenciales, logs, .venv, .git, version_anterior, cachés ni los scripts
de git (G*). En la otra PC solo hay que ejecutar P2_configurar.bat.
"""

from __future__ import annotations

import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = ROOT.name
OUT = ROOT / "dist" / NAME

FILES = [
    "main.py",
    "config.txt",
    "requirements.txt",
    "README.md",
    "CHANGELOG.md",
    "LEEME_INSTALACION.txt",
    "P1_armar_python_portable.bat",
    "P2_configurar.bat",
    "P3_ejecutar.bat",
    "P4_abrir_consola.bat",
    "P6_tarea_programada.bat",
    "P7_empaquetar.bat",
]
DIRS = ["src", "scripts", "sql", "python"]
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")


def main() -> int:
    if not (ROOT / "python" / "python.exe").is_file():
        raise SystemExit("Falta python\\. Ejecutar primero P1_armar_python_portable.bat")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for name in FILES:
        if (ROOT / name).is_file():
            shutil.copy2(ROOT / name, OUT / name)
    for name in DIRS:
        # python\ conserva sus .pyc precompilados (arranque más rápido); el resto no.
        shutil.copytree(ROOT / name, OUT / name, ignore=None if name == "python" else IGNORE)

    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    zip_path = OUT.parent / f"{NAME}_portable_{stamp}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(OUT.rglob("*")):
            if path.is_file():
                zf.write(path, Path(NAME) / path.relative_to(OUT))
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file()) / 1024 / 1024
    print(f"OK - Carpeta: {OUT}  ({size:.0f} MB)")
    print(f"OK - Zip:     {zip_path}  ({zip_path.stat().st_size / 1024 / 1024:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
