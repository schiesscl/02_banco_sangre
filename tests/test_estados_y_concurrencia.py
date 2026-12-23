import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from threading import Barrier

import pytest

from app.domain import GRUPOS, REFERENCIA, nivel_compatibilidad
from app.schemas import Solicitud
from app.service import Conflicto, UnidadInexistente


def solicitud(request_id, grupo="O+", cantidad=1, componente="globulos_rojos"):
    return Solicitud(
        request_id=request_id, receptor_grupo=grupo, componente=componente, cantidad=cantidad,
    )


def unidad(unidad_id, grupo="O+", vence="2026-12-22", **campos):
    return {"unidad_id": unidad_id, "grupo": grupo, "vence": vence, **campos}


@pytest.mark.parametrize(("receptor", "compatibles"), [
    ("O-", {"O-"}),
    ("O+", {"O-", "O+"}),
    ("A-", {"O-", "A-"}),
    ("A+", {"O-", "O+", "A-", "A+"}),
    ("B-", {"O-", "B-"}),
    ("B+", {"O-", "O+", "B-", "B+"}),
    ("AB-", {"O-", "A-", "B-", "AB-"}),
    ("AB+", set(GRUPOS)),
])
def test_matriz_abo_rh(receptor, compatibles):
    assert {
        grupo for grupo in GRUPOS
        if nivel_compatibilidad(grupo, receptor, "globulos_rojos") is not None
    } == compatibles
    assert nivel_compatibilidad(receptor, receptor, "globulos_rojos") == 0


def test_preferencia_por_grupo_y_desempate_por_id(cargar):
    banco = cargar([
        unidad("MISMO-B", "A+", "2026-12-28"),
        unidad("MISMO-A", "A+", "2026-12-28"),
        unidad("COMPATIBLE", "O+", "2026-12-20"),
        unidad("ULTIMO", "O-", "2026-12-18"),
    ])
    resultado = banco.reservar(solicitud("REQ-ORDEN", "A+", 4)).resultado
    assert resultado["unidades_asignadas"] == ["MISMO-A", "MISMO-B", "COMPATIBLE", "ULTIMO"]


@pytest.mark.parametrize("componente", ["plasma", "plaquetas"])
def test_componentes_solo_permiten_grupo_identico(cargar, componente):
    banco = cargar([
        unidad("GR", "A+"),
        unidad("CA", "O-", "2026-12-20", componente=componente),
        unidad("CI", "A+", "2026-12-20", componente=componente),
    ])
    assert banco.reservar(solicitud("REQ-CA", "A+", 2, componente)).resultado["cantidad_disponible"] == 1
    resultado = banco.reservar(solicitud("REQ-CI", "A+", 1, componente)).resultado
    assert resultado["unidades_asignadas"] == ["CI"]


def test_transfusiones_descartes_y_estados_terminales(cargar):
    banco = cargar([
        unidad("DISPONIBLE"),
        unidad("RESERVADA", estado="reservada"),
        unidad("BAJA-RESERVADA", estado="reservada"),
        unidad("VENCIDA", vence="2026-12-15"),
    ])
    with pytest.raises(Conflicto, match="disponible a transfundida"):
        banco.transfundir("DISPONIBLE")
    with pytest.raises(UnidadInexistente):
        banco.transfundir("DESCONOCIDA")
    assert banco.transfundir("RESERVADA")["estado"] == "transfundida"
    assert banco.descartar("BAJA-RESERVADA", "baja")["estado"] == "descartada"
    with pytest.raises(Conflicto, match="sigue vigente"):
        banco.descartar("DISPONIBLE", "vencida")
    assert banco.descartar("DISPONIBLE", "baja")["motivo"] == "baja"
    for unidad_id in ("RESERVADA", "DISPONIBLE", "BAJA-RESERVADA", "VENCIDA"):
        with pytest.raises(Conflicto):
            banco.transfundir(unidad_id)
        with pytest.raises(Conflicto):
            banco.descartar(unidad_id, "baja")


def test_descarte_vencido_explicito_en_el_mismo_barrido(cargar):
    banco = cargar([unidad("VENCIDA", vence="2026-12-15")])
    resultado = banco.descartar("VENCIDA", "vencida")
    assert (resultado["estado"], resultado["motivo"]) == ("descartada", "vencida")
    with pytest.raises(Conflicto, match="descartada a descartada"):
        banco.descartar("VENCIDA", "vencida")


def test_barrido_al_transfundir_confirma_descarte_e_historial(cargar, reloj):
    banco = cargar([unidad("VENCE", vence="2026-12-16")])
    assert banco.reservar(solicitud("REQ-VENCE")).resultado["aceptada"]
    reloj.instante += timedelta(days=1)
    with pytest.raises(Conflicto):
        banco.transfundir("VENCE")
    with closing(banco.base.conectar()) as conexion:
        filas = conexion.execute(
            "SELECT estado_nuevo, motivo, request_id FROM historial_estados ORDER BY historial_id"
        ).fetchall()
    assert [tuple(fila) for fila in filas] == [
        ("reservada", None, "REQ-VENCE"), ("descartada", "vencida", "REQ-VENCE"),
    ]


