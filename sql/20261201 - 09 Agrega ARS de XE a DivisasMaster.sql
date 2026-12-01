/* =============================================================================
   20261201 - 09 Agrega ARS de XE a DivisasMaster

   Propósito (pedido del dueño): el peso argentino de XE no tenía serie en la maestra.
   xe.com lo publica en la tabla con base ARS ("Peso argentino", valor 1), pero el
   programa no lo guarda en dbo.Divisas porque es la moneda base; en la vista
   dbo.DivisasUSD aparecía (1 / USD) con DivisasMasterId NULL.
     - Serie XE / ARS 'Peso argentino', REFERENCIAL, desde el 16/11/2001 (primera tabla
       con base ARS; las tablas con base USD anteriores no incluyen ARS), vigente,
       UltimaFecha = última fecha de dbo.Divisas. Evento ALTA.
     - La vista dbo.DivisasUSD toma el id y el nombre de esa serie para ARS.
   El programa (versión 1.8.0) mantiene al día esa serie aunque no inserte la fila.

   Destino:  base GJO_CCO (SQL Server 2017, compatibilidad 140), servidor de config.txt.
   Autor:    api_divisas (Claude Code, pedido del dueño), 01/12/2026.
   Prueba:   no hay entorno de prueba (SQL-009): se ejecuta en producción. Solo agrega
             una fila a la maestra, un evento y cambia la vista (no guarda datos).
   Re-ejecutable: sí.
   Reversión: "20261201 - 10 Revierte ARS de XE en DivisasMaster.sql".
   ============================================================================= */
USE GJO_CCO;
GO

SET NOCOUNT ON;
SET XACT_ABORT ON;
SET LOCK_TIMEOUT 60000;

BEGIN TRY
    BEGIN TRANSACTION;

    IF NOT EXISTS (
        SELECT 1 FROM dbo.DivisasMaster WHERE Fuente = N'XE' AND Simbolo = N'ARS'
    )
    BEGIN
        INSERT INTO dbo.DivisasMaster
            (Fuente, Simbolo, TipoCotizacion, Divisa, FechaDesde, FechaHasta, UltimaFecha)
        SELECT N'XE', N'ARS', N'REFERENCIAL', N'Peso argentino', '2001-11-16', NULL,
               MAX(Fecha)
        FROM dbo.Divisas
        WHERE Fuente = N'XE';

        INSERT INTO dbo.DivisasEvent
            (Fecha, Tipo, Fuente, DivisasMasterId, ValorAnterior, ValorNuevo, Detalle)
        SELECT '2001-11-16', N'ALTA', N'XE', DivisasMasterId, NULL, Divisa,
               N'Moneda base de xe.com desde el 16/11/2001 (no se guarda en Divisas; '
               + N'en DivisasUSD = 1 / USD)'
        FROM dbo.DivisasMaster
        WHERE Fuente = N'XE' AND Simbolo = N'ARS';
    END;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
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
    COALESCE(m.Divisa, CAST(N'Peso argentino' AS NVARCHAR(50))),
    CAST(1E0 / CAST(u.Compra AS FLOAT) AS DECIMAL(38, 26)),
    CAST(1E0 / CAST(u.Venta AS FLOAT) AS DECIMAL(38, 26)),
    CAST(1E0 / CAST(u.Promedio AS FLOAT) AS DECIMAL(38, 26)),
    m.DivisasMasterId,
    u.TipoCotizacion,
    CAST(N'USD' AS NVARCHAR(10)),
    u.UnidadReferencia,
    CAST(N'ARS' AS NVARCHAR(10))
FROM dbo.Divisas AS u
LEFT JOIN dbo.DivisasMaster AS m
  ON m.Fuente = u.Fuente AND m.Simbolo = N'ARS'
WHERE u.Simbolo = N'USD' AND u.MonedaReferencia = N'ARS';
GO
