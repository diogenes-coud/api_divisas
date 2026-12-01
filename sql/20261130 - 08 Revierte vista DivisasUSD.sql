/* =============================================================================
   20261130 - 08 Revierte vista DivisasUSD

   Propósito: deshacer "20261130 - 07 Crea vista DivisasUSD.sql". La vista no guarda
   datos: borrarla no pierde nada.

   Destino:  base GJO_CCO (SQL Server 2017).
   Autor:    api_divisas (Claude Code), 30/11/2026.
   Re-ejecutable: sí.
   ============================================================================= */
USE GJO_CCO;
GO

DROP VIEW IF EXISTS dbo.DivisasUSD;
GO