def test_liberacion_exacta_a_24h_e_historial_inmutable(cargar, reloj):
    banco = cargar([unidad("VIGENTE"), unidad("IMPORTADA", estado="reservada")])
    banco.reservar(solicitud("REQ-LIBERAR"))
    limite = REFERENCIA + timedelta(hours=24)
    reloj.instante = limite - timedelta(microseconds=1)
    assert banco.inventario()["estados"]["reservada"] == 2
    reloj.instante = limite
    assert banco.inventario()["estados"]["reservada"] == 1
    with closing(banco.base.conectar()) as conexion:
        historial = conexion.execute(
            """
            SELECT estado_anterior, estado_nuevo, fecha_hora, motivo, request_id
            FROM historial_estados ORDER BY historial_id
            """
        ).fetchall()
        assert [tuple(fila) for fila in historial] == [
            ("disponible", "reservada", REFERENCIA.isoformat(), None, "REQ-LIBERAR"),
            ("reservada", "disponible", limite.isoformat(), "reserva_caducada", "REQ-LIBERAR"),
        ]
        for sentencia in (
            "UPDATE historial_estados SET motivo = 'otro' WHERE historial_id = 1",
            "DELETE FROM historial_estados WHERE historial_id = 1",
            """
            INSERT OR REPLACE INTO historial_estados
                (historial_id, unidad_id, estado_nuevo, fecha_hora)
            VALUES (1, 'VIGENTE', 'reservada', '2026-12-16T00:00:00')
            """,
        ):
            with pytest.raises(sqlite3.IntegrityError, match="inmutable"):
                conexion.execute(sentencia)


def test_falta_de_stock_no_reserva_parcialmente_y_es_idempotente(cargar):
    banco = cargar([unidad("DISPONIBLE"), unidad("VENCIDA", vence="2026-12-10")])
    pedido = solicitud("REQ-ATOMICA", cantidad=2)
    primera = banco.reservar(pedido).resultado
    assert not primera["aceptada"]
    assert primera["cantidad_disponible"] == 1
    assert primera["unidades_asignadas"] == []
    assert banco.inventario()["estados"] == {
        "disponible": 1, "reservada": 0, "transfundida": 0, "descartada": 1,
    }
    repetida = banco.reservar(pedido.model_copy(update={"cantidad": 1}))
    assert repetida.repetida and repetida.resultado == primera
    assert banco.reservar(solicitud("REQ-NUEVA")).resultado["unidades_asignadas"] == ["DISPONIBLE"]


def test_error_tecnico_revierte_la_operacion_completa(cargar):
    banco = cargar([unidad("A"), unidad("B"), unidad("VENCE", vence="2026-12-15")])
    with closing(banco.base.conectar()) as conexion:
        conexion.executescript("""
            CREATE TRIGGER error_de_prueba BEFORE UPDATE ON unidades
            WHEN NEW.unidad_id = 'B' AND NEW.estado = 'reservada'
            BEGIN
                SELECT RAISE(ABORT, 'error de prueba');
            END;
        """)
    with pytest.raises(sqlite3.IntegrityError, match="error de prueba"):
        banco.reservar(solicitud("REQ-ERROR", cantidad=2))
    with closing(banco.base.conectar()) as conexion:
        assert conexion.execute("SELECT DISTINCT estado FROM unidades").fetchone()[0] == "disponible"
        assert conexion.execute("SELECT COUNT(*) FROM historial_estados").fetchone()[0] == 0
        assert conexion.execute("SELECT COUNT(*) FROM solicitudes_procesadas").fetchone()[0] == 0


def test_dos_solicitudes_en_hilos_distintos_compiten_por_la_misma_unidad(cargar):
    banco = cargar([unidad("UNICA")])
    # La barrera evita que el primer hilo complete la reserva antes de que el segundo llegue.
    barrera = Barrier(2, timeout=10)

    def reservar(request_id):
        barrera.wait()
        return banco.reservar(solicitud(request_id)).resultado

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        resultados = list(ejecutor.map(reservar, ("REQ-UNO", "REQ-DOS")))
    assert sorted(fila["aceptada"] for fila in resultados) == [False, True]
    assert [fila["unidades_asignadas"] for fila in resultados if fila["aceptada"]] == [["UNICA"]]
    with closing(banco.base.conectar()) as conexion:
        assert conexion.isolation_level is None
        assert conexion.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert conexion.execute("PRAGMA busy_timeout").fetchone()[0] == 30000
        assert conexion.execute(
            "SELECT COUNT(*) FROM historial_estados WHERE estado_nuevo = 'reservada'"
        ).fetchone()[0] == 1


def test_donantes_por_antiguedad_grupo_y_desempate(cargar):
    banco = cargar(donantes=[
        ("D-B", "O-", "2026-09-17", "no"),
        ("D-A", "O-", "2026-09-17", "no"),
        ("D-89", "O-", "2026-09-18", "no"),
        ("D-ANTIGUO", "O-", "2026-06-01", "no"),
        ("D-DIFERIDO", "O-", "2026-01-01", "si"),
        ("D-A-POS", "A+", "2026-01-01", "no"),
    ])
    assert [fila["donante_id"] for fila in banco.donantes_elegibles("O-")] == [
        "D-ANTIGUO", "D-A", "D-B",
    ]
