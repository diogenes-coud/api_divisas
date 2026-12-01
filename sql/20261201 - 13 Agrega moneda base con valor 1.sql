/* =============================================================================
   20261201 - 13 Agrega moneda base con valor 1

   Propósito (pedido del dueño): que cada día de cada tabla tenga también su moneda
   base, con valor 1. Es redundante, pero deja los días completos:
     - dbo.Divisas:    ARS = 1 en cada fecha con MonedaReferencia 'ARS' (desde el
                       16/11/2001). Antes la base era USD y el USD = 1 ya está guardado;
                       ARS no se agrega ahí porque xe.com no lo publicaba.
     - dbo.DivisasUSD: USD = 1 en cada fecha cargada.
   Desde la versión 1.10.0 el programa guarda esa fila tal como la publica xe.com; este
   script completa las fechas anteriores. Se puede volver a ejecutar cuando termine la
   carga de la historia de DivisasUSD (que corrió con la versión anterior).
   Usa las series de la maestra (XE / ARS y XE / USD): su nombre e id.

   Destino:  base GJO_CCO (SQL Server 2017, compatibilidad 140), servidor de config.txt.
   Autor:    api_divisas (Claude Code, pedido del dueño), 01/12/2026.
   Prueba:   no hay entorno de prueba (SQL-009): se ejecuta en producción. Solo agrega
             filas; no modifica las existentes.
   Re-ejecutable: sí (no repite filas).
   Reversión: "20261201 - 14 Revierte moneda base con valor 1.sql".
   ============================================================================= */
USE GJO_CCO;
GO

SET NOCOUNT ON;
SET XACT_ABORT ON;
SET LOCK_TIMEOUT 60000;

BEGIN TRY
    BEGIN TRANSACTION;

    IF NOT EXISTS (SELECT 1 FROM dbo.DivisasMaster WHERE Fuente = N'XE' AND Simbolo = N'ARS')
       OR NOT EXISTS (SELECT 1 FROM dbo.DivisasMaster WHERE Fuente = N'XE' AND Simbolo = N'USD')
        THROW 50131, N'Faltan las series XE / ARS o XE / USD en DivisasMaster.', 1;

    /* ---- dbo.Divisas: ARS = 1 en las fechas con base ARS ------------------- */
    INSERT INTO dbo.Divisas
        (Fecha, Fuente, Simbolo, Divisa, Compra, Venta, Promedio, DivisasMasterId,
         TipoCotizacion, MonedaReferencia, UnidadReferencia, CodigoMoneda)
    SELECT f.Fecha, m.Fuente, m.Simbolo, m.Divisa, 1, 1, 1, m.DivisasMasterId,
           N'REFERENCIAL', N'ARS', 1, m.Simbolo
    FROM (
        SELECT DISTINCT Fecha FROM dbo.Divisas
        WHERE Fuente = N'XE' AND MonedaReferencia = N'ARS'
    ) AS f
    JOIN dbo.DivisasMaster AS m ON m.Fuente = N'XE' AND m.Simbolo = N'ARS'
    WHERE NOT EXISTS (
        SELECT 1 FROM dbo.Divisas AS d
        WHERE d.Fecha = f.Fecha AND d.Fuente = m.Fuente AND d.Simbolo = m.Simbolo
    );

    /* ---- dbo.DivisasUSD: USD = 1 en cada fecha ------------------------------ */
    INSERT INTO dbo.DivisasUSD
        (Fecha, Fuente, Simbolo, Divisa, Compra, Venta, Promedio, DivisasMasterId,
         TipoCotizacion, MonedaReferencia, UnidadReferencia, CodigoMoneda)
    SELECT f.Fecha, m.Fuente, m.Simbolo, m.Divisa, 1, 1, 1, m.DivisasMasterId,
           N'REFERENCIAL', N'USD', 1, m.Simbolo
    FROM (SELECT DISTINCT Fecha FROM dbo.DivisasUSD WHERE Fuente = N'XE') AS f
    JOIN dbo.DivisasMaster AS m ON m.Fuente = N'XE' AND m.Simbolo = N'USD'
    WHERE NOT EXISTS (
        SELECT 1 FROM dbo.DivisasUSD AS u
        WHERE u.Fecha = f.Fecha AND u.Fuente = m.Fuente AND u.Simbolo = m.Simbolo
    );

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
