/* =============================================================================
   20261130 - 06 Revierte columnas de DivisasBlue en Divisas   (SOLO EMERGENCIA)

   Propósito: deshacer "20261130 - 05 Agrega columnas de DivisasBlue a Divisas.sql":
   quita TipoCotizacion, MonedaReferencia, UnidadReferencia y CodigoMoneda de
   dbo.Divisas y vuelve a NULL el TipoCotizacion de las series de XE en la maestra.
   No toca ningún otro dato. Antes de ejecutarlo hay que volver el programa a la
   versión 1.4.x, que no escribe esas columnas (la 1.5.0 falla sin ellas).

   Destino:  base GJO_CCO (SQL Server 2017).
   Autor:    api_divisas (Claude Code), 30/11/2026.
   Re-ejecutable: sí.
   ============================================================================= */
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET LOCK_TIMEOUT 60000;

BEGIN TRY
    BEGIN TRANSACTION;

    IF OBJECT_ID(N'GJO_CCO.dbo.DF_Divisas_MonedaReferencia', N'D') IS NOT NULL
        ALTER TABLE GJO_CCO.dbo.Divisas DROP CONSTRAINT DF_Divisas_MonedaReferencia;
    IF OBJECT_ID(N'GJO_CCO.dbo.DF_Divisas_UnidadReferencia', N'D') IS NOT NULL
        ALTER TABLE GJO_CCO.dbo.Divisas DROP CONSTRAINT DF_Divisas_UnidadReferencia;

    IF COL_LENGTH(N'GJO_CCO.dbo.Divisas', N'TipoCotizacion') IS NOT NULL
        ALTER TABLE GJO_CCO.dbo.Divisas DROP COLUMN TipoCotizacion;
    IF COL_LENGTH(N'GJO_CCO.dbo.Divisas', N'MonedaReferencia') IS NOT NULL
        ALTER TABLE GJO_CCO.dbo.Divisas DROP COLUMN MonedaReferencia;
    IF COL_LENGTH(N'GJO_CCO.dbo.Divisas', N'UnidadReferencia') IS NOT NULL
        ALTER TABLE GJO_CCO.dbo.Divisas DROP COLUMN UnidadReferencia;
    IF COL_LENGTH(N'GJO_CCO.dbo.Divisas', N'CodigoMoneda') IS NOT NULL
        ALTER TABLE GJO_CCO.dbo.Divisas DROP COLUMN CodigoMoneda;

    UPDATE GJO_CCO.dbo.DivisasMaster
    SET TipoCotizacion = NULL, FechaModificacion = SYSDATETIME()
    WHERE Fuente = N'XE' AND TipoCotizacion = N'REFERENCIAL';

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
