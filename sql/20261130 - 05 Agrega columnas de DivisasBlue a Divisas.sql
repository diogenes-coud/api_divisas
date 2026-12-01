/* =============================================================================
   20261130 - 05 Agrega columnas de DivisasBlue a Divisas

   Propósito: que dbo.Divisas tenga las mismas columnas que dbo.DivisasBlue (pedido
   del dueño), con el mismo tipo, largo y valor por defecto:
     - TipoCotizacion    NVARCHAR(20) NOT NULL: 'REFERENCIAL' (xe.com publica un
                         valor medio de referencia, no compra/venta).
     - MonedaReferencia  NVARCHAR(10) NOT NULL DEFAULT 'ARS': moneda en la que está
                         el valor. xe.com se consulta con base USD hasta el 15/11/2001
                         y con base ARS desde el 16/11/2001: hasta ahora la tabla no lo
                         decía. Control: el USD vale 1 en todas las fechas con 'USD'.
     - UnidadReferencia  INT NOT NULL DEFAULT 1: el valor es por 1 unidad.
     - CodigoMoneda      NVARCHAR(10) NOT NULL: código ISO; en XE es igual a Simbolo.
   Además, en dbo.DivisasMaster las series de XE pasan de TipoCotizacion NULL a
   'REFERENCIAL', igual que las de api_blue (solo valores; la estructura no cambia).
   No cambian los valores ni la clave de no duplicar (U_FFSD).
   La precisión decimal(38,26) de Divisas se mantiene (DivisasBlue usa 22,10): XE
   necesita los 26 decimales para VEF, ZWD y criptomonedas.

   Destino:  base GJO_CCO (SQL Server 2017, compatibilidad 140), servidor de config.txt.
   Autor:    api_divisas (Claude Code, pedido del dueño), 30/11/2026.
   Prueba:   no hay entorno de prueba (SQL-009): se ejecuta en producción. No modifica
             datos existentes (agrega columnas y las completa); la reversión las quita:
             "20261130 - 06 Revierte columnas de DivisasBlue en Divisas.sql".
   Lotes:    dos, separados por GO (el segundo compila referencias a las columnas).
   Bloqueos: LOCK_TIMEOUT de 60 s: si otra sesión tiene tomada la tabla, falla sin cambios.
   Re-ejecutable: sí. Cada paso verifica el estado; una segunda corrida no cambia nada.
   ============================================================================= */
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET LOCK_TIMEOUT 60000;

/* ---- Lote 1: columnas (admiten NULL mientras se completan) ----------------- */
IF COL_LENGTH(N'GJO_CCO.dbo.Divisas', N'TipoCotizacion') IS NULL
    ALTER TABLE GJO_CCO.dbo.Divisas ADD TipoCotizacion NVARCHAR(20) NULL;
IF COL_LENGTH(N'GJO_CCO.dbo.Divisas', N'MonedaReferencia') IS NULL
    ALTER TABLE GJO_CCO.dbo.Divisas ADD MonedaReferencia NVARCHAR(10) NULL;
IF COL_LENGTH(N'GJO_CCO.dbo.Divisas', N'UnidadReferencia') IS NULL
    ALTER TABLE GJO_CCO.dbo.Divisas ADD UnidadReferencia INT NULL;
IF COL_LENGTH(N'GJO_CCO.dbo.Divisas', N'CodigoMoneda') IS NULL
    ALTER TABLE GJO_CCO.dbo.Divisas ADD CodigoMoneda NVARCHAR(10) NULL;
GO

SET NOCOUNT ON;
SET XACT_ABORT ON;
SET LOCK_TIMEOUT 60000;

