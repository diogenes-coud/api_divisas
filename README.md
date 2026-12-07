# api_divisas

Carga histórica de cotizaciones desde XE (xe.com) hacia SQL Server
(`GJO_CCO.dbo.Divisas`), migrada desde macro VBA.

## Requisitos

- Windows 10/11 de 64 bits (no hace falta instalar nada ni ser administrador).
- Python 3.13 portable en `python\` (lo arma `P1_armar_python_portable.bat`; la primera
  vez necesita `py -3.13` en la PC donde se arma). Dependencias fijas en `requirements.txt`.
- SQL Server 2017 (14.0), nivel de compatibilidad 140, base `GJO_CCO`. Acceso de red al
  puerto 1433 directo o por VPN (ver [Conexión a SQL Server](#conexión-a-sql-server)).
- Acceso a internet a xe.com.

## Instalación

1. `P1_armar_python_portable.bat` (o descomprimir el paquete de `P7_empaquetar.bat`, que
   ya trae `python\`; ver `LEEME_INSTALACION.txt`).
2. `P2_configurar.bat`: guarda la credencial de SQL Server y prueba la conexión.
3. `P6_tarea_programada.bat registrar`: carga automática diaria.

## Seguridad

- La credencial de SQL Server **no está en el código ni en `config.txt`**: se guarda en
  `credenciales\sqlserver.xml` con `Export-Clixml` (cifrado DPAPI de Windows; solo la
  puede leer el mismo usuario en la misma PC). Reemplaza al `.env` de la regla SEC-002.
  `credenciales\`, `python\`, `dist\`, logs y certificados (`*.pem`, `*.key`) están en
  `.gitignore`.
- El log no registra la clave (solo el servidor, la base y el usuario).
- api_divisas no guarda el token de Telegram, la sesión de WhatsApp ni la cuenta de
  correo: los avisos los manda `app_notification`, que los tiene en su propia carpeta. Los
  mensajes llevan el nombre de la PC y el texto de los errores, nunca credenciales.
- Los datos se insertan con parámetros (`?`), nunca armando el SQL con texto. Antes de
  insertar se valida que la cotización sea numérica y entre en `decimal(38,26)` y el largo
  de `Simbolo` (10) y `Divisa` (50); si no, la fila se saltea con un aviso `[WARNING]`.
- Excepciones aprobadas a los estándares (detalle en `standards.lock.yaml`): login
  personal en lugar de uno propio del proyecto (SEC-014), Python portable en lugar de
  `.venv` (PY-002) y `TrustServerCertificate=yes` porque el certificado del servidor no es
  de una entidad de confianza (SEC-017).

## Estándares

Se rige por los estándares de `a_standards` fijados en `standards.lock.yaml` (general,
security, python, sql y sqlserver 1.0.0). Instrucciones para agentes de IA en `AGENTS.md`.

## Portable

El proyecto es **100 % portable**: corre en cualquier PC con Windows 10/11 de 64 bits
sin instalar Python, sin el ODBC Driver de SQL Server y sin permisos de administrador.

- `python\` es el Python 3.13 del proyecto con sus dependencias (se arma con P1; no va
  a git). El driver de SQL Server viene dentro de `mssql-python`.
- La credencial de SQL Server se guarda en `credenciales\sqlserver.xml` (cifrada con
  DPAPI: solo sirve para ese usuario de Windows en esa PC; no va a git).
- Todos los lanzadores usan `python\python.exe -s -B` (ignora paquetes de la PC y no
  crea `__pycache__`).

| Lanzador | Qué hace |
| --- | --- |
| `P1_armar_python_portable.bat` | Arma `python\` (la primera vez usa `py -3.13`) o actualiza sus dependencias |
| `P2_configurar.bat` | Guarda la credencial de SQL Server y prueba la conexión |
| `P3_ejecutar.bat [desde] [hasta]` | Carga manual (fechas `dd/mm/aaaa`; sin fechas: desde la última de la base hasta ayer) |
| `P4_abrir_consola.bat` | Consola con el Python portable primero en el PATH |
| `P5_verificar.bat [corregir\|instalar]` | Solo desarrollo: ruff (lint y formato) y pytest (ver [Desarrollo](#desarrollo)) |
| `P6_tarea_programada.bat [estado\|registrar\|quitar\|ejecutar]` | Tarea de Windows: cada hora de 02:03 a 06:03 y de 18:03 a 23:03 |
| `P7_empaquetar.bat` | Arma `dist\api_divisas\` y un `.zip` para otra PC (sin credenciales ni logs) |

Instalación en otra PC: ver `LEEME_INSTALACION.txt`. Lo de la versión anterior
(`.venv`, pyodbc, macro de VPN, scripts G1–G4) quedó en `version_anterior\`.

## Flujo implementado

- Recorre un rango de fechas.
- Obtiene la tabla diaria de XE (`currencytables`) para base `ARS` o `USD`.
- Normaliza cotizaciones (incluyendo notación científica).
- Inserta en `GJO_CCO.dbo.Divisas` los campos:
  - `Fecha`, `Fuente`, `Simbolo`, `Divisa`, `Compra`, `Venta`, `Promedio`
- Omite filas con `Simbolo = ARS` o cotización `Infinity`.

## Maestra de divisas y eventos

Tablas compartidas con api_blue (script en `sql\20261130 - 01 Crea DivisasMaster y
DivisasEvent.sql`; reversión en `- 02`):

- **`dbo.DivisasMaster`**: una fila por divisa, con id (`DivisasMasterId`), `Fuente` +
  `Simbolo` (lo que la identifica y no cambia; en XE, el código ISO), nombre actual,
  `FechaDesde`, `FechaHasta` (`NULL` = vigente) y `UltimaFecha`.
- **Cascada**: `dbo.Divisas` se relaciona con la maestra por (`Fuente`, `Simbolo`,
  `Divisa`) con `ON UPDATE CASCADE`. Si xe.com cambia el nombre de una divisa, se cambia
  en la maestra y SQL Server lo cambia en **toda** la historia de `dbo.Divisas`.
- **Id en cada fila**: `dbo.Divisas.DivisasMasterId` (obligatorio, con relación e índice
  `DivisasMasterId, Fecha`), igual que `dbo.DivisasBlue` (script `- 03`; reversión `- 04`).
- **Mismas columnas que `dbo.DivisasBlue`** (script `- 05`; reversión `- 06`):
  `TipoCotizacion` = 'REFERENCIAL', `UnidadReferencia` = 1, `CodigoMoneda` = Simbolo y
  `MonedaReferencia`: **USD hasta el 15/11/2001** (xe.com con base USD) y **ARS desde el
  16/11/2001**. Para comparar valores a través de esa fecha hay que tenerlo en cuenta.
  La precisión es `decimal(38,26)` (DivisasBlue usa 22,10) por VEF, ZWD y criptomonedas.
- **Tabla `dbo.DivisasUSD`** (script `- 11`; reversión `- 12`; reemplaza a la vista de los
  scripts 07 y 09): las cotizaciones **tal como las publica xe.com con base USD**, cargadas
  por el programa (no calculadas). Mismas columnas y relaciones que `dbo.Divisas`;
  incluye ARS y también USD = 1. Cada corrida carga las dos tablas
  (`--tabla divisas|usd|ambas`). Historia: `main.py --tabla usd --fecha-inicial 16/11/1995`.
- **Moneda base con valor 1**: cada tabla guarda también su moneda base (ARS = 1 en
  `Divisas` desde el 16/11/2001; USD = 1 en `DivisasUSD`). Es redundante, pero cada día
  queda completo (script `- 13`; reversión `- 14`).
- xe.com ya no muestra en sus tablas históricas RUB, IRR, CUP, KPW, BYN, CUC ni SYP:
  `dbo.Divisas` es la única copia de esas cotizaciones. No borrarlas.
- **`dbo.DivisasEvent`**: solo hechos importantes, no errores:

| Tipo | Cuándo |
| --- | --- |
| `ALTA` | Aparece una divisa nueva en xe.com |
| `CAMBIO_NOMBRE` | xe.com cambia el nombre (con el día más reciente; recargar fechas viejas no lo deshace) |
| `BAJA` | Más de 30 días sin cotización (respecto de la última fecha cargada) |
| `REAPARECE` | Vuelve a tener cotización después de una baja |
| `CAMBIO_URL` | Cambió `XE_URL` en `config.txt`, o xe.com redirige de forma permanente |

El programa inserta siempre con el nombre de la maestra: recargar fechas viejas con P3
ya no duplica divisas que xe.com renombró. Los eventos se ven en pantalla como filas de
la tabla (estado `NUEVA`, `NOMBRE`, `BAJA`, `REAPARECE`, `URL`) y en el resumen.

Consultas útiles:

```sql
SELECT * FROM GJO_CCO.dbo.DivisasMaster WHERE Fuente = N'XE' AND FechaHasta IS NULL;
SELECT d.Fecha, m.Simbolo, m.Divisa, d.Promedio
FROM GJO_CCO.dbo.Divisas AS d JOIN GJO_CCO.dbo.DivisasMaster AS m
  ON m.DivisasMasterId = d.DivisasMasterId
