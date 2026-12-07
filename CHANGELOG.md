# Registro de cambios

Versiones con [SemVer](https://semver.org/lang/es/) (`MAYOR.MENOR.PARCHE`), marcadas en
git con el tag `vX.Y.Z`. La versión vigente está en `pyproject.toml`.

## [1.12.0] - 2026-12-07

### Agregado
- `AVISO_CANALES` acepta `Email`: el aviso sale también por correo con el canal nuevo de
  app_notification 1.8.0 (se configura allá con `P8_configurar_email.bat`). Los canales
  por defecto no cambian (`Telegram,WhatsApp`).

## [1.11.0] - 2026-12-06

### Agregado
- Avisos al celular por **Telegram y WhatsApp**, como en api_blue: si la tarea
  programada sigue con errores en el último intento de una franja (`AVISO_HORAS`, por
  defecto 06 y 23), manda un mensaje con lo que falló (cada día de xe.com con su tabla y
  motivo, la conexión a SQL Server o las filas rechazadas). El envío lo hace el proyecto
  común **app_notification** (`APP_NOTIFICATION`, por defecto `..\app_notification`) por
  los canales de `AVISO_CANALES` (por defecto `Telegram,WhatsApp`).
- `main.py --probar-aviso`: manda un mensaje de prueba.
- El log dice por qué canales salió el aviso y, si alguno falló, el motivo.

## [1.10.1] - 2026-12-01

### Corregido
- Cuando xe.com responde sin tabla (fin de semana, feriado) se pasa directo al día
  anterior: antes se reintentaba el mismo día 3 veces con pausas (~20 s por día sin
  tabla). Los reintentos quedan para las fallas de acceso. La carga de la historia de
  `DivisasUSD` baja de unas 28 h a unas 11 h.

## [1.10.0] - 2026-12-01

### Cambiado
- Cada tabla guarda también su moneda base con valor 1, tal como la publica xe.com
  (pedido del dueño: redundante, pero deja cada día completo): ARS en `dbo.Divisas`
  (desde el 16/11/2001; antes la base era USD y el USD = 1 ya estaba) y USD en
  `dbo.DivisasUSD`. Script `sql` 13 para las fechas anteriores (reversión: 14).
- Las filas con "unidades por moneda base = 0" se siguen salteando, pero ya no se
  rotulan como ARS.

### Datos
- `dbo.Divisas`: 9.146 filas de ARS = 1 (16/11/2001 a 30/11/2026), serie id 311.

## [1.9.1] - 2026-12-01

Es la versión de la tabla `dbo.DivisasUSD` (los cambios de abajo, anotados como 1.9.0).
El tag `v1.9.0` quedó por error apuntando al mismo commit que `v1.8.0` y no se mueve
(regla del proyecto): para DivisasUSD usar `v1.9.1`.

## [1.9.0] - 2026-12-01

### Agregado
- Tabla `dbo.DivisasUSD` (reemplaza a la vista calculada del mismo nombre): las
  cotizaciones tal como las publica xe.com con base USD (`from=USD`), no calculadas.
  Mismas columnas y relaciones con la maestra que `dbo.Divisas`; `MonedaReferencia`
  siempre 'USD'; incluye ARS y omite USD (la moneda base). Scripts `sql` 11 (creación)
  y 12 (reversión).
- Cada corrida carga las dos tablas, cada una con su última fecha y su revisión de días
  faltantes. Opción `--tabla divisas|usd|ambas` (default `ambas`). La tarea programada
  da el día por terminado solo si se cargaron las dos.

### Cambiado
- Las filas de cada día se insertan en un solo INSERT (antes una por fila): el día pasa
  de ~12 s a ~3,5 s por la VPN. Si la base rechaza alguna fila, ese día se repite fila
  por fila para identificarla y guardar las demás.

### Datos
- Verificada contra el cálculo ARS / USD de `dbo.Divisas` (27 a 30/11/2026): diferencia
  relativa máxima 2e-16, mismos ids y nombres.
- La historia desde el 16/11/1995 se carga con
  `python\python.exe -s -B main.py --tabla usd --fecha-inicial 16/11/1995`.

## [1.8.0] - 2026-12-01

### Agregado
- Serie XE / ARS "Peso argentino" en `dbo.DivisasMaster` (id 311), desde el 16/11/2001,
  con su evento ALTA. La vista `dbo.DivisasUSD` le asigna ese id y nombre (antes ARS
  tenía `DivisasMasterId` NULL). Scripts `sql` 09 (creación) y 10 (reversión).

### Cambiado
- El programa mantiene al día la serie ARS con la tabla de xe.com (fecha y nombre),
  aunque no la inserte en `dbo.Divisas` por ser la moneda base: así no se da de baja.

### Notas
- Las tablas de xe.com con base USD (hasta el 15/11/2001) no incluyen ARS: no falta
  ningún dato de ARS antes de esa fecha.

## [1.7.0] - 2026-12-01

### Corregido
- Hueco silencioso: si en una corrida de varios días fallaba uno del medio (por ejemplo
  el 11 en una carga del 10 al 12), la siguiente arrancaba después del 12 y ese día no se
  volvía a pedir nunca. Ahora cada corrida revisa los últimos `REVISAR_HUECOS_DIAS` días
  cargados (60 por defecto, en `config.txt`) y vuelve a pedir los que falten, con aviso.
  Si la revisión no puede leer la tabla, avisa y sigue con la carga normal.

### Notas
- La revisión lee con `NOLOCK` (justificado, MSS-012): otra sesión bloquea `dbo.Divisas`
  a ratos y la consulta tardaba de 2 a 48 s; ahora tarda unos 3 s.
- Hoy no hay días faltantes en ningún punto de la historia (1995-2026).

## [1.6.0] - 2026-11-30

### Agregado
- Vista `dbo.DivisasUSD`: las cotizaciones de `dbo.Divisas` en dólares por unidad, con
  las mismas columnas. Desde el 16/11/2001 divide por el USD del mismo día; antes ya
  estaban en USD. Incluye el peso argentino (1 / USD) desde el 16/11/2001. Scripts `sql`
  07 (creación) y 08 (reversión).

### Datos
- Comparada contra xe.com consultado con base USD en 14 fechas entre 1996 y 2026
  (2.079 cotizaciones): diferencia relativa máxima 3e-16 (límite del cálculo en FLOAT).
- xe.com ya no muestra en sus tablas históricas RUB, IRR, CUP, KPW, BYN, CUC ni SYP
  (ni con base ARS ni USD). `dbo.Divisas` las tiene porque se cargaron cuando se
  publicaban: es la única copia y no hay que borrarlas.
- LUNA queda en 0 en 329 días de 2022-2023 (en ARS eran 326): ver 1.5.0.

## [1.5.0] - 2026-11-30

### Agregado
- `dbo.Divisas` tiene las mismas columnas que `dbo.DivisasBlue`: `TipoCotizacion`
  ('REFERENCIAL'), `MonedaReferencia`, `UnidadReferencia` (1) y `CodigoMoneda` (= Simbolo).
  Scripts `sql` 05 (creación) y 06 (reversión).
- `MonedaReferencia` deja explícito algo que la tabla no decía: hasta el 15/11/2001 los
  valores están en USD (xe.com con base USD; el USD vale 1) y desde el 16/11/2001 en ARS.

### Cambiado
- Cada INSERT completa las columnas nuevas; `MonedaReferencia` es la base de la consulta.
- Las series de XE en `DivisasMaster` tienen `TipoCotizacion = 'REFERENCIAL'` (antes NULL).

### Datos
- 1.515.784 filas en ARS y 177.504 en USD; sin cambios en cantidad ni valores.
- La precisión `decimal(38,26)` alcanza: VEF y ZWD (~1e-10) guardan unas 16 cifras. Solo
  LUNA entre jun-2022 y may-2023 queda en 0 (326 días) o con pocas cifras (28): xe.com la
  publicaba a ~1e-39 ARS (~1e-41 USD), que no entra en ningún DECIMAL de SQL Server.

## [1.4.0] - 2026-11-30

### Agregado
- `dbo.Divisas.DivisasMasterId` (`INT NOT NULL`): cada fila apunta a su serie de la
  maestra por id, igual que `dbo.DivisasBlue`. Relación `FK_Divisas_DivisasMasterId` e
  índice `IX_Divisas_DivisasMasterId (DivisasMasterId, Fecha)`. Scripts `sql\` 03
  (creación) y 04 (reversión).

### Cambiado
- Cada INSERT guarda el `DivisasMasterId` de la serie.
- El script 02 (reversión de la maestra) se detiene sin cambiar nada si otra tabla
  depende de la maestra, e indica el orden: 04, después lo de api_blue y recién el 02.
- El paquete de P7 incluye `sql\`.

### Datos
- Las 1.693.288 filas existentes recibieron su id por (Fuente, Simbolo); sin cambios en
  cantidad ni valores.

## [1.3.0] - 2026-11-30

### Agregado
- `dbo.DivisasMaster`: una fila por divisa (id, Fuente + Simbolo, nombre actual, fecha
  desde, fecha hasta `NULL` si está vigente, última fecha). Compartida con api_blue.
- `dbo.Divisas` relacionada con la maestra por (Fuente, Simbolo, Divisa) con
  `ON UPDATE CASCADE`: un cambio de nombre se aplica a toda la historia.
- `dbo.DivisasEvent`: alta, cambio de nombre, baja (más de 30 días sin cotización),
  reaparición y cambio de la dirección de xe.com (en `config.txt` o por redirección
  permanente). Se informan en pantalla y en el resumen.
- Scripts de base versionados en `sql\` (creación y reversión).

### Cambiado
- Las cotizaciones se insertan con el nombre de la maestra: recargar fechas viejas ya no
  duplica divisas que xe.com renombró.
- `--probar-conexion` informa cuántas divisas tiene la maestra.

### Datos
- Carga inicial desde la historia: 198 divisas (185 vigentes), 198 altas, 33 bajas,
  20 reapariciones y el cambio de nombre de CNH. Las 2.300 filas de CNH con el nombre
  anterior pasaron al actual (respaldo en `dbo.DivisasRespaldo20261130`).

## [1.2.1] - 2026-11-30

### Corregido
- Cualquier apóstrofo del nombre de una divisa (' ’ ‘ ʼ ʻ ´ `) se guarda como "_", no solo
  el común. En abril de 2026 xe.com escribió "Pa’anga" y la serie de TOP quedó partida en
  dos nombres durante 12 días.

### Datos (auditoría de `dbo.Divisas` del 30/11/2026)
- Sin días completos faltantes entre el 16/11/1995 y el 29/11/2026. De 108 tramos con
  huecos por divisa, 103 coinciden con lo que publica xe.com (divisa no publicada en esas
  fechas, o cotización "Infinity").
- Se cargaron las 4 filas que faltaban y hoy xe.com sí publica: XLM del 01/04/2019 y SLL,
  VEF y ZWD del 03/11/2024 (solo esas filas; con P3 también se habría duplicado CNH, que
  xe.com hoy nombra distinto en fechas viejas).
- Se unificó el nombre de TOP en las 12 filas del 23/04 al 04/05/2026 ("Pa_anga tonganés").
- Nota: recargar con P3 fechas anteriores a un cambio de nombre en xe.com (por ejemplo
  CNH, antes del 01/05/2024) inserta la divisa otra vez con el nombre nuevo.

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