BEGIN TRY
    BEGIN TRANSACTION;

    DECLARE @Corte DATE = '2001-11-16';  -- desde acá xe.com se consulta con base ARS

    /* ---- 2. Control: hasta el corte, el USD vale 1 (base USD) -------------- */
    IF EXISTS (
        SELECT 1 FROM GJO_CCO.dbo.Divisas
        WHERE Fuente = N'XE' AND Simbolo = N'USD' AND Fecha < @Corte AND Promedio <> 1
    )
        THROW 50051, N'Hay USD distinto de 1 antes del 16/11/2001: revisar la referencia.', 1;

    /* ---- 3. Completar ------------------------------------------------------ */
    UPDATE GJO_CCO.dbo.Divisas
    SET TipoCotizacion   = N'REFERENCIAL',
        MonedaReferencia = CASE WHEN Fecha < @Corte THEN N'USD' ELSE N'ARS' END,
        UnidadReferencia = 1,
        CodigoMoneda     = Simbolo
    WHERE TipoCotizacion IS NULL OR MonedaReferencia IS NULL
       OR UnidadReferencia IS NULL OR CodigoMoneda IS NULL;

    IF EXISTS (
        SELECT 1 FROM GJO_CCO.dbo.Divisas
        WHERE TipoCotizacion IS NULL OR MonedaReferencia IS NULL
           OR UnidadReferencia IS NULL OR CodigoMoneda IS NULL
    )
        THROW 50052, N'Quedaron filas sin completar: no se sigue.', 1;

    /* ---- 4. NOT NULL y valores por defecto (como DivisasBlue) -------------- */
    IF EXISTS (SELECT 1 FROM GJO_CCO.sys.columns
               WHERE object_id = OBJECT_ID(N'GJO_CCO.dbo.Divisas')
                 AND name = N'TipoCotizacion' AND is_nullable = 1)
        ALTER TABLE GJO_CCO.dbo.Divisas ALTER COLUMN TipoCotizacion NVARCHAR(20) NOT NULL;
    IF EXISTS (SELECT 1 FROM GJO_CCO.sys.columns
               WHERE object_id = OBJECT_ID(N'GJO_CCO.dbo.Divisas')
                 AND name = N'MonedaReferencia' AND is_nullable = 1)
        ALTER TABLE GJO_CCO.dbo.Divisas ALTER COLUMN MonedaReferencia NVARCHAR(10) NOT NULL;
    IF EXISTS (SELECT 1 FROM GJO_CCO.sys.columns
               WHERE object_id = OBJECT_ID(N'GJO_CCO.dbo.Divisas')
                 AND name = N'UnidadReferencia' AND is_nullable = 1)
        ALTER TABLE GJO_CCO.dbo.Divisas ALTER COLUMN UnidadReferencia INT NOT NULL;
    IF EXISTS (SELECT 1 FROM GJO_CCO.sys.columns
               WHERE object_id = OBJECT_ID(N'GJO_CCO.dbo.Divisas')
                 AND name = N'CodigoMoneda' AND is_nullable = 1)
        ALTER TABLE GJO_CCO.dbo.Divisas ALTER COLUMN CodigoMoneda NVARCHAR(10) NOT NULL;

    IF OBJECT_ID(N'GJO_CCO.dbo.DF_Divisas_MonedaReferencia', N'D') IS NULL
        ALTER TABLE GJO_CCO.dbo.Divisas ADD CONSTRAINT DF_Divisas_MonedaReferencia
            DEFAULT (N'ARS') FOR MonedaReferencia;
    IF OBJECT_ID(N'GJO_CCO.dbo.DF_Divisas_UnidadReferencia', N'D') IS NULL
        ALTER TABLE GJO_CCO.dbo.Divisas ADD CONSTRAINT DF_Divisas_UnidadReferencia
            DEFAULT (1) FOR UnidadReferencia;

    /* ---- 5. Maestra: las series de XE con su tipo -------------------------- */
    UPDATE GJO_CCO.dbo.DivisasMaster
    SET TipoCotizacion = N'REFERENCIAL', FechaModificacion = SYSDATETIME()
    WHERE Fuente = N'XE' AND TipoCotizacion IS NULL;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