WHERE m.Simbolo = N'USD' ORDER BY d.Fecha DESC;
SELECT Fecha, Simbolo, Divisa, Promedio AS DolaresPorUnidad
FROM GJO_CCO.dbo.DivisasUSD WHERE Fecha = '2026-11-29' ORDER BY Simbolo;
SELECT TOP (50) * FROM GJO_CCO.dbo.DivisasEvent ORDER BY Fecha DESC, DivisasEventId DESC;
```

## Estructura

- `main.py`: orquestador y CLI.
- `src/app/config/env.py`: servidor SQL (el primero que responda), credencial de `credenciales\` y datos de conexión validados.
- `src/app/config/loader.py`: lectura de `config.txt`.
- `src/app/database/db.py`: conexión a SQL Server con `mssql-python`.
- `src/app/database/maestro.py`: maestra de divisas y eventos.
- `sql\`: scripts de cambios de la base, numerados (SQL-003).
- `src/app/services/xe_service.py`: descarga y parseo de tabla XE.
- `src/app/jobs/load_divisas_job.py`: job ETL por rango de fechas.
- `src/app/utils/logger.py`: log en `logs\divisas.log`.
- `src/app/utils/avisos.py`: avisos al celular con `app_notification`.
- `scripts/`: armado del Python portable, credencial, empaquetado y tarea programada.

## Conexión a SQL Server

Servidores candidatos en `config.txt` (líneas `sqlserver:`): primero
`159.138.115.230` (directo, sin VPN) y después `CCODB-BI.ond.com.ar` (por VPN). Se usa el
primero que responda en el puerto 1433.

Variables de entorno opcionales (tienen prioridad): `DB_SERVER`, `DB_DATABASE`
(default `GJO_CCO`), `DB_USER`, `DB_PASSWORD`, `DB_ENCRYPT`, `DB_TRUST_SERVER_CERTIFICATE`.

## config.txt

- `FECHA_INICIAL` (`base_datos` o fecha `dd/mm/yyyy` / `yyyy-mm-dd`)
- `FECHA_FINAL` (`ayer` o fecha `dd/mm/yyyy` / `yyyy-mm-dd`)
- `FROM_CURRENCY` (`ARS` o `USD`, opcional)
- `REINTENTOS` (default `3`)
- `SLEEP_ENTRE_FECHAS_SEG` (default `1`)
- `FALLBACK_DIAS_ANTERIORES` (default `3`)
- `LOG_FILAS_SALTADAS` (default `true`): informa cada fila salteada (Infinity o vacía). Las inválidas se avisan siempre y la ARS (moneda base) nunca
- `AUTO_DESDE_ULTIMA_FECHA_DB` (default `true`)
- `REVISAR_HUECOS_DIAS` (default `60`; `0` = no revisar)
- `XE_URL` (plantilla de URL de la tabla de XE, con `{base}` y `{fecha}`; si falta se usa la de XE en español)
- `AVISO_HORAS=6,23`: horas en que la tarea avisa al celular si sigue con errores
  (`no` = sin avisos). Ver «Avisos al celular».
- `AVISO_CANALES=Telegram,WhatsApp`: canales de app_notification por los que sale cada
  aviso (`Telegram`, `WhatsApp`, `WhatsAppDesktop`, `Email`).
- `APP_NOTIFICATION=..\app_notification`: carpeta del proyecto que manda los avisos.

Si `FECHA_INICIAL=base_datos` y `AUTO_DESDE_ULTIMA_FECHA_DB=true`, arranca desde el día
siguiente a `MAX(Fecha)` de `GJO_CCO.dbo.Divisas`. Si `FECHA_FINAL=ayer`, termina en ayer.
Además revisa los últimos `REVISAR_HUECOS_DIAS` días cargados: si falta alguno (un día que
falló en una corrida de varios días y quedó atrás de la última fecha), lo vuelve a pedir
y lo avisa (`Falta 1 día ya pasado: …`). Sin esto, ese día no se volvía a pedir nunca.

Para reducir bloqueos/rate-limit de XE, se aplica una pausa entre fechas (`SLEEP_ENTRE_FECHAS_SEG`).

Si una fecha no tiene cotización (ej: fin de semana/feriado), el proceso busca hacia atrás
hasta `FALLBACK_DIAS_ANTERIORES` y usa la última fecha disponible encontrada, cargándola en
la fecha objetivo.

La inserción es idempotente por (`Fecha`, `Fuente`, `Simbolo`, `Divisa`): si el registro ya
existe, se omite sin error.

## Ejecución

```bat
P3_ejecutar.bat
P3_ejecutar.bat 01/01/1999 10/01/1999
```

o, desde `P4_abrir_consola.bat`:

```bat
python main.py --fecha-inicial 01/01/1999 --fecha-final 10/01/1999 --from USD --reintentos 5
```

Parámetros:

- `--fecha-inicial`, `--fecha-final` (`dd/mm/yyyy`, opcionales)
- `--from` (`ARS` o `USD`, opcional)
- `--reintentos` (default `3`)
- `--probar-conexion`: solo prueba la conexión y termina (lo usa P2)
- `--probar-aviso`: manda un mensaje de prueba con app_notification y termina
- `--saltar-si-ok`: termina sin hacer nada si ya hubo una corrida exitosa hasta ayer (lo usa la tarea)

Códigos de salida: `0` OK, `1` alguna fecha o insert con error (se reintenta), `2` error general.

## Qué informa el proceso

En pantalla (P3) y en `logs\divisas.log`, una tabla con una fila por día. Ejemplo real
(una corrida normal y una con xe.com inaccesible):

```
12:16:56         Servidor SQL: CCODB-BI.ond.com.ar (con VPN), base GJO_CCO
12:16:57         Rango: 27/11/2026 a 29/11/2026 (3 días)
12:16:57         fecha       estado       leídas nuevas existían salteadas rechazadas
12:17:11         27/11/2026  OK              186      0      185         1          0
12:17:20         28/11/2026  OK              186      0      185         1          0
12:17:29         29/11/2026  OK              186      0      185         1          0
12:17:30         ====================== RESUMEN ======================
12:17:30         Días leídos de xe.com: 3 de 3
12:17:30         Filas: nuevas 0, existían 555, salteadas 3
12:17:30         Resultado: OK

