/* =============================================================================
   20261201 - 12 Revierte tabla DivisasUSD   (SOLO EMERGENCIA)

   Propósito: deshacer "20261201 - 11 Crea tabla DivisasUSD.sql": borra la tabla
   dbo.DivisasUSD (SE PIERDEN SUS DATOS, que vienen de xe.com) y vuelve a crear la
   vista calculada del script 09. Antes hay que volver el programa a la versión 1.8.0,
   que no carga la tabla.

   Destino:  base GJO_CCO (SQL Server 2017).
   Autor:    api_divisas (Claude Code), 01/12/2026.
   Re-ejecutable: sí.
   ============================================================================= */
USE GJO_CCO;
GO

DROP TABLE IF EXISTS dbo.DivisasUSD;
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
