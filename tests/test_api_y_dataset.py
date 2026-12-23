import csv
import json
from collections import Counter
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.cli import leer_solicitudes, simular
from app.database import ORIGEN
from app.domain import REFERENCIA
from app.main import crear_app
from app.n231 import Catalogos, DatosInvalidos


def test_api_rutas_enriquecimiento_y_reapertura(banco, tmp_path):
    ruta = tmp_path / "persistente.sqlite3"
    solicitud = {
        "request_id": "REQ-API", "receptor_grupo": "O+", "componente": "globulos_rojos",
        "cantidad": 1, "establecimiento_deis": 999003, "tipo_identificador": 7,
        "paciente_id": "PAC-API",
    }
    with TestClient(crear_app(ruta)) as cliente:
        catalogos = Catalogos(ORIGEN)
        respuesta = cliente.post("/reservas", json=solicitud)
        assert respuesta.status_code == 201
        resultado = respuesta.json()
        assert resultado["tipo_identificador_valor"] == "Número de Historia Clínica"
        establecimiento = resultado["establecimiento"]
        assert establecimiento["codigo_deis"] == 999003
        assert establecimiento["region_valor"] == catalogos.tablas["region"][13]
        assert establecimiento["comuna_valor"] == catalogos.tablas["comuna"][13101]
        assert establecimiento["servicio_salud_valor"] == catalogos.tablas["servicio_salud"][11]
        assert str(establecimiento["nombre"])
        unidad_id, = resultado["unidades_asignadas"]
        assert cliente.post(f"/unidades/{unidad_id}/transfundir").json()["estado"] == "transfundida"

    with TestClient(crear_app(ruta, reloj=lambda: REFERENCIA + timedelta(hours=2))) as cliente:
        respuesta = cliente.post("/reservas", json=solicitud)
        assert respuesta.status_code == 201
        assert respuesta.json() == resultado
        assert cliente.post(f"/unidades/{unidad_id}/transfundir").status_code == 409
        assert cliente.get("/stock").status_code == 200
        assert cliente.get("/alertas").status_code == 200
        assert cliente.get("/donantes/elegibles", params={"grupo": "O-"}).status_code == 200
        assert cliente.get("/recomendaciones/semanales").status_code == 200


def test_api_altas_validacion_y_transiciones(banco):
    alta = {
        "unidad_id": "NUEVA", "grupo": "AB-", "componente": "plasma",
        "fecha_extraccion": "2025-12-17",
    }
    with TestClient(crear_app(banco=banco)) as cliente:
        respuesta = cliente.post("/donaciones", json=alta)
        assert respuesta.status_code == 201
        assert respuesta.json()["fecha_vencimiento"] == "2026-12-17"
        assert cliente.post("/donaciones", json=alta).status_code == 409
        assert cliente.post("/donaciones", json=alta | {"grupo": "X+"}).status_code == 422
        assert cliente.post("/unidades/NUEVA/transfundir").status_code == 409
        assert cliente.post("/unidades/DESCONOCIDA/transfundir").status_code == 404
        assert cliente.get("/stock").json()["plasma"]["AB-"] == 1
        assert cliente.get("/alertas").json()["vencimiento"][0]["mensaje"] == "vence en 1 día"
        assert cliente.post("/unidades/NUEVA/descartar", json={"motivo": "vencida"}).status_code == 409
        assert cliente.post("/unidades/NUEVA/descartar", json={"motivo": "baja"}).status_code == 200
        assert cliente.get("/stock").json()["plasma"]["AB-"] == 0
        assert cliente.get("/donantes/elegibles", params={"grupo": "X+"}).status_code == 422


@pytest.mark.parametrize("invalido", [
    {"cantidad": 0},
    {"cantidad": True},
    {"tipo_identificador": 999},
    {"establecimiento_deis": 999999},
    {"fecha_hora": "2026-12-16T10:00:00Z"},
])
def test_api_rechaza_datos_invalidos(banco, invalido):
    pedido = {
        "request_id": "REQ-INVALIDA", "receptor_grupo": "O-",
        "componente": "globulos_rojos", "cantidad": 1,
    }
    with TestClient(crear_app(banco=banco)) as cliente:
        assert cliente.post("/reservas", json=pedido | invalido).status_code == 422


