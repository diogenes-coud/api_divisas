@echo off
REM Archivo: api_divisas\P2_configurar.bat
REM Guarda la credencial de SQL Server (cifrada para este usuario en esta PC,
REM en credenciales\sqlserver.xml) y prueba la conexion. No requiere administrador.
REM Se puede volver a ejecutar sin romper nada.

setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"
set "PYTHONHOME="
set "PYTHONPATH="
title API_DIVISAS - CONFIGURACION

echo ============================================================
echo   API_DIVISAS - CONFIGURACION (credencial SQL Server)
echo ============================================================
echo.

if not exist "%~dp0python\python.exe" (
    echo ERROR: Falta la carpeta python\. Copie la carpeta completa del paquete
    echo o ejecute P1_armar_python_portable.bat
    goto :error
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\configurar_credenciales.ps1"
if errorlevel 1 goto :error

echo.
echo Probando conexion a SQL Server (primero 159.138.115.230 directo, despues CCODB-BI por VPN)...
"%~dp0python\python.exe" -s -B "%~dp0main.py" --probar-conexion
if errorlevel 1 goto :error

echo.
echo ============================================================
echo   CONFIGURACION OK. Siguiente paso: P6_tarea_programada.bat registrar
echo ============================================================
pause
endlocal
exit /b 0

:error
echo.
echo ============================================================
echo   LA CONFIGURACION NO SE COMPLETO
echo ============================================================
pause
endlocal
exit /b 1
