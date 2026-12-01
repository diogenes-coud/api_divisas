/* =============================================================================
   20261130 - 07 Crea vista DivisasUSD

   Propósito: las cotizaciones de dbo.Divisas con referencia USD (pedido del dueño:
   xe.com usa el USD como moneda principal). Mismas columnas que dbo.Divisas, con
   MonedaReferencia = 'USD':
     - filas con MonedaReferencia 'USD' (hasta el 15/11/2001): el valor tal cual;
     - filas con MonedaReferencia 'ARS' (desde el 16/11/2001): valor / USD del mismo día
       (pesos por unidad / pesos por dólar = dólares por unidad);
     - ARS (la moneda base, que dbo.Divisas no guarda): 1 / USD del mismo día, desde el
       16/11/2001. No tiene serie en la maestra (DivisasMasterId NULL).
   La división se hace en FLOAT (15-17 cifras significativas) y vuelve a
   DECIMAL(38,26): dividir dos DECIMAL(38,26) deja solo 6 decimales en SQL Server.
   No guarda datos: se calcula al consultar.

   Destino:  base GJO_CCO (SQL Server 2017, compatibilidad 140), servidor de config.txt.
   Autor:    api_divisas (Claude Code, pedido del dueño), 30/11/2026.
   Re-ejecutable: sí (CREATE OR ALTER).
   Reversión: "20261130 - 08 Revierte vista DivisasUSD.sql".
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
