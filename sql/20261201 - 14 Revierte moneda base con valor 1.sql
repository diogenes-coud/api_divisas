/* =============================================================================
   20261201 - 14 Revierte moneda base con valor 1   (SOLO EMERGENCIA)

   Propósito: deshacer "20261201 - 13 Agrega moneda base con valor 1.sql": borra ARS de
   dbo.Divisas (solo en fechas con base ARS) y USD de dbo.DivisasUSD. Antes hay que
   volver el programa a la versión 1.9.1, que no guarda la moneda base (la 1.10.0 la
   volvería a cargar). No toca el USD = 1 de dbo.Divisas anterior al 16/11/2001, que
   siempre estuvo.

   Destino:  base GJO_CCO (SQL Server 2017).
   Autor:    api_divisas (Claude Code), 01/12/2026.
   Re-ejecutable: sí.
   ============================================================================= */
USE GJO_CCO;
GO

SET NOCOUNT ON;
SET XACT_ABORT ON;
SET LOCK_TIMEOUT 60000;

BEGIN TRY
    BEGIN TRANSACTION;

    DELETE FROM dbo.Divisas
    WHERE Fuente = N'XE' AND Simbolo = N'ARS' AND MonedaReferencia = N'ARS';

    DELETE FROM dbo.DivisasUSD
    WHERE Fuente = N'XE' AND Simbolo = N'USD';

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
