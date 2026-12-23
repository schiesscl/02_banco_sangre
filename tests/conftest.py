import json
from datetime import date, timedelta

import pytest

from app.database import ORIGEN, BaseDatos, leer_umbrales
from app.domain import VIDA_UTIL
from app.n231 import Catalogos
from app.service import BancoSangre


@pytest.fixture
def ejemplos():
    return json.loads((ORIGEN / "ejemplos_aceptacion.json").read_text(encoding="utf-8-sig"))


@pytest.fixture
def banco(tmp_path):
    base = BaseDatos(tmp_path / "pruebas.sqlite3")
    base.inicializar()
    return BancoSangre(base, Catalogos(ORIGEN), *leer_umbrales(ORIGEN))


@pytest.fixture
def cargar(banco):
    def preparar(unidades=(), donantes=()):
        filas = []
        for unidad in unidades:
            componente = unidad.get("componente", "globulos_rojos")
            vida = timedelta(days=VIDA_UTIL[componente])
            if "fecha_extraccion" in unidad:
                extraccion = date.fromisoformat(unidad["fecha_extraccion"])
                caducidad = extraccion + vida
            else:
                caducidad = date.fromisoformat(unidad["vence"])
                extraccion = caducidad - vida
            filas.append((
                unidad["unidad_id"], unidad["grupo"], componente,
                extraccion.isoformat(), caducidad.isoformat(), unidad.get("estado", "disponible"),
            ))
        with banco.base.transaccion() as conexion:
            banco.base.insertar_datos(conexion, filas, donantes)
        return banco

    return preparar
