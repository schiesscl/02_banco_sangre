import json
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from app.database import INSERTAR_UNIDAD, ORIGEN, BaseDatos, leer_umbrales
from app.domain import (
    ESTADOS,
    GRUPOS,
    REFERENCIA,
    TRANSICIONES,
    VIDA_UTIL,
    elegible,
    mensaje_vencimiento,
    nivel_compatibilidad,
    vencimiento,
)
from app.n231 import Catalogos, DatosInvalidos
from app.schemas import Donacion, Solicitud


class Conflicto(ValueError):
    """La unidad existe o la transición solicitada no se puede aplicar."""


class UnidadInexistente(LookupError):
    """La unidad indicada no existe."""


@dataclass(frozen=True)
class Reserva:
    resultado: dict
    repetida: bool = False


class BancoSangre:
    def __init__(
        self, base: BaseDatos, catalogos: Catalogos, umbrales: dict[str, int], ventanas: dict[str, int]
    ):
        self.base = base
        self.catalogos = catalogos
        self.umbrales = umbrales
        self.ventanas = ventanas

    @classmethod
    def abrir(cls, ruta: Path, origen: Path = ORIGEN) -> BancoSangre:
        catalogos = Catalogos(origen)
        umbrales, ventanas = leer_umbrales(origen)
        base = BaseDatos(ruta)
        base.inicializar()
        base.cargar(origen)
        return cls(base, catalogos, umbrales, ventanas)

    @staticmethod
    def _historial(
        conexion: sqlite3.Connection,
        unidad_id: str,
        anterior: str | None,
        nuevo: str,
        fecha_hora: datetime,
        motivo: str | None = None,
        request_id: str | None = None,
    ) -> None:
        conexion.execute(
            """
            INSERT INTO historial_estados
                (unidad_id, estado_anterior, estado_nuevo, fecha_hora, motivo, request_id)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (unidad_id, anterior, nuevo, fecha_hora.isoformat(), motivo, request_id),
        )

    @classmethod
    def _cambiar_estado(
        cls,
        conexion: sqlite3.Connection,
        unidad: sqlite3.Row,
        nuevo: str,
        fecha_hora: datetime,
        motivo: str | None = None,
        request_id: str | None = None,
    ) -> None:
        anterior = unidad["estado"]
        if nuevo not in TRANSICIONES[anterior]:
            raise Conflicto(f"transición inválida de {anterior} a {nuevo}")
        if nuevo != "reservada":
            request_id = unidad["request_id"]
        conexion.execute(
            """
            UPDATE unidades
            SET estado = ?, reservada_en = ?, request_id = ?, motivo = ?
            WHERE unidad_id = ?
            """,
            (
                nuevo,
                fecha_hora.isoformat() if nuevo == "reservada" else None,
                request_id if nuevo == "reservada" else None,
                motivo if nuevo == "descartada" else None,
                unidad["unidad_id"],
            ),
        )
        cls._historial(conexion, unidad["unidad_id"], anterior, nuevo, fecha_hora, motivo, request_id)

    @classmethod
    def _barrer(cls, conexion: sqlite3.Connection, fecha_hora: datetime) -> None:
        vencidas = conexion.execute(
            """
            SELECT * FROM unidades
            WHERE estado IN ('disponible', 'reservada') AND fecha_vencimiento < ?
            ORDER BY unidad_id
            """,
            (fecha_hora.date().isoformat(),),
        ).fetchall()
        for unidad in vencidas:
            cls._cambiar_estado(conexion, unidad, "descartada", fecha_hora, motivo="vencida")

        if fecha_hora.date() == date.min:
            return
        limite = (fecha_hora - timedelta(hours=24)).isoformat()
        reservas = conexion.execute(
            """
            SELECT * FROM unidades
            WHERE estado = 'reservada' AND reservada_en <= ?
            ORDER BY unidad_id
            """,
            (limite,),
        ).fetchall()
        for unidad in reservas:
            cls._cambiar_estado(
                conexion, unidad, "disponible", fecha_hora, motivo="reserva_caducada"
            )

    def reservar(self, solicitud: Solicitud, referencia: datetime = REFERENCIA) -> Reserva:
        fecha_hora = solicitud.fecha_hora or referencia
        with self.base.transaccion() as conexion:
            self._barrer(conexion, fecha_hora)
            previa = conexion.execute(
                "SELECT resultado FROM solicitudes_procesadas WHERE request_id = ?",
                (solicitud.request_id,),
            ).fetchone()
            if previa is not None:
                return Reserva(json.loads(previa["resultado"]), repetida=True)

            enriquecimiento = self.catalogos.enriquecer(
                solicitud.establecimiento_deis, solicitud.tipo_identificador
            )
            candidatas = []
            for unidad in conexion.execute(
                "SELECT * FROM unidades WHERE estado = 'disponible' AND componente = ?",
                (solicitud.componente,),
            ):
                nivel = nivel_compatibilidad(
                    unidad["grupo"], solicitud.receptor_grupo, solicitud.componente
                )
                if nivel is not None:
                    candidatas.append((nivel, unidad["fecha_vencimiento"], unidad["unidad_id"], unidad))
            candidatas.sort(key=lambda candidata: candidata[:3])
            aceptada = len(candidatas) >= solicitud.cantidad
            asignadas = []
            if aceptada:
                for _, _, unidad_id, unidad in candidatas[:solicitud.cantidad]:
                    self._cambiar_estado(
                        conexion, unidad, "reservada", fecha_hora, request_id=solicitud.request_id
                    )
                    asignadas.append(unidad_id)

            resultado = {
                "request_id": solicitud.request_id,
                "aceptada": aceptada,
                "cantidad_solicitada": solicitud.cantidad,
                "cantidad_disponible": len(candidatas),
                "unidades_asignadas": asignadas,
                **enriquecimiento,
            }
            if not aceptada:
                resultado["motivo"] = (
                    "rechazada: sin unidades compatibles"
                    if not candidatas else "rechazada: stock compatible insuficiente"
                )
            conexion.execute(
                """
                INSERT INTO solicitudes_procesadas
                    (request_id, fecha_hora, receptor_grupo, componente, cantidad, aceptada, resultado)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    solicitud.request_id, fecha_hora.isoformat(), solicitud.receptor_grupo,
                    solicitud.componente, solicitud.cantidad, aceptada,
                    json.dumps(resultado, ensure_ascii=False),
                ),
            )
            return Reserva(resultado)

    def registrar_donacion(self, donacion: Donacion, fecha_hora: datetime = REFERENCIA) -> dict:
        try:
            caducidad = vencimiento(donacion.componente, donacion.fecha_extraccion)
        except OverflowError:
            raise DatosInvalidos("fecha_extraccion fuera de rango para el componente") from None
        with self.base.transaccion() as conexion:
            if self._buscar_unidad(conexion, donacion.unidad_id) is not None:
                raise Conflicto("unidad_id ya registrado")
            conexion.execute(
                INSERTAR_UNIDAD,
                (
                    donacion.unidad_id, donacion.grupo, donacion.componente,
                    donacion.fecha_extraccion.isoformat(), caducidad.isoformat(), "disponible",
                ),
            )
            self._historial(conexion, donacion.unidad_id, None, "disponible", fecha_hora)
            return dict(self._buscar_unidad(conexion, donacion.unidad_id))

    @staticmethod
    def _buscar_unidad(conexion: sqlite3.Connection, unidad_id: str) -> sqlite3.Row | None:
        return conexion.execute(
            "SELECT * FROM unidades WHERE unidad_id = ?", (unidad_id,)
        ).fetchone()

    def transfundir(self, unidad_id: str, fecha_hora: datetime = REFERENCIA) -> dict:
        return self._resolver_transicion(unidad_id, "transfundida", fecha_hora)

    def descartar(
        self, unidad_id: str, motivo: str, fecha_hora: datetime = REFERENCIA
    ) -> dict:
        return self._resolver_transicion(unidad_id, "descartada", fecha_hora, motivo)

    def _resolver_transicion(
        self, unidad_id: str, nuevo: str, fecha_hora: datetime, motivo: str | None = None
    ) -> dict:
        with self.base.transaccion() as conexion:
            unidad = self._buscar_unidad(conexion, unidad_id)
            self._barrer(conexion, fecha_hora)
            actual = self._buscar_unidad(conexion, unidad_id)
            if actual is not None:
                if motivo == "vencida" and unidad["estado"] in ("disponible", "reservada"):
                    if actual["estado"] == "descartada":
                        # El barrido acaba de aplicar el descarte pedido.
                        return dict(actual)
                if motivo != "vencida" and nuevo in TRANSICIONES[actual["estado"]]:
                    self._cambiar_estado(conexion, actual, nuevo, fecha_hora, motivo)
                    return dict(self._buscar_unidad(conexion, unidad_id))
        if actual is None:
            raise UnidadInexistente("unidad_id desconocido")
        if motivo == "vencida" and actual["fecha_vencimiento"] >= fecha_hora.date().isoformat():
            raise Conflicto("la unidad sigue vigente")
        raise Conflicto(f"transición inválida de {actual['estado']} a {nuevo}")

    def donantes_elegibles(self, grupo: str, fecha_hora: datetime = REFERENCIA) -> list[dict]:
        with self.base.transaccion() as conexion:
            filas = conexion.execute(
                """
                SELECT * FROM donantes WHERE grupo = ?
                ORDER BY fecha_ultima_donacion, donante_id
                """,
                (grupo,),
            )
            return [
                dict(fila) for fila in filas
                if elegible(
                    date.fromisoformat(fila["fecha_ultima_donacion"]),
                    fila["diferido"],
                    fecha_hora.date(),
                )
            ]

    def inventario(self, fecha_hora: datetime = REFERENCIA) -> dict:
        hoy = fecha_hora.date()
        with self.base.transaccion() as conexion:
            self._barrer(conexion, fecha_hora)
            filas = conexion.execute("SELECT * FROM unidades ORDER BY unidad_id")
            estados = dict.fromkeys(ESTADOS, 0)
            stock = {componente: dict.fromkeys(GRUPOS, 0) for componente in VIDA_UTIL}
            alertas_vencimiento = []
            vencen_semana = Counter()
            for fila in filas:
                estado, componente, grupo = fila["estado"], fila["componente"], fila["grupo"]
                estados[estado] += 1
                if estado != "disponible":
                    continue
                stock[componente][grupo] += 1
                dias = (date.fromisoformat(fila["fecha_vencimiento"]) - hoy).days
                if 0 <= dias <= self.ventanas[componente]:
                    alertas_vencimiento.append({
                        "unidad_id": fila["unidad_id"], "componente": componente, "grupo": grupo,
                        "dias": dias, "fecha_vencimiento": fila["fecha_vencimiento"],
                        "mensaje": mensaje_vencimiento(dias),
                    })
                if componente == "globulos_rojos" and 0 <= dias <= 7:
                    vencen_semana[grupo] += 1

            demanda = Counter()
            for fila in conexion.execute(
                """
                SELECT receptor_grupo, cantidad FROM solicitudes_procesadas
                WHERE componente = 'globulos_rojos' AND aceptada = 0
                    AND fecha_hora LIKE ?
                """,
                (f"{hoy.isoformat()}T%",),
            ):
                demanda[fila["receptor_grupo"]] += fila["cantidad"]

            alertas_stock = []
            recomendaciones = {}
            for grupo in GRUPOS:
                disponibles = stock["globulos_rojos"][grupo]
                minimo = self.umbrales[grupo]
                utiles = disponibles - vencen_semana[grupo]
                reposicion = max(0, minimo - utiles)
                if disponibles < minimo:
                    alertas_stock.append({
                        "grupo": grupo, "stock_disponible": disponibles, "umbral_minimo": minimo,
                    })
                recomendaciones[grupo] = {
                    "stock_disponible": disponibles,
                    "umbral_minimo": minimo,
                    "vencen_7_dias": vencen_semana[grupo],
                    "stock_util_fin_semana": utiles,
                    "reposicion_minima_segura": reposicion,
                    "demanda_insatisfecha_hoy": demanda[grupo],
                    "unidades_recomendadas_pedir": reposicion + demanda[grupo],
                }
            return {
                "estados": estados, "stock": stock, "recomendaciones": recomendaciones,
                "alertas": {"vencimiento": alertas_vencimiento, "stock_bajo": alertas_stock},
            }
