"""Maestra de divisas (dbo.DivisasMaster) y sus eventos (dbo.DivisasEvent).

La maestra tiene una fila por divisa (Fuente + Simbolo) con su nombre actual. dbo.Divisas
se relaciona con ella por (Fuente, Simbolo, Divisa) con ON UPDATE CASCADE: cambiar el
nombre en la maestra lo cambia en toda la tabla. Además cada fila guarda DivisasMasterId
(igual que dbo.DivisasBlue; sql/20261130 - 03). Las tablas se crean con
sql/20261130 - 01 Crea DivisasMaster y DivisasEvent.sql y son compartidas con api_blue.

Eventos (solo hechos importantes, no errores):
  ALTA           divisa nueva en xe.com
  CAMBIO_NOMBRE  xe.com cambió el nombre (se aplica a toda la historia)
  BAJA           más de DIAS_BAJA días sin cotización
  REAPARECE      vuelve a tener cotización después de una baja
  CAMBIO_URL     cambió la dirección de xe.com (config.txt o redirección permanente)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from urllib.parse import urlsplit

from src.app.utils.informe import fmt_fecha

DIAS_BAJA = 30  # decisión del dueño (30/11/2026)

# Para distinguir en DivisasEvent el origen de un CAMBIO_URL.
DETALLE_URL_CONFIG = "config.txt"
DETALLE_URL_REDIRECCION = "redirección permanente de xe.com"


@dataclass
class Serie:
    simbolo: str
    divisa: str
    fecha_desde: date
    fecha_hasta: date | None
    ultima_fecha: date
    id: int | None = None  # DivisasMasterId; None hasta guardarla
    cambiada: bool = False


@dataclass(frozen=True)
class Evento:
    fecha: date
    tipo: str
    simbolo: str | None
    anterior: str | None
    nuevo: str | None
    detalle: str

    def texto(self) -> str:
        """Descripción corta para el log."""
        if self.tipo == "ALTA":
            return f"divisa nueva {self.simbolo} ({self.nuevo})"
        if self.tipo == "CAMBIO_NOMBRE":
            return f"{self.simbolo}: '{self.anterior}' pasa a '{self.nuevo}'"
        if self.tipo == "BAJA":
            return f"{self.simbolo} {self.detalle}"
        if self.tipo == "REAPARECE":
            return f"{self.simbolo} vuelve a aparecer"
        return f"{self.detalle}: {self.nuevo}"


ETIQUETAS = {
    "ALTA": "NUEVA",
    "CAMBIO_NOMBRE": "NOMBRE",
    "BAJA": "BAJA",
    "REAPARECE": "REAPARECE",
    "CAMBIO_URL": "URL",
}


def base_url(url: str) -> str:
    """Esquema, sitio y ruta (sin parámetros): lo que identifica la dirección."""
    partes = urlsplit(url)
    return f"{partes.scheme}://{partes.netloc}{partes.path}"


@dataclass
class MaestroDivisas:
    """Lógica de la maestra en memoria; guardar() la escribe en la base."""

    series: dict[str, Serie]
    fuente: str = "XE"
    ultima_url_config: str | None = None
    ultima_url_redireccion: str | None = None
    pendientes: list[Evento] = field(default_factory=list)
    registrados: list[Evento] = field(default_factory=list)

    # ---- reglas -------------------------------------------------------------
    def nombre_para(self, simbolo: str, nombre_xe: str, fecha: date) -> str:
        """Nombre con el que se guarda la cotización; registra alta, reaparición y cambio."""
        serie = self.series.get(simbolo)
        if serie is None:
            serie = Serie(simbolo, nombre_xe, fecha, None, fecha, cambiada=True)
            self.series[simbolo] = serie
            self._evento(fecha, "ALTA", simbolo, None, nombre_xe, "Primera cotización en xe.com")
            return serie.divisa

        if serie.fecha_hasta is not None and fecha > serie.fecha_hasta:
            self._evento(
                fecha,
                "REAPARECE",
                simbolo,
                None,
                None,
                f"Vuelve después de la baja del {fmt_fecha(serie.fecha_hasta)}",
            )
            serie.fecha_hasta = None
            serie.cambiada = True

        # Solo con datos del día más reciente: al recargar fechas viejas, xe.com puede
        # mostrar otro nombre y no debe deshacer el actual.
        if nombre_xe != serie.divisa and fecha >= serie.ultima_fecha:
            self._evento(
                fecha,
                "CAMBIO_NOMBRE",
                simbolo,
                serie.divisa,
                nombre_xe,
                "xe.com cambió el nombre; se aplica a toda la historia",
            )
            serie.divisa = nombre_xe
            serie.cambiada = True

        if fecha > serie.ultima_fecha:
            serie.ultima_fecha = fecha
            serie.cambiada = True
        if fecha < serie.fecha_desde:
            serie.fecha_desde = fecha
            serie.cambiada = True
        return serie.divisa

    def id_de(self, simbolo: str) -> int:
        """DivisasMasterId de la serie (dbo.Divisas lo exige en cada fila). Después de guardar()."""
        serie = self.series[simbolo]
        if serie.id is None:
            raise ValueError(f"la serie {simbolo} todavía no se guardó en DivisasMaster")
        return serie.id

    def cerrar_bajas(self) -> None:
        """Baja de las divisas vigentes con más de DIAS_BAJA días sin cotización.

        Se compara con la última fecha cargada de cualquier divisa (no con hoy): si
        xe.com no respondió, nadie avanza y no hay bajas falsas.
        """
        if not self.series:
            return
        referencia = max(s.ultima_fecha for s in self.series.values())
        limite = referencia - timedelta(days=DIAS_BAJA)
        for serie in self.series.values():
            if serie.fecha_hasta is None and serie.ultima_fecha < limite:
                serie.fecha_hasta = serie.ultima_fecha
                serie.cambiada = True
                dias = (referencia - serie.ultima_fecha).days
                self._evento(
                    serie.ultima_fecha,
                    "BAJA",
                    serie.simbolo,
                    None,
                    None,
                    f"sin cotización en xe.com desde hace {dias} días",
                )

    def revisar_url_config(self, fecha: date, url: str) -> None:
        if url != self.ultima_url_config:
            detalle = DETALLE_URL_CONFIG + ("" if self.ultima_url_config else " (inicial)")
            self._evento(fecha, "CAMBIO_URL", None, self.ultima_url_config, url, detalle)
            self.ultima_url_config = url

    def notar_redireccion(self, fecha: date, url_final: str) -> None:
        nueva = base_url(url_final)
        if nueva != self.ultima_url_redireccion:
            self._evento(
                fecha,
                "CAMBIO_URL",
                None,
                self.ultima_url_redireccion,
                nueva,
                DETALLE_URL_REDIRECCION,
            )
            self.ultima_url_redireccion = nueva

    def _evento(self, fecha, tipo, simbolo, anterior, nuevo, detalle) -> None:
        self.pendientes.append(Evento(fecha, tipo, simbolo, anterior, nuevo, detalle))

    # ---- base de datos ------------------------------------------------------
    @classmethod
    def cargar(cls, conn, fuente: str = "XE") -> MaestroDivisas:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT DivisasMasterId, Simbolo, Divisa, FechaDesde, FechaHasta, UltimaFecha
            FROM GJO_CCO.dbo.DivisasMaster
            WHERE Fuente = ?
            """,
            (fuente,),
        )
        series = {
            r[1]: Serie(
                simbolo=r[1],
                divisa=r[2],
                fecha_desde=r[3],
                fecha_hasta=r[4],
                ultima_fecha=r[5],
                id=r[0],
            )
            for r in cur.fetchall()
        }
        urls = {}
        for detalle in (DETALLE_URL_CONFIG, DETALLE_URL_REDIRECCION):
            cur.execute(
                """
                SELECT TOP (1) ValorNuevo
                FROM GJO_CCO.dbo.DivisasEvent
                WHERE Fuente = ? AND Tipo = N'CAMBIO_URL' AND Detalle LIKE ?
                ORDER BY DivisasEventId DESC
                """,
                (fuente, detalle + "%"),
            )
            fila = cur.fetchone()
            urls[detalle] = fila[0] if fila else None
        cur.close()
        return cls(
            series=series,
            fuente=fuente,
            ultima_url_config=urls[DETALLE_URL_CONFIG],
            ultima_url_redireccion=urls[DETALLE_URL_REDIRECCION],
        )

    def guardar(self, cursor) -> list[Evento]:
        """Escribe series nuevas o cambiadas y los eventos pendientes (sin commit).

        Va antes de insertar las cotizaciones del día: la relación exige que la serie
        exista con ese nombre. Un cambio de nombre se propaga solo (ON UPDATE CASCADE).
        """
        for serie in self.series.values():
            if not serie.cambiada:
                continue
            if serie.id is None:
                cursor.execute(
                    """
                    INSERT INTO GJO_CCO.dbo.DivisasMaster
                        (Fuente, Simbolo, TipoCotizacion, Divisa,
                         FechaDesde, FechaHasta, UltimaFecha)
                    OUTPUT INSERTED.DivisasMasterId
                    VALUES (?, ?, N'REFERENCIAL', ?, ?, ?, ?)
                    """,
                    (
                        self.fuente,
                        serie.simbolo,
                        serie.divisa,
                        serie.fecha_desde,
                        serie.fecha_hasta,
                        serie.ultima_fecha,
                    ),
                )
                serie.id = int(cursor.fetchone()[0])
            else:
                cursor.execute(
                    """
                    UPDATE GJO_CCO.dbo.DivisasMaster
                    SET Divisa = ?, FechaDesde = ?, FechaHasta = ?, UltimaFecha = ?,
                        FechaModificacion = SYSDATETIME()
                    WHERE DivisasMasterId = ?
                    """,
                    (
                        serie.divisa,
                        serie.fecha_desde,
                        serie.fecha_hasta,
                        serie.ultima_fecha,
                        serie.id,
                    ),
                )
            serie.cambiada = False

        escritos = list(self.pendientes)
        for ev in escritos:
            serie = self.series.get(ev.simbolo) if ev.simbolo else None
            cursor.execute(
                """
                INSERT INTO GJO_CCO.dbo.DivisasEvent
                    (Fecha, Tipo, Fuente, DivisasMasterId, ValorAnterior, ValorNuevo, Detalle)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ev.fecha,
                    ev.tipo,
                    self.fuente,
                    serie.id if serie else None,
                    ev.anterior,
                    ev.nuevo,
                    ev.detalle,
                ),
            )
        self.pendientes.clear()
        self.registrados.extend(escritos)
        return escritos
