/* =============================================================================
   20261130 - 01 Crea DivisasMaster y DivisasEvent

   Propósito (compartido por api_divisas y api_blue):
     - dbo.DivisasMaster: una fila por serie de cotización, con un id numérico
       (DivisasMasterId), su identificación estable (Fuente + Simbolo +
       TipoCotizacion), el nombre actual, fecha desde, fecha hasta (NULL = vigente) y
       la última fecha con cotización.
       Simbolo identifica la serie dentro de su fuente y no se repite (Fuente, Simbolo):
         * dbo.Divisas (api_divisas, Fuente 'XE'): código ISO de xe.com;
           TipoCotizacion = NULL.
         * dbo.DivisasBlue (api_blue: rava, ambito, bna, bcp): clave por serie que define
           api_blue (p. ej. USD-B / USD-D para billete y divisa de bna), con su
           TipoCotizacion. Esa carga y su relación la agrega api_blue en su script.
     - Relación en cascada, igual en las dos tablas, por (Fuente, Simbolo, Divisa): si
       cambia el nombre (Divisa) en la maestra, cambia en toda la tabla de cotizaciones.
       (Por nombre solo no alcanza: en XE, VEF y VES se llaman igual.)
     - dbo.DivisasEvent: hechos importantes (alta, cambio de nombre, baja,
       reaparición, cambio de la dirección de la fuente). No guarda errores.
     - Carga inicial de las divisas de XE desde la historia de dbo.Divisas. Para la
       cascada, las filas viejas de CNH ("Chinese Yuan Renminbi Offshore", hasta el
       30/04/2024) pasan al nombre actual ("Yuan renminbi chino offshore").

   Destino:  base GJO_CCO (SQL Server 2017, compatibilidad 140), servidor de config.txt.
   Autor:    api_divisas (Claude Code, pedido del dueño), 30/11/2026.
   Prueba:   no hay entorno de prueba (SQL-009): se ejecuta en producción con respaldo
             (dbo.DivisasRespaldo20261130), transacción única y controles antes/después.
   Re-ejecutable: sí. Cada paso verifica el estado; una segunda corrida no cambia nada.
   Reversión: "20261130 - 02 Revierte DivisasMaster y DivisasEvent.sql".
   Reglas:   baja = más de 30 días sin cotización (decisión del dueño).
   ============================================================================= */
SET NOCOUNT ON;
SET XACT_ABORT ON;

