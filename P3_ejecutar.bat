@echo off
REM Archivo: api_divisas\P3_ejecutar.bat
REM Ejecuta la carga a mano con el Python portable.
REM Uso: P3_ejecutar.bat                          (desde la ultima fecha de la base hasta ayer)
REM      P3_ejecutar.bat 01/11/2026 10/11/2026    (rango manual, dd/mm/aaaa)

setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"
set "PYTHONHOME="
set "PYTHONPATH="
title API_DIVISAS - CARGA DE DIVISAS XE

if not exist "%~dp0python\python.exe" (
    echo ERROR: Falta la carpeta python\. Ejecute P1_armar_python_portable.bat
    pause
    exit /b 2
)

set "ARGS="
if not "%~1"=="" set "ARGS=--fecha-inicial %~1"
if not "%~2"=="" set "ARGS=%ARGS% --fecha-final %~2"

"%~dp0python\python.exe" -s -B "%~dp0main.py" %ARGS%
set "RESULTADO=%ERRORLEVEL%"

echo.
if "%RESULTADO%"=="0" echo CARGA FINALIZADA CORRECTAMENTE
if "%RESULTADO%"=="1" echo CARGA CON ERRORES: algun dia o fila fallo (ver AVISO/ERROR arriba y logs\divisas.log)
if "%RESULTADO%"=="2" echo NO SE COMPLETO LA CARGA: error general (ver ERROR arriba y logs\divisas.log)
pause
endlocal
exit /b %RESULTADO%
