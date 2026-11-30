@echo off
REM Archivo: api_divisas\P1_armar_python_portable.bat
REM Arma la carpeta python\ (Python portable con las dependencias) o, si ya existe,
REM actualiza las dependencias de requirements.txt usando ese mismo Python.
REM Solo para armar python\ por primera vez hace falta un Python 3.13 en la PC
REM (lanzador "py"). En las demas PC python\ ya viene incluido.

setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"
set "PYTHONHOME="
set "PYTHONPATH="
title API_DIVISAS - PYTHON PORTABLE

echo ============================================================
echo   API_DIVISAS - ARMAR / ACTUALIZAR PYTHON PORTABLE
echo ============================================================
echo.

if exist "%~dp0python\python.exe" (
    "%~dp0python\python.exe" -s -B "%~dp0scripts\armar_python_portable.py"
    goto :resultado
)

where py >nul 2>nul
if errorlevel 1 (
    echo ERROR: No existe python\ y no hay un Python 3.13 en esta PC para armarlo.
    echo Copie la carpeta python\ desde un paquete ya armado.
    goto :error
)
py -3.13 -s -B "%~dp0scripts\armar_python_portable.py"

:resultado
if errorlevel 1 goto :error
echo.
pause
endlocal
exit /b 0

:error
echo.
echo ============================================================
echo   ERROR
echo ============================================================
pause
endlocal
exit /b 1
