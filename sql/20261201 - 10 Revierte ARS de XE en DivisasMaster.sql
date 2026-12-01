/* =============================================================================
   20261201 - 10 Revierte ARS de XE en DivisasMaster   (SOLO EMERGENCIA)

   Propósito: deshacer "20261201 - 09 Agrega ARS de XE a DivisasMaster.sql": vuelve la
   vista dbo.DivisasUSD a la del script 07 (ARS sin id) y borra la serie XE / ARS de la
   maestra con sus eventos. Antes hay que volver el programa a la versión 1.7.0: la
   1.8.0 volvería a dar de alta la serie en la próxima corrida.

   Destino:  base GJO_CCO (SQL Server 2017).
   Autor:    api_divisas (Claude Code), 01/12/2026.
   Re-ejecutable: sí.
   ============================================================================= */
USE GJO_CCO;
GO

CREATE OR ALTER VIEW dbo.DivisasUSD
AS
SELECT
    d.Fecha,
    d.Fuente,
    d.Simbolo,
    d.Divisa,
    CAST(CASE WHEN d.MonedaReferencia = N'USD' THEN d.Compra
              ELSE CAST(d.Compra AS FLOAT) / CAST(u.Compra AS FLOAT) END
         AS DECIMAL(38, 26)) AS Compra,
    CAST(CASE WHEN d.MonedaReferencia = N'USD' THEN d.Venta
              ELSE CAST(d.Venta AS FLOAT) / CAST(u.Venta AS FLOAT) END
         AS DECIMAL(38, 26)) AS Venta,
    CAST(CASE WHEN d.MonedaReferencia = N'USD' THEN d.Promedio
              ELSE CAST(d.Promedio AS FLOAT) / CAST(u.Promedio AS FLOAT) END
         AS DECIMAL(38, 26)) AS Promedio,
    d.DivisasMasterId,
    d.TipoCotizacion,
    CAST(N'USD' AS NVARCHAR(10)) AS MonedaReferencia,
    d.UnidadReferencia,
    d.CodigoMoneda
FROM dbo.Divisas AS d
JOIN dbo.Divisas AS u
  ON u.Fecha = d.Fecha AND u.Fuente = d.Fuente AND u.Simbolo = N'USD'
WHERE d.MonedaReferencia IN (N'USD', N'ARS')

UNION ALL

SELECT
    u.Fecha,
    u.Fuente,
    CAST(N'ARS' AS NVARCHAR(10)),
    CAST(N'Peso argentino' AS NVARCHAR(50)),
    CAST(1E0 / CAST(u.Compra AS FLOAT) AS DECIMAL(38, 26)),
    CAST(1E0 / CAST(u.Venta AS FLOAT) AS DECIMAL(38, 26)),
    CAST(1E0 / CAST(u.Promedio AS FLOAT) AS DECIMAL(38, 26)),
    CAST(NULL AS INT),
    u.TipoCotizacion,
    CAST(N'USD' AS NVARCHAR(10)),
    u.UnidadReferencia,
    CAST(N'ARS' AS NVARCHAR(10))
FROM dbo.Divisas AS u
WHERE u.Simbolo = N'USD' AND u.MonedaReferencia = N'ARS';
GO

SET NOCOUNT ON;
SET XACT_ABORT ON;
SET LOCK_TIMEOUT 60000;

BEGIN TRY
    BEGIN TRANSACTION;

    DELETE e
    FROM dbo.DivisasEvent AS e
    JOIN dbo.DivisasMaster AS m ON m.DivisasMasterId = e.DivisasMasterId
    WHERE m.Fuente = N'XE' AND m.Simbolo = N'ARS';

    DELETE FROM dbo.DivisasMaster WHERE Fuente = N'XE' AND Simbolo = N'ARS';

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
