@echo off
REM Archivo: api_divisas\P6_tarea_programada.bat
REM Uso: P6_tarea_programada.bat [estado|registrar|quitar|ejecutar]   (por defecto: estado)

setlocal

cd /d "%~dp0"

title API_DIVISAS - TAREA PROGRAMADA

echo ============================================================
echo   API_DIVISAS - TAREA PROGRAMADA (02-06 y 18-23 hs, cada 1 hora, minuto :03)
echo ============================================================
echo.

set "ACCION=%~1"
if "%ACCION%"=="" set "ACCION=estado"

if /i "%ACCION%"=="estado"    set "PARAM=-Estado"
if /i "%ACCION%"=="registrar" set "PARAM=-Registrar"
if /i "%ACCION%"=="quitar"    set "PARAM=-Quitar"

if /i "%ACCION%"=="ejecutar" (
    powershell.exe -NoProfile -Command "Start-ScheduledTask -TaskName 'api_divisas - Carga diaria de divisas XE'"
    if errorlevel 1 goto :error
    echo Tarea lanzada. Ver el resultado en logs\divisas.log
    goto :fin
)

if not defined PARAM (
    echo Accion no valida: %ACCION%
    echo Opciones: estado, registrar, quitar, ejecutar
    goto :error
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\programar_tarea.ps1" %PARAM%
if errorlevel 1 goto :error

:fin
echo.
pause
endlocal
exit /b 0

:error
echo.
echo ============================================================
echo   ERROR
echo ============================================================
echo.
pause
endlocal
exit /b 1
