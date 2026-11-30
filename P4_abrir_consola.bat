@echo off
REM Archivo: api_divisas\P4_abrir_consola.bat
REM Abre una consola con el Python portable del proyecto (python\) primero en el PATH.
REM Dentro de la consola: python main.py, python -m pip list, etc.

cd /d "%~dp0"
if not exist "%~dp0python\python.exe" (
    echo ERROR: Falta la carpeta python\. Ejecute P1_armar_python_portable.bat
    pause
    exit /b 2
)

start "API_DIVISAS - Python portable" cmd /k "chcp 65001 >nul & set PYTHONHOME=& set PYTHONPATH=& set PYTHONNOUSERSITE=1& set PYTHONDONTWRITEBYTECODE=1& set PYTHONIOENCODING=utf-8& set PATH=%~dp0python;%PATH%& python --version & echo Python portable de %~dp0python"