12:17:44         fecha       estado       leídas nuevas existían salteadas rechazadas
12:17:44  AVISO  29/11/2026  intento 1/3  no se pudo conectar con xe.com (¿internet?); se reintenta
12:17:47  ERROR  29/11/2026  FALLÓ        no se pudo conectar con xe.com (¿internet?), tras 3 intentos
12:17:47         ====================== RESUMEN ======================
12:17:47         Días leídos de xe.com: 0 de 1
12:17:47  ERROR  Días que fallaron: 29/11/2026
12:17:47  AVISO  Resultado: CON ERRORES. La tarea lo reintenta en la próxima hora.
```

- La marca `AVISO` / `ERROR` ocupa siempre el mismo lugar (en blanco si es información),
  así los mensajes empiezan en la misma columna.
- Estado del día: `OK`; `CON ERRORES` (SQL Server rechazó filas: ver *rechazadas*);
  `FALLÓ` (no se pudo leer xe.com: se dice por qué); `intento N/M` (reintento);
  `OTRO DÍA` (sin tabla ese día, se usa la del día anterior).
- *leídas*: filas de la tabla de xe.com; *nuevas*: insertadas; *existían*: ya estaban en
  la base (no se duplican); *salteadas*: ARS (moneda base) o cotización inválida;
  *rechazadas*: SQL Server dio error.
- Si un día no tiene tabla (feriado), se usa la del día anterior. Si falla el acceso
  (red, HTTP), no se busca otra fecha: el día queda fallido y se reintenta.
- En pantalla los errores salen en una línea (con "(ver log)" si hay detalle técnico);
  el traceback queda solo en el archivo.

## Avisos al celular

Cuando la carga sigue fallando (xe.com bloquea o cambió, no hay conexión a SQL Server,
la base rechaza filas) llega un mensaje por Telegram y por WhatsApp para intervenir
(`AVISO_CANALES`). El envío lo hace el proyecto común **app_notification** (carpeta
hermana `..\app_notification`, configurable con `APP_NOTIFICATION`), igual que en
api_blue.

- **Configurar:** una sola vez, en app_notification: `P1_configurar.bat` (Telegram) y
  `P4_vincular_whatsapp_web.bat` (WhatsApp); para correo, `P8_configurar_email.bat` y
  `Email` en `AVISO_CANALES`. Después, `main.py --probar-aviso` manda un mensaje de prueba
  desde api_divisas por los canales de `AVISO_CANALES`.
- **Cuándo:** solo en la tarea programada (`--saltar-si-ok`) y solo si la corrida
  empieza en una hora de `AVISO_HORAS` (06 y 23: el último intento de cada franja) y
  termina con código 1 o 2. Es un mensaje por franja, no uno por hora. Las cargas
  manuales (P3) no avisan.
- **Qué dice:** qué falló y por qué: cada día de xe.com que falló (tabla y motivo), la
  conexión a SQL Server (con qué revisar) o las filas rechazadas por la base.
- Si el aviso no sale por algún canal (falta app_notification, el bot o la vinculación
  de WhatsApp, sin internet, sesión vencida) queda un `AVISO` en el log con los canales
  por los que sí salió y el motivo de cada falla; el código de salida de la carga no
  cambia.

## Desarrollo

- `P5_verificar.bat`: la primera vez instala pytest y ruff (`requirements-dev.txt`) en
  `herramientas\` (no va a git ni al paquete de P7). Después corre `ruff check`,
  `ruff format --check` y `pytest`. Con `corregir`, ruff arregla lo automático y da formato.
- Pruebas en `tests\` (no usan internet ni la base): conversión de cotizaciones, parseo de
  la tabla de XE, validación de filas, base ARS/USD según la fecha y lectura de `config.txt`.
- Configuración de ruff y pytest en `pyproject.toml` (también la versión del proyecto).
- Auditoría de dependencias: `pip-audit` (no queda instalado; se corre aparte cuando haga
  falta). Al 30/11/2026, sin avisos.
- Cambios por versión en `CHANGELOG.md` (SemVer, tags `vX.Y.Z`).
