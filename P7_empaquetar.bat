@echo off
REM Archivo: api_divisas\P7_empaquetar.bat
REM Arma dist\api_divisas\ y un .zip portable para instalar en otra PC
REM (sin credenciales ni logs). Ver LEEME_INSTALACION.txt.

setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"
set "PYTHONHOME="
set "PYTHONPATH="

if not exist "%~dp0python\python.exe" (
    echo ERROR: Falta la carpeta python\. Ejecute P1_armar_python_portable.bat
    pause
    exit /b 2
)

"%~dp0python\python.exe" -s -B "%~dp0scripts\empaquetar.py"
set "RESULTADO=%ERRORLEVEL%"
pause
endlocal
exit /b %RESULTADO%
