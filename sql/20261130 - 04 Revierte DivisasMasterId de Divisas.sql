/* =============================================================================
   20261130 - 04 Revierte DivisasMasterId de Divisas   (SOLO EMERGENCIA)

   Propósito: deshacer "20261130 - 03 Relaciona Divisas con DivisasMaster por id.sql":
   quita el índice, la relación y la columna DivisasMasterId de dbo.Divisas.
   No toca ningún otro dato. Antes de ejecutarlo hay que volver el programa a la
   versión 1.3.0, que no escribe la columna (la 1.4.0 falla sin ella).

   Destino:  base GJO_CCO (SQL Server 2017).
   Autor:    api_divisas (Claude Code), 30/11/2026.
   Re-ejecutable: sí.
   ============================================================================= */
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET LOCK_TIMEOUT 60000;

BEGIN TRY
    BEGIN TRANSACTION;

    IF EXISTS (
        SELECT 1 FROM GJO_CCO.sys.indexes
        WHERE object_id = OBJECT_ID(N'GJO_CCO.dbo.Divisas')
          AND name = N'IX_Divisas_DivisasMasterId'
    )
        DROP INDEX IX_Divisas_DivisasMasterId ON GJO_CCO.dbo.Divisas;

    IF OBJECT_ID(N'GJO_CCO.dbo.FK_Divisas_DivisasMasterId', N'F') IS NOT NULL
        ALTER TABLE GJO_CCO.dbo.Divisas DROP CONSTRAINT FK_Divisas_DivisasMasterId;

    IF COL_LENGTH(N'GJO_CCO.dbo.Divisas', N'DivisasMasterId') IS NOT NULL
        ALTER TABLE GJO_CCO.dbo.Divisas DROP COLUMN DivisasMasterId;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
