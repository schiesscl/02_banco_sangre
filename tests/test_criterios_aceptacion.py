from contextlib import closing
from datetime import date, datetime, timedelta

import pytest

from app.database import ORIGEN, BaseDatos
from app.domain import REFERENCIA, vencimiento
from app.schemas import Solicitud
from app.service import BancoSangre


def solicitar(grupo, request_id="REQ-PRUEBA", **campos):
    return Solicitud(
        request_id=request_id, receptor_grupo=grupo, componente="globulos_rojos",
        cantidad=1, **campos,
    )


@pytest.mark.parametrize("caso_id", ["CA1", "CA2"])
def test_preferencia_de_reserva(caso_id, ejemplos, cargar, reloj):
    caso = ejemplos[caso_id]
    reloj.instante = datetime.fromisoformat(ejemplos["fecha_referencia"])
    banco = cargar(caso["unidades"])
    resultado = banco.reservar(solicitar(caso["receptor"])).resultado
    assert resultado["aceptada"]
    assert resultado["unidades_asignadas"] == [caso["esperado_reserva"]]
    if caso_id == "CA2":
        segunda = banco.reservar(solicitar(caso["receptor"], "REQ-SEGUNDA")).resultado
        tercera = banco.reservar(solicitar(caso["receptor"], "REQ-TERCERA")).resultado
        assert segunda["unidades_asignadas"] == ["U-301"]
        assert tercera["unidades_asignadas"] == [caso["queda_para_el_final"]]


def test_ca3_rh_incompatible(ejemplos, cargar):
    caso = ejemplos["CA3"]
    banco = cargar(caso["unidades"])
    resultado = banco.reservar(solicitar(caso["receptor"])).resultado
    assert not resultado["aceptada"]
    assert resultado["motivo"] == caso["esperado"]
    assert resultado["unidades_asignadas"] == []


def test_ca4_vida_util_y_alerta(ejemplos, cargar, reloj):
    caso = ejemplos["CA4"]
    reloj.instante = datetime.fromisoformat(ejemplos["fecha_referencia"])
    banco = cargar([
        {
            "unidad_id": "GR", "grupo": "A+", "componente": "globulos_rojos",
            "fecha_extraccion": caso["glóbulos_rojos_extraidos"],
        },
        {
            "unidad_id": "PL", "grupo": "A+", "componente": "plaquetas",
            "fecha_extraccion": caso["plaquetas_extraidas"],
        },
    ])
    alertas = {fila["unidad_id"]: fila for fila in banco.inventario()["alertas"]["vencimiento"]}
    assert alertas["GR"]["fecha_vencimiento"] == caso["esperado_vence"]
    assert alertas["PL"]["fecha_vencimiento"] == caso["plaquetas_esperado_vence"]
    assert alertas["PL"]["mensaje"] == caso["esperado_alerta_plaquetas_en_fecha_referencia"]


def test_ca5_idempotencia_persistente(ejemplos, cargar, reloj):
    caso = ejemplos["CA5"]
    banco = cargar([
        {"unidad_id": "CA5-A", "grupo": "O+", "vence": "2026-12-18"},
        {"unidad_id": "CA5-B", "grupo": "O+", "vence": "2026-12-19"},
    ])
    respuestas = []
    for indice in range(caso["enviada_veces"]):
        base = BaseDatos(banco.base.ruta)
        base.inicializar()
        fecha = REFERENCIA + timedelta(hours=indice)
        reloj.instante = fecha
        instancia = BancoSangre(base, banco.catalogos, banco.umbrales, banco.ventanas, reloj=reloj)
        respuestas.append(instancia.reservar(solicitar("O+", caso["request_id"], fecha_hora=fecha)))
    assert respuestas[0].resultado == respuestas[1].resultado
    assert not respuestas[0].repetida and respuestas[1].repetida
    assert banco.inventario()["estados"]["reservada"] == caso["esperado_reservas"]


def test_ca6_el_rechazo_confirma_el_descarte(ejemplos, cargar):
    caso = ejemplos["CA6"]
    banco = cargar([caso["unidad"]])
    resultado = banco.reservar(solicitar(caso["unidad"]["grupo"])).resultado
    assert caso["esperado"].startswith("rechazada")
    assert not resultado["aceptada"]
    assert resultado["cantidad_disponible"] == 0
    with closing(banco.base.conectar()) as conexion:
        unidad = conexion.execute("SELECT * FROM unidades").fetchone()
        historial = conexion.execute("SELECT * FROM historial_estados").fetchone()
    assert (unidad["estado"], unidad["motivo"]) == ("descartada", "vencida")
    assert unidad["fecha_vencimiento"] in caso["esperado"]
    assert (historial["estado_nuevo"], historial["motivo"]) == ("descartada", "vencida")


def test_ca7_donantes_del_dataset(ejemplos, tmp_path):
    caso = ejemplos["CA7"]
    fecha = datetime.fromisoformat(ejemplos["fecha_referencia"])
    banco = BancoSangre.abrir(tmp_path / "dataset.sqlite3", ORIGEN, reloj=lambda: fecha)
    ids = {fila["donante_id"] for fila in caso["donantes"]}
    elegibles = banco.donantes_elegibles("O-")
    observados = [fila for fila in elegibles if fila["donante_id"] in ids]
    assert [fila["donante_id"] for fila in observados] == caso["esperado_elegibles"]
    fechas = {fila["donante_id"]: fila["ultima_donacion"] for fila in caso["donantes"]}
    assert all(fila["fecha_ultima_donacion"] == fechas[fila["donante_id"]] for fila in observados)


@pytest.mark.parametrize(("componente", "dias"), [
    ("globulos_rojos", 42), ("plaquetas", 5), ("plasma", 365),
])
def test_vencimiento_limite_para_cada_componente(componente, dias, cargar, reloj):
    hoy = REFERENCIA.date()
    extraccion = hoy - timedelta(days=dias)
    assert vencimiento(componente, extraccion) == date(2026, 12, 16)
    banco = cargar([{"unidad_id": "U", "grupo": "O-", "componente": componente,
                    "fecha_extraccion": extraccion.isoformat()}])
    assert banco.inventario()["alertas"]["vencimiento"][0]["mensaje"] == "vence hoy"
    reloj.instante += timedelta(days=1)
    inventario = banco.inventario()
    assert inventario["alertas"]["vencimiento"] == []
    assert inventario["estados"]["descartada"] == 1
