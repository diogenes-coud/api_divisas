/* =============================================================================
   20261130 - 02 Revierte DivisasMaster y DivisasEvent   (SOLO EMERGENCIA)

   Propósito: deshacer "20261130 - 01 Crea DivisasMaster y DivisasEvent.sql":
     - quita la relación en cascada de dbo.Divisas;
     - devuelve a las filas de CNH su nombre anterior, desde dbo.DivisasRespaldo20261130;
     - borra dbo.DivisasEvent y dbo.DivisasMaster.
   Orden obligatorio (si no, este script se detiene sin cambiar nada):
     1. "20261130 - 04 Revierte DivisasMasterId de Divisas.sql" (api_divisas), con el
        programa vuelto a la versión 1.3.0;
     2. la reversión de api_blue que quita FK_DivisasBlue_DivisasMasterId y
        FK_DivisasBlue_DivisasMaster de dbo.DivisasBlue (coordinar con api_blue: la
        maestra es compartida y también tiene sus series);
     3. recién entonces este script.
   Se pierden los eventos registrados desde la creación. Los cambios de nombre hechos
   después en la maestra quedan aplicados en dbo.Divisas (no hay respaldo de esos).

   Destino:  base GJO_CCO (SQL Server 2017).
   Autor:    api_divisas (Claude Code), 30/11/2026.
   Re-ejecutable: sí.
   ============================================================================= */
SET NOCOUNT ON;
SET XACT_ABORT ON;

BEGIN TRY
    -- Nada más puede depender de la maestra (ver "Orden obligatorio").
    IF EXISTS (
        SELECT 1 FROM GJO_CCO.sys.foreign_keys
        WHERE referenced_object_id = OBJECT_ID(N'GJO_CCO.dbo.DivisasMaster')
          AND name NOT IN (N'FK_Divisas_DivisasMaster', N'FK_DivisasEvent_DivisasMaster')
    )
        THROW 50021, N'Otra tabla depende de DivisasMaster: revertir antes el script 04 y lo de api_blue.', 1;

    BEGIN TRANSACTION;

    IF OBJECT_ID(N'GJO_CCO.dbo.FK_Divisas_DivisasMaster', N'F') IS NOT NULL
        ALTER TABLE GJO_CCO.dbo.Divisas DROP CONSTRAINT FK_Divisas_DivisasMaster;

    IF OBJECT_ID(N'GJO_CCO.dbo.DivisasRespaldo20261130', N'U') IS NOT NULL
        UPDATE d
        SET d.Divisa = r.Divisa
        FROM GJO_CCO.dbo.Divisas AS d
        JOIN GJO_CCO.dbo.DivisasRespaldo20261130 AS r
          ON r.Fecha = d.Fecha AND r.Fuente = d.Fuente AND r.Simbolo = d.Simbolo
        WHERE d.Divisa <> r.Divisa;

    DROP TABLE IF EXISTS GJO_CCO.dbo.DivisasEvent;
    DROP TABLE IF EXISTS GJO_CCO.dbo.DivisasMaster;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