def test_api_faltante_estable_elegible_para_reposicion(cargar):
    banco = cargar([
        {"unidad_id": "GR-0", "grupo": "O-", "vence": "2026-12-16"},
        {"unidad_id": "GR-7", "grupo": "O-", "vence": "2026-12-23"},
        {"unidad_id": "GR-8", "grupo": "O-", "vence": "2026-12-24"},
        {"unidad_id": "PLASMA", "grupo": "O-", "vence": "2026-12-17", "componente": "plasma"},
    ])
    pedido = {
        "request_id": "REQ-PARCIAL", "receptor_grupo": "O-",
        "componente": "globulos_rojos", "cantidad": 4,
    }
    with TestClient(crear_app(banco=banco)) as cliente:
        primera = cliente.post("/reservas", json=pedido)
        repetida = cliente.post("/reservas", json=pedido | {"fecha_hora": "2026-12-16T01:30:00"})
        assert primera.status_code == repetida.status_code == 409
        assert primera.json() == repetida.json()
        assert primera.json()["cantidad_disponible"] == 3
        assert primera.json()["cantidad_solicitada"] == 4
        assert primera.json()["unidades_asignadas"] == []
        recomendaciones = cliente.get("/recomendaciones/semanales").json()
        assert recomendaciones["O-"] == {
            "stock_disponible": 3, "umbral_minimo": 10, "vencen_7_dias": 2,
            "stock_util_fin_semana": 1, "reposicion_minima_segura": 9, "demanda_insatisfecha_hoy": 4,
            "unidades_recomendadas_pedir": 13,
        }
        assert recomendaciones["AB-"]["stock_disponible"] == 0
        assert recomendaciones["AB-"]["unidades_recomendadas_pedir"] == 2
        manana = cliente.get("/recomendaciones/semanales", params={"fecha_hora": "2026-12-17T00:00:00"})
        assert manana.json()["O-"]["demanda_insatisfecha_hoy"] == 0


def test_alertas_excluyen_estados_y_stock_igual_al_umbral(cargar):
    banco = cargar([
        {"unidad_id": "ALERTA", "grupo": "O-", "vence": "2026-12-19"},
        {"unidad_id": "RES", "grupo": "O-", "vence": "2026-12-17", "estado": "reservada"},
        {"unidad_id": "DES", "grupo": "O-", "vence": "2026-12-17", "estado": "descartada"},
        {"unidad_id": "PLA", "grupo": "O-", "vence": "2026-12-18", "componente": "plaquetas"},
        {"unidad_id": "PLS", "grupo": "O-", "vence": "2026-12-19", "componente": "plasma"},
    ])
    banco.umbrales["O-"] = 1
    alertas = banco.inventario()["alertas"]
    assert [(fila["unidad_id"], fila["mensaje"]) for fila in alertas["vencimiento"]] == [
        ("ALERTA", "vence en 3 días"), ("PLS", "vence en 3 días"),
    ]
    assert "O-" not in {fila["grupo"] for fila in alertas["stock_bajo"]}
    assert "A+" in {fila["grupo"] for fila in alertas["stock_bajo"]}


def test_error_de_fuente_indica_linea_sin_exponer_registro(tmp_path):
    ruta = tmp_path / "solicitudes.jsonl"
    valida = (ORIGEN / "solicitudes.jsonl").read_text(encoding="utf-8-sig").splitlines()[0]
    ruta.write_text(valida + '\n{"paciente_id":"PAC-ERROR"}\n', encoding="utf-8")
    with pytest.raises(DatosInvalidos, match=r"^solicitudes\.jsonl, línea 2: solicitud inválida$"):
        leer_solicitudes(ruta, Catalogos(ORIGEN))


def test_simulacion_dataset_completo_y_reproducible():
    resumen = simular()
    assert resumen == simular()
    origen_solicitudes = (ORIGEN / "solicitudes.jsonl").read_text(encoding="utf-8-sig")
    filas = [json.loads(linea) for linea in origen_solicitudes.splitlines()]
    por_id = Counter(fila["request_id"] for fila in filas)
    assert any(
        len({fila["fecha_hora"] for fila in filas if fila["request_id"] == request_id}) > 1
        for request_id, cantidad in por_id.items() if cantidad > 1
    )
    assert resumen["fecha_evaluacion"] == REFERENCIA.date().isoformat()
    assert resumen["solicitudes"] == len(filas) == 40
    assert resumen["duplicadas"] == len(filas) - len(por_id) == 5
    assert resumen["aceptadas"] == 34
    assert resumen["rechazadas_por_falta_stock"] == 1
    assert resumen["estados"] == {
        "disponible": 60, "reservada": 71, "transfundida": 42, "descartada": 27,
    }
    with (ORIGEN / "unidades.csv").open(encoding="utf-8-sig", newline="") as archivo:
        inicial = list(csv.DictReader(archivo))
    assert sum(resumen["estados"].values()) == len(inicial)
    assert any(
        fila["estado"] == "disponible"
        and fila["componente"] == "globulos_rojos"
        and fila["fecha_extraccion"] < (REFERENCIA.date() - timedelta(days=42)).isoformat()
        for fila in inicial
    )
    unicas = [fila for fila in resumen["resultados"] if not fila["repetida"]]
    asignadas = [unidad for fila in unicas for unidad in fila["unidades_asignadas"]]
    assert len(asignadas) == len(set(asignadas))
    assert any(fila["aceptada"] and fila["cantidad_solicitada"] > 1 for fila in unicas)
    assert all(fila["unidades_asignadas"] == [] for fila in unicas if not fila["aceptada"])
