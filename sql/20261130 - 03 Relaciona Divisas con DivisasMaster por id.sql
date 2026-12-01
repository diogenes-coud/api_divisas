/* =============================================================================
   20261130 - 03 Relaciona Divisas con DivisasMaster por id

   Propósito: que cada fila de dbo.Divisas apunte a su serie de la maestra por id,
   igual que dbo.DivisasBlue (api_blue, "20261130 - 01 Relaciona DivisasBlue con
   DivisasMaster.sql"). Decisión del dueño: DivisasMaster y DivisasEvent son comunes;
   Divisas y DivisasBlue siguen separadas pero simétricas.
     - Columna DivisasMasterId INT NOT NULL.
     - FK_Divisas_DivisasMasterId (DivisasMasterId) -> DivisasMaster, NO ACTION
       (el id no cambia nunca; el nombre sigue en cascada por FK_Divisas_DivisasMaster).
     - Índice IX_Divisas_DivisasMasterId (DivisasMasterId, Fecha).

   Destino:  base GJO_CCO (SQL Server 2017, compatibilidad 140), servidor de config.txt.
   Autor:    api_divisas (Claude Code, pedido del dueño), 30/11/2026.
   Prueba:   no hay entorno de prueba (SQL-009): se ejecuta en producción. No modifica
             datos existentes (solo agrega la columna y la completa), así que la
             reversión es quitarla: "20261130 - 04 Revierte DivisasMasterId de Divisas.sql".
   Lotes:    dos, separados por GO. ALTER ... ADD en un lote propio, porque el segundo
             lote compila referencias a la columna nueva.
   Bloqueos: LOCK_TIMEOUT de 60 s: si otra sesión tiene tomada la tabla, falla y no
             cambia nada (en api_blue un bloqueo así trabó el script más de 20 minutos).
   Re-ejecutable: sí. Cada paso verifica el estado; una segunda corrida no cambia nada.
   ============================================================================= */
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET LOCK_TIMEOUT 60000;

/* ---- Lote 1: columna (admite NULL mientras se completa) -------------------- */
IF COL_LENGTH(N'GJO_CCO.dbo.Divisas', N'DivisasMasterId') IS NULL
    ALTER TABLE GJO_CCO.dbo.Divisas ADD DivisasMasterId INT NULL;
GO

SET NOCOUNT ON;
SET XACT_ABORT ON;
SET LOCK_TIMEOUT 60000;

BEGIN TRY
    BEGIN TRANSACTION;

    /* ---- 2. Completar el id por (Fuente, Simbolo) -------------------------- */
    UPDATE d
    SET d.DivisasMasterId = m.DivisasMasterId
    FROM GJO_CCO.dbo.Divisas AS d
    JOIN GJO_CCO.dbo.DivisasMaster AS m
      ON m.Fuente = d.Fuente AND m.Simbolo = d.Simbolo
    WHERE d.DivisasMasterId IS NULL
       OR d.DivisasMasterId <> m.DivisasMasterId;

    /* ---- 3. Control: ninguna fila sin serie -------------------------------- */
    IF EXISTS (SELECT 1 FROM GJO_CCO.dbo.Divisas WHERE DivisasMasterId IS NULL)
        THROW 50031, N'Hay filas de Divisas sin serie en DivisasMaster: no se sigue.', 1;

    /* ---- 4. NOT NULL ------------------------------------------------------- */
    IF EXISTS (
        SELECT 1 FROM GJO_CCO.sys.columns
        WHERE object_id = OBJECT_ID(N'GJO_CCO.dbo.Divisas')
          AND name = N'DivisasMasterId' AND is_nullable = 1
    )
        ALTER TABLE GJO_CCO.dbo.Divisas ALTER COLUMN DivisasMasterId INT NOT NULL;

    /* ---- 5. Relación por id ------------------------------------------------ */
    IF OBJECT_ID(N'GJO_CCO.dbo.FK_Divisas_DivisasMasterId', N'F') IS NULL
        ALTER TABLE GJO_CCO.dbo.Divisas WITH CHECK
            ADD CONSTRAINT FK_Divisas_DivisasMasterId
            FOREIGN KEY (DivisasMasterId)
            REFERENCES GJO_CCO.dbo.DivisasMaster (DivisasMasterId);

    /* ---- 6. Índice --------------------------------------------------------- */
    IF NOT EXISTS (
        SELECT 1 FROM GJO_CCO.sys.indexes
        WHERE object_id = OBJECT_ID(N'GJO_CCO.dbo.Divisas')
          AND name = N'IX_Divisas_DivisasMasterId'
    )
        CREATE NONCLUSTERED INDEX IX_Divisas_DivisasMasterId
            ON GJO_CCO.dbo.Divisas (DivisasMasterId, Fecha);

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