BEGIN TRY
    BEGIN TRANSACTION;

    /* ---- 1. Tablas -------------------------------------------------------- */
    IF OBJECT_ID(N'GJO_CCO.dbo.DivisasMaster', N'U') IS NULL
        CREATE TABLE GJO_CCO.dbo.DivisasMaster
        (
            DivisasMasterId    INT IDENTITY(1, 1) NOT NULL,
            Fuente             NVARCHAR(50)  NOT NULL,  -- XE, rava, ambito, bna, bcp...
            Simbolo            NVARCHAR(10)  NOT NULL,  -- identifica la serie en su fuente
            TipoCotizacion     NVARCHAR(20)  NULL,      -- dato de DivisasBlue; NULL en XE
            Divisa             NVARCHAR(50)  NOT NULL,  -- nombre actual
            FechaDesde         DATE          NOT NULL,  -- primera cotización
            FechaHasta         DATE          NULL,      -- NULL = vigente; si no, última cotización
            UltimaFecha        DATE          NOT NULL,  -- última cotización cargada
            FechaModificacion  DATETIME2(0)  NOT NULL
                CONSTRAINT DF_DivisasMaster_FechaModificacion DEFAULT SYSDATETIME(),
            CONSTRAINT PK_DivisasMaster PRIMARY KEY (DivisasMasterId),
            -- Identificación de la serie: no cambia aunque cambie el nombre.
            CONSTRAINT UQ_DivisasMaster_Serie UNIQUE (Fuente, Simbolo),
            -- Destino de las relaciones en cascada (Divisas y DivisasBlue).
            CONSTRAINT UQ_DivisasMaster_Simbolo_Divisa UNIQUE (Fuente, Simbolo, Divisa)
        );

    IF OBJECT_ID(N'GJO_CCO.dbo.DivisasEvent', N'U') IS NULL
        CREATE TABLE GJO_CCO.dbo.DivisasEvent
        (
            DivisasEventId   INT IDENTITY(1, 1) NOT NULL,
            Fecha            DATE           NOT NULL,  -- fecha de cotización del hecho
            Tipo             NVARCHAR(20)   NOT NULL,
            Fuente           NVARCHAR(50)   NOT NULL,
            DivisasMasterId  INT            NULL,      -- NULL en CAMBIO_URL
            ValorAnterior    NVARCHAR(400)  NULL,
            ValorNuevo       NVARCHAR(400)  NULL,
            Detalle          NVARCHAR(400)  NULL,
            FechaRegistro    DATETIME2(0)   NOT NULL
                CONSTRAINT DF_DivisasEvent_FechaRegistro DEFAULT SYSDATETIME(),
            CONSTRAINT PK_DivisasEvent PRIMARY KEY (DivisasEventId),
            CONSTRAINT CK_DivisasEvent_Tipo
                CHECK (Tipo IN (N'ALTA', N'CAMBIO_NOMBRE', N'BAJA', N'REAPARECE', N'CAMBIO_URL')),
            CONSTRAINT FK_DivisasEvent_DivisasMaster
                FOREIGN KEY (DivisasMasterId) REFERENCES GJO_CCO.dbo.DivisasMaster (DivisasMasterId)
        );

    /* ---- 2. CNH: respaldo y nombre actual en toda la historia ------------- */
    DECLARE @CnhViejo NVARCHAR(50) = N'Chinese Yuan Renminbi Offshore';
    DECLARE @CnhNuevo NVARCHAR(50) = N'Yuan renminbi chino offshore';

    IF EXISTS (SELECT 1 FROM GJO_CCO.dbo.Divisas WHERE Simbolo = N'CNH' AND Divisa = @CnhViejo)
    BEGIN
        IF OBJECT_ID(N'GJO_CCO.dbo.DivisasRespaldo20261130', N'U') IS NULL
            SELECT Fecha, Fuente, Simbolo, Divisa, Compra, Venta, Promedio
            INTO GJO_CCO.dbo.DivisasRespaldo20261130
            FROM GJO_CCO.dbo.Divisas
            WHERE Simbolo = N'CNH' AND Divisa = @CnhViejo;

        -- Control: no puede haber una fecha con los dos nombres (chocaría la clave única).
        IF EXISTS (
            SELECT 1
            FROM GJO_CCO.dbo.Divisas AS v
            JOIN GJO_CCO.dbo.Divisas AS n
              ON n.Fecha = v.Fecha AND n.Fuente = v.Fuente AND n.Simbolo = v.Simbolo
            WHERE v.Simbolo = N'CNH' AND v.Divisa = @CnhViejo AND n.Divisa = @CnhNuevo
        )
            THROW 50001, N'CNH tiene fechas con los dos nombres: revisar antes de unificar.', 1;

        UPDATE GJO_CCO.dbo.Divisas
        SET Divisa = @CnhNuevo
        WHERE Simbolo = N'CNH' AND Divisa = @CnhViejo;

        IF @@ROWCOUNT <> (SELECT COUNT(*) FROM GJO_CCO.dbo.DivisasRespaldo20261130)
            THROW 50002, N'CNH: filas renombradas distintas de las respaldadas.', 1;
    END;

    -- Control: cada símbolo de XE tiene un solo nombre (condición de la cascada).
    IF EXISTS (
        SELECT Fuente, Simbolo FROM GJO_CCO.dbo.Divisas
        GROUP BY Fuente, Simbolo HAVING COUNT(DISTINCT Divisa) > 1
    )
        THROW 50003, N'Hay símbolos con más de un nombre en dbo.Divisas.', 1;

    /* ---- 3. Carga inicial de la maestra (divisas de dbo.Divisas) ---------- */
    IF NOT EXISTS (
        SELECT 1 FROM GJO_CCO.dbo.DivisasMaster AS m
        WHERE m.Fuente IN (SELECT DISTINCT Fuente FROM GJO_CCO.dbo.Divisas)
    )
    BEGIN
        DECLARE @UltimaGeneral DATE = (SELECT MAX(Fecha) FROM GJO_CCO.dbo.Divisas);

        INSERT INTO GJO_CCO.dbo.DivisasMaster
            (Fuente, Simbolo, TipoCotizacion, Divisa, FechaDesde, FechaHasta, UltimaFecha)
        SELECT
            Fuente,
            Simbolo,
            NULL,
            MIN(Divisa),            -- hay uno solo por símbolo (control anterior)
            MIN(Fecha),
            -- Baja: más de 30 días sin cotización respecto de la última fecha cargada.
            CASE WHEN MAX(Fecha) < DATEADD(DAY, -30, @UltimaGeneral) THEN MAX(Fecha) END,
            MAX(Fecha)
        FROM GJO_CCO.dbo.Divisas
        GROUP BY Fuente, Simbolo;

        /* ---- 4. Eventos de la historia ------------------------------------ */
        INSERT INTO GJO_CCO.dbo.DivisasEvent
            (Fecha, Tipo, Fuente, DivisasMasterId, ValorAnterior, ValorNuevo, Detalle)
        SELECT FechaDesde, N'ALTA', Fuente, DivisasMasterId, NULL, Divisa,
               N'Primera cotización en la tabla (carga inicial desde la historia)'
        FROM GJO_CCO.dbo.DivisasMaster
        WHERE TipoCotizacion IS NULL;

        -- Huecos de más de 30 días: baja y reaparición.
        WITH Dias AS (
            SELECT DISTINCT Fuente, Simbolo, Fecha FROM GJO_CCO.dbo.Divisas
        ),
        Saltos AS (
            SELECT Fuente, Simbolo, Fecha,
                   LAG(Fecha) OVER (PARTITION BY Fuente, Simbolo ORDER BY Fecha) AS Anterior
            FROM Dias
        ),
        Hechos AS (
            SELECT Anterior AS Fecha, N'BAJA' AS Tipo, Fuente, Simbolo,
                   CONCAT(N'Sin cotización durante ', DATEDIFF(DAY, Anterior, Fecha) - 1,
                          N' días (carga inicial)') AS Detalle
            FROM Saltos WHERE DATEDIFF(DAY, Anterior, Fecha) > 31
            UNION ALL
            SELECT Fecha, N'REAPARECE', Fuente, Simbolo,
                   CONCAT(N'Vuelve después de ', DATEDIFF(DAY, Anterior, Fecha) - 1,
                          N' días sin cotización (carga inicial)')
            FROM Saltos WHERE DATEDIFF(DAY, Anterior, Fecha) > 31
        )
        INSERT INTO GJO_CCO.dbo.DivisasEvent
            (Fecha, Tipo, Fuente, DivisasMasterId, ValorAnterior, ValorNuevo, Detalle)
        SELECT h.Fecha, h.Tipo, h.Fuente, m.DivisasMasterId, NULL, NULL, h.Detalle
        FROM Hechos AS h
        JOIN GJO_CCO.dbo.DivisasMaster AS m
          ON m.Fuente = h.Fuente AND m.Simbolo = h.Simbolo AND m.TipoCotizacion IS NULL;

        INSERT INTO GJO_CCO.dbo.DivisasEvent
            (Fecha, Tipo, Fuente, DivisasMasterId, ValorAnterior, ValorNuevo, Detalle)
        SELECT FechaHasta, N'BAJA', Fuente, DivisasMasterId, NULL, NULL,
               N'Ya no aparece (carga inicial desde la historia)'
        FROM GJO_CCO.dbo.DivisasMaster
        WHERE FechaHasta IS NOT NULL AND TipoCotizacion IS NULL;

        INSERT INTO GJO_CCO.dbo.DivisasEvent
            (Fecha, Tipo, Fuente, DivisasMasterId, ValorAnterior, ValorNuevo, Detalle)
        SELECT '2024-05-01', N'CAMBIO_NOMBRE', Fuente, DivisasMasterId, @CnhViejo, @CnhNuevo,
               N'xe.com cambió el nombre; se aplicó a toda la historia (carga inicial)'
        FROM GJO_CCO.dbo.DivisasMaster
        WHERE Fuente = N'XE' AND Simbolo = N'CNH' AND TipoCotizacion IS NULL;
    END;

    -- Control: todas las filas de dbo.Divisas tienen su serie en la maestra.
    IF EXISTS (
        SELECT 1 FROM GJO_CCO.dbo.Divisas AS d
        WHERE NOT EXISTS (
            SELECT 1 FROM GJO_CCO.dbo.DivisasMaster AS m
            WHERE m.Fuente = d.Fuente AND m.Simbolo = d.Simbolo AND m.Divisa = d.Divisa)
    )
        THROW 50004, N'Hay filas de dbo.Divisas sin su serie en dbo.DivisasMaster.', 1;

    /* ---- 5. Relación en cascada de dbo.Divisas ---------------------------- */
    IF OBJECT_ID(N'GJO_CCO.dbo.FK_Divisas_DivisasMaster', N'F') IS NULL
        ALTER TABLE GJO_CCO.dbo.Divisas WITH CHECK
            ADD CONSTRAINT FK_Divisas_DivisasMaster
            FOREIGN KEY (Fuente, Simbolo, Divisa)
            REFERENCES GJO_CCO.dbo.DivisasMaster (Fuente, Simbolo, Divisa)
            ON UPDATE CASCADE;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
