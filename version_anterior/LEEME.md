# Versión anterior (no portable)

Archivos de la versión que dependía del Python instalado en la PC (`.venv`, `py`),
de OneDrive (`E:\onedrive\Python\EnvConfigs`), del "ODBC Driver 17 for SQL Server"
(pyodbc), de la credencial en el perfil del usuario (`~\.api_divisas`, `~\.api_so`) y
de la macro de VPN con FortiClient + pywinauto.

Se conservan solo como referencia. **No se usan**: el proyecto corre con el
Python portable de la carpeta `python\` (ver `README.md` y `LEEME_INSTALACION.txt`).

| Archivo | Reemplazo |
| --- | --- |
| P1_setup_entorno.bat / P1_init_project.ps1 | P1_armar_python_portable.bat |
| P2/P3 credenciales (~\.api_so, ~\.api_divisas) | P2_configurar.bat (credenciales\ en la carpeta) |
| P4_abrir_entorno.bat / P4_open_env.ps1 / abrir_entorno.bat | P4_abrir_consola.bat |
| P5_vpn_macro.bat, src/vpn_fortytoken.py, forty_ui_macro_*.json | La VPN se conecta a mano |
| G1–G4 (sync con GitHub, instalaban git con winget) | Los commits y el push los maneja Claude Code |
| .venv (no está en git) | python\ (Python portable; un venv no se puede reubicar) |
| pyodbc + ODBC Driver 17 | mssql-python (trae el driver ODBC 18 adentro) |
