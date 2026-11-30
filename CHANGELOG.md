# Registro de cambios

Versiones con [SemVer](https://semver.org/lang/es/) (`MAYOR.MENOR.PARCHE`), marcadas en
git con el tag `vX.Y.Z`. La versión vigente está en `pyproject.toml`.

## [1.2.0] - 2026-11-30

### Cambiado
- El proceso se informa en una tabla con columnas alineadas, igual que api_blue 1.2.0:
  encabezado y una fila por día con fecha, estado y los números alineados a la derecha
  (leídas, nuevas, existían, salteadas, rechazadas). En `FALLÓ` y en los reintentos, el
  motivo va después del estado; un motivo largo se recorta con "…".
- La marca `AVISO` / `ERROR` ocupa siempre 7 lugares (en blanco para la información), así
  todos los mensajes empiezan en la misma columna. En el archivo, el nivel también tiene
  ancho fijo.
- En pantalla, las líneas con detalle técnico terminan en "(ver log)" en lugar de
  "(detalle en logs\divisas.log)", que las hacía pasar de 120 caracteres.

## [1.1.0] - 2026-11-30

### Cambiado
- Información del proceso más clara y en líneas cortas: una línea por día con su estado
  (`OK`, `FALLÓ`, `N RECHAZADAS`) y los conteos (leídas, nuevas, existían, salteadas), y
  un resumen final con los días que fallaron y el resultado.
- En pantalla, los avisos y errores llevan la marca `AVISO` / `ERROR` y el detalle
  técnico (traceback) queda solo en `logs\divisas.log`.
- Los errores se explican en una frase: HTTP 403 de xe.com (posible bloqueo), sin
  internet, xe.com no responde, página sin tabla, SQL Server inaccesible (con qué
  revisar: VPN o credencial).
- Se informa qué servidor SQL se probó y cuál respondió (sin VPN / con VPN).
- La fila ARS (moneda base) ya no se informa cada día; se sigue contando como salteada.
- `P3_ejecutar.bat` distingue el código 1 (algún día o fila falló) del 2 (error general).

### Corregido
- Una falla de acceso a xe.com (red, HTTP) ya no retrocede hasta 30 días buscando otra
  fecha: el día queda como fallido tras los reintentos. Antes podía hacer 93 descargas
  por día sin avisar, y con un corte momentáneo cargar en ese día la cotización de un
  día anterior. Retroceder de día queda solo para páginas sin tabla (feriados).

## [1.0.0] - 2026-11-30

Primera versión numerada. Junta todo lo hecho hasta la fecha.

### Agregado
- Carga diaria de la tabla de cotizaciones de xe.com (base ARS, o USD antes del
  16/11/2001) en `GJO_CCO.dbo.Divisas`, sin duplicar. Por defecto carga desde el día
  siguiente a la última fecha de la tabla hasta ayer.
- Tarea programada de Windows (`P6_tarea_programada.bat`): cada hora de 02:03 a 06:03 y
  de 18:03 a 23:03. Si una corrida ya salió bien, las siguientes del día no hacen nada.
- Log en `logs\divisas.log` y códigos de salida 0 (OK), 1 (alguna fecha o insert con
  error, se reintenta) y 2 (error general).
- URL de xe.com configurable en `config.txt` (`XE_URL`).
- Proyecto 100 % portable: Python 3.13 propio en `python\`, driver de SQL Server incluido
  en `mssql-python` y credencial cifrada en `credenciales\`. Lanzadores P1 a P7.
- Validación de cada fila de XE antes de insertar (cotización numérica que entre en
  `decimal(38,26)`, largo de `Simbolo` y `Divisa`); si no cumple, se saltea con aviso.
- Pruebas automáticas con pytest y revisión con ruff (`P5_verificar.bat`).
- Adopción de los estándares de `a_standards` 1.0.0, con tres excepciones registradas en
  `standards.lock.yaml` (SEC-014, PY-002 y SEC-017).

### Cambiado
- `requests` 2.32.3 → 2.33.1 (corrige CVE-2024-47081 y CVE-2026-25645, detectados con
  pip-audit).
- Lo de la versión no portable (`.venv`, pyodbc, macro de VPN, scripts G1–G4) pasó a
  `version_anterior\`.

### Corregido
- P1 borra los metadatos de la versión anterior de un paquete actualizado (con
  `--target`, pip los dejaba y pip-audit informaba la versión vieja).
