# api_divisas — Instrucciones para agentes de IA

Este archivo es la fuente única de instrucciones para cualquier agente de IA
(Codex, Cursor, Claude Code u otros). Los adaptadores de cada herramienta
(p. ej. `CLAUDE.md`) solo lo referencian.

## 1. Estándares de desarrollo (leer antes de modificar código)

Este proyecto se rige por los estándares y las **versiones exactas** listados en
`standards.lock.yaml`.

1. Ubicá la carpeta de estándares, en este orden:
   1. la variable de entorno `A_STANDARDS_HOME`;
   2. `..\a_standards` (relativa a este proyecto);
   3. si no la encontrás o no tenés permiso de lectura, **detenete, informalo y pedí
      acceso**. No asumas el contenido de los estándares.
2. Leé cada documento fijado: `<a_standards>/standards/<id>/<versión>/STANDARD.md`.
3. Usá **solo esas versiones**. No apliques versiones más nuevas, aunque existan.
4. No modifiques `standards.lock.yaml` sin autorización explícita del dueño.
5. Las excepciones aprobadas están en la sección `exceptions` del lock.
6. Si detectás una buena práctica que no está en los estándares, **proponela**
   siguiendo `<a_standards>/AGENTS.md`. No la apliques como regla.
7. Para verificar el lock: `<a_standards>\standards.cmd check .`

Precedencia: convenciones de este archivo > estándar de framework o motor >
estándar de lenguaje > GENERAL. Las reglas OBLIGATORIAS de SECURITY solo se omiten
con una excepción registrada en el lock.

## 2. El proyecto

- **Qué es:** descarga la tabla diaria de cotizaciones de xe.com (base ARS, o USD antes
  de 2001-11-16) y la inserta en `GJO_CCO.dbo.Divisas` (SQL Server); la de base USD va a
  `GJO_CCO.dbo.DivisasUSD`. Sin duplicar
  (`WHERE NOT EXISTS` por Fecha, Fuente, Simbolo, Divisa). Por defecto carga desde el
  día siguiente a la última fecha de la tabla hasta ayer, más los días que falten en los
  últimos `REVISAR_HUECOS_DIAS` (60) días cargados.
- **Stack:** Python 3.13 portable (`python\`), mssql-python, requests, beautifulsoup4,
  SQL Server.
- **Ejecutar:** `P3_ejecutar.bat [desde] [hasta]` (fechas `dd/mm/aaaa`;
  = `python\python.exe -s -B main.py`). Automático: tarea de Windows
  `P6_tarea_programada.bat` (cada hora de 02 a 06 y de 18 a 23, minuto :03, con
  `--saltar-si-ok`).
- **Probar:** `python\python.exe -s -B main.py --probar-conexion` y una corrida corta
  idempotente: `P3_ejecutar.bat 28/11/2026 29/11/2026`. Pruebas automáticas y lint:
  `P5_verificar.bat` (pytest y ruff en `herramientas\`, configurados en `pyproject.toml`).
  Cada versión se anota en `CHANGELOG.md` y se marca con un tag `vX.Y.Z`.

## 3. Convenciones propias de este proyecto

- **Maestra de divisas** (2026-11-30): `dbo.DivisasMaster` (nombre vigente por
  Fuente + Simbolo) y `dbo.DivisasEvent` (alta, cambio de nombre, baja a los 30 días,
  reaparición, cambio de URL). Son **compartidas con api_blue**: no cambiar su estructura
  sin coordinar. `dbo.Divisas` se relaciona por (Fuente, Simbolo, Divisa) con
  `ON UPDATE CASCADE`: los nombres se cambian en la maestra, nunca en `Divisas`. Cada
  fila guarda además `DivisasMasterId` (obligatorio) y las mismas columnas que
  `DivisasBlue` (`TipoCotizacion`, `MonedaReferencia` USD hasta 15/11/2001 y ARS desde
  16/11/2001, `UnidadReferencia`, `CodigoMoneda`). La tabla `dbo.DivisasUSD` guarda lo
  que publica xe.com con base USD (dato original, no calculado), con la misma estructura;
  cada corrida carga las dos tablas (`--tabla`). Cada tabla guarda también su moneda base
  con valor 1 (ARS en `Divisas` desde 16/11/2001, USD en `DivisasUSD`). xe.com ya no publica RUB, IRR, CUP, KPW, BYN, CUC ni SYP en su
  historia: no borrar esas filas de `Divisas` (son la única copia). Los
  cambios de base van como scripts numerados en `sql\` (SQL-003).

- **100 % portable** (2026-11-30): todo corre con el Python de `python\` (se arma con
  `P1_armar_python_portable.bat`). No reintroducir `.venv`, el Python instalado, pyodbc
  ni el ODBC Driver del sistema. Los `.bat` usan `python\python.exe -s -B`.
- **Credencial SQL solo en `credenciales\sqlserver.xml`** (DPAPI, `P2_configurar.bat`).
  El código no lee nada del perfil del usuario. No borrar `~\.api_divisas` ni
  `~\.api_so`: los usan otros proyectos del dueño.
- **Servidor SQL:** el primero que responda de `config.txt`, primero sin VPN
  (`159.138.115.230`) y después con VPN (`CCODB-BI.ond.com.ar`).
- **URL de xe.com** configurable en `config.txt` (`XE_URL`, con `{base}` y `{fecha}`).
- **No eludir bloqueos de sitios** (403, tokens, anti-bots): buscar la fuente pública u
  oficial.
- **Tarea programada en modo Interactive** (no S4U): necesita la sesión iniciada para
  descifrar la credencial DPAPI y la VPN encendida.
- **Avisos al celular** (2026-12-06, igual que api_blue): solo en la tarea
  (`--saltar-si-ok`) y en las horas `AVISO_HORAS` de `config.txt` (06 y 23, último
  intento de cada franja), un mensaje si el código de salida no es 0. Si se cambia el
  horario de la tarea (`scripts\programar_tarea.ps1`), ajustar `AVISO_HORAS`. El envío lo
  hace el proyecto común **app_notification** (`APP_NOTIFICATION`, por defecto
  `..\app_notification`) por los canales de `AVISO_CANALES` (por defecto Telegram y
  WhatsApp): api_divisas no guarda tokens ni sesiones; solo decide cuándo avisar, qué
  decir y por qué canales.
- **Códigos de salida de `main.py`:** 0 OK, 1 alguna fecha o insert con error (se
  reintenta; no escribe `logs\ultima_ejecucion_ok.txt`), 2 error general.
- **Commits y push** los hace el agente en `main`, verificando que no entren
  `credenciales\`, `python\`, `dist\` ni logs (SEC-004). Formato GEN-016, en español:
  `tipo: descripción en imperativo` (`feat`, `fix`, `docs`, `refactor`, `test`,
  `chore`). Los scripts G1–G4 ya no se usan.
- Lo anterior a la versión portable está en `version_anterior\` (ver su `LEEME.md`):
  no se usa ni se mantiene.
- Mensajes, comentarios y documentación en español.

## 4. Fuera de alcance

- Las cotizaciones de rava, ámbito, BNA y BCP (`GJO_CCO.dbo.DivisasBlue`): son de otro
  proyecto (`api_blue`).
- La conexión de la VPN: la hace el dueño a mano.
- Cambiar la tabla `Divisas` o su criterio de no duplicar sin pedido explícito.
