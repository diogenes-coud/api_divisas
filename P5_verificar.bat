@echo off
REM Archivo: api_divisas\P5_verificar.bat
REM Verificacion del codigo (solo desarrollo): ruff (lint y formato) y pytest.
REM La primera vez instala pytest y ruff (requirements-dev.txt) en herramientas\
REM con el Python portable. herramientas\ no va a git ni al paquete de P7.
REM
REM Uso:
REM   P5_verificar.bat              revisa sin cambiar nada
REM   P5_verificar.bat corregir     ruff corrige lo automatico y da formato
REM   P5_verificar.bat instalar     reinstala las herramientas

setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"
set "PYTHONHOME="
set "PYTHONPATH=%~dp0herramientas"
set "PY=%~dp0python\python.exe"
set "RUFF=%~dp0herramientas\bin\ruff.exe"
set "FALLO=0"
title API_DIVISAS - VERIFICAR

if not exist "%PY%" (
    echo ERROR: No existe python\. Ejecutar primero P1_armar_python_portable.bat.
    goto :error
)

if /i "%~1"=="instalar" goto :instalar
if not exist "%RUFF%" goto :instalar
goto :verificar

:instalar
echo Instalando pytest y ruff en herramientas\ ...
"%PY%" -s -B -m pip install -r requirements-dev.txt --target herramientas --upgrade --no-compile -q --disable-pip-version-check
if errorlevel 1 goto :error

:verificar
echo.
echo ===== ruff check
if /i "%~1"=="corregir" (
    "%RUFF%" check . --fix
) else (
    "%RUFF%" check .
)
if errorlevel 1 set "FALLO=1"

echo.
echo ===== ruff format
if /i "%~1"=="corregir" (
    "%RUFF%" format .
) else (
    "%RUFF%" format . --check
)
if errorlevel 1 set "FALLO=1"

echo.
echo ===== pytest
"%PY%" -s -B -m pytest
if errorlevel 1 set "FALLO=1"

echo.
if "%FALLO%"=="1" goto :error
echo ============================================================
echo   VERIFICACION OK
echo ============================================================
pause
endlocal
exit /b 0

:error
echo ============================================================
echo   HAY ERRORES (ver arriba)
echo ============================================================
pause
endlocal
exit /b 1
