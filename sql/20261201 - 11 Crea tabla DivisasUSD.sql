/* =============================================================================
   20261201 - 11 Crea tabla DivisasUSD

   Propósito (pedido del dueño): las cotizaciones de xe.com con base USD como dato
   original (consultando xe.com con from=USD), no calculadas. Reemplaza a la vista
   dbo.DivisasUSD (scripts 07 y 09), que las calculaba como valor en ARS / USD.
     - Mismas columnas que dbo.Divisas, con MonedaReferencia siempre 'USD' (CHECK).
     - Clave primaria (Fecha, Fuente, Simbolo).
     - Relación en cascada con DivisasMaster por (Fuente, Simbolo, Divisa) y por id,
       igual que dbo.Divisas y dbo.DivisasBlue: un cambio de nombre en la maestra
       cambia también esta tabla.
     - La carga la hace api_divisas (versión 1.9.0); la historia, con
       main.py --tabla usd --fecha-inicial 16/11/1995.
   La moneda base (USD, vale 1) no se guarda, igual que ARS en dbo.Divisas.

   Destino:  base GJO_CCO (SQL Server 2017, compatibilidad 140), servidor de config.txt.
   Autor:    api_divisas (Claude Code, pedido del dueño), 01/12/2026.
   Prueba:   no hay entorno de prueba (SQL-009): se ejecuta en producción. La vista que
             se borra no guardaba datos; la tabla nace vacía.
   Re-ejecutable: sí.
   Reversión: "20261201 - 12 Revierte tabla DivisasUSD.sql" (vuelve a la vista).
   ============================================================================= */
USE GJO_CCO;
GO

SET NOCOUNT ON;
SET XACT_ABORT ON;
SET LOCK_TIMEOUT 60000;

BEGIN TRY
    BEGIN TRANSACTION;

    IF OBJECT_ID(N'dbo.DivisasUSD', N'V') IS NOT NULL
        DROP VIEW dbo.DivisasUSD;

    IF OBJECT_ID(N'dbo.DivisasUSD', N'U') IS NULL
        CREATE TABLE dbo.DivisasUSD
        (
            Fecha             DATE            NOT NULL,
            Fuente            NVARCHAR(50)    NOT NULL,
            Simbolo           NVARCHAR(10)    NOT NULL,
            Divisa            NVARCHAR(50)    NOT NULL,
            Compra            DECIMAL(38, 26) NOT NULL,
            Venta             DECIMAL(38, 26) NOT NULL,
            Promedio          DECIMAL(38, 26) NOT NULL,
            DivisasMasterId   INT             NOT NULL,
            TipoCotizacion    NVARCHAR(20)    NOT NULL,
            MonedaReferencia  NVARCHAR(10)    NOT NULL
                CONSTRAINT DF_DivisasUSD_MonedaReferencia DEFAULT (N'USD'),
            UnidadReferencia  INT             NOT NULL
                CONSTRAINT DF_DivisasUSD_UnidadReferencia DEFAULT (1),
            CodigoMoneda      NVARCHAR(10)    NOT NULL,
            CONSTRAINT PK_DivisasUSD PRIMARY KEY (Fecha, Fuente, Simbolo),
            CONSTRAINT CK_DivisasUSD_MonedaReferencia CHECK (MonedaReferencia = N'USD'),
            CONSTRAINT FK_DivisasUSD_DivisasMaster
                FOREIGN KEY (Fuente, Simbolo, Divisa)
                REFERENCES dbo.DivisasMaster (Fuente, Simbolo, Divisa)
                ON UPDATE CASCADE,
            CONSTRAINT FK_DivisasUSD_DivisasMasterId
                FOREIGN KEY (DivisasMasterId)
                REFERENCES dbo.DivisasMaster (DivisasMasterId)
        );

    IF NOT EXISTS (
        SELECT 1 FROM sys.indexes
        WHERE object_id = OBJECT_ID(N'dbo.DivisasUSD') AND name = N'IX_DivisasUSD_DivisasMasterId'
    )
        CREATE NONCLUSTERED INDEX IX_DivisasUSD_DivisasMasterId
            ON dbo.DivisasUSD (DivisasMasterId, Fecha);

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
