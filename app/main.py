import os
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import NaiveDatetime

from app.database import ORIGEN
from app.domain import REFERENCIA, Grupo
from app.n231 import DatosInvalidos
from app.schemas import Descarte, Donacion, Solicitud
from app.service import BancoSangre, Conflicto, UnidadInexistente


def crear_app(
    ruta_db: Path | None = None,
    *,
    origen: Path = ORIGEN,
    reloj: Callable[[], datetime] = lambda: REFERENCIA,
    banco: BancoSangre | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(api: FastAPI):
        ruta = ruta_db or Path(os.environ.get("BANCO_SANGRE_DB", "banco_sangre.sqlite3"))
        api.state.banco = banco if banco is not None else BancoSangre.abrir(ruta, origen)
        yield

    api = FastAPI(title="Banco de sangre ficticio", lifespan=lifespan)

    def servicio(request: Request) -> BancoSangre:
        return request.app.state.banco

    def evaluar_en(fecha_hora: NaiveDatetime | None = None) -> datetime:
        return fecha_hora or reloj()

    Servicio = Annotated[BancoSangre, Depends(servicio)]
    Evaluacion = Annotated[datetime, Depends(evaluar_en)]

    @api.exception_handler(Conflicto)
    @api.exception_handler(UnidadInexistente)
    @api.exception_handler(DatosInvalidos)
    async def error_de_servicio(request: Request, error: Exception) -> JSONResponse:
        codigos = {Conflicto: 409, UnidadInexistente: 404, DatosInvalidos: 422}
        return JSONResponse({"detail": str(error)}, status_code=codigos[type(error)])

    @api.post("/donaciones", status_code=201, responses={409: {"description": "Unidad duplicada"}})
    def donar(entrada: Donacion, servicio: Servicio, fecha: Evaluacion) -> dict:
        return servicio.registrar_donacion(entrada, fecha)

    @api.post("/reservas", status_code=201, responses={409: {"description": "Stock insuficiente"}})
    def reservar(entrada: Solicitud, servicio: Servicio, fecha: Evaluacion) -> JSONResponse:
        resultado = servicio.reservar(entrada, fecha).resultado
        return JSONResponse(resultado, status_code=201 if resultado["aceptada"] else 409)

    @api.post("/unidades/{unidad_id}/transfundir")
    def transfundir(unidad_id: str, servicio: Servicio, fecha: Evaluacion) -> dict:
        return servicio.transfundir(unidad_id, fecha)

    @api.post("/unidades/{unidad_id}/descartar")
    def descartar(unidad_id: str, entrada: Descarte, servicio: Servicio, fecha: Evaluacion) -> dict:
        return servicio.descartar(unidad_id, entrada.motivo, fecha)

    @api.get("/stock")
    def stock(servicio: Servicio, fecha: Evaluacion) -> dict:
        return servicio.inventario(fecha)["stock"]

    @api.get("/alertas")
    def alertas(servicio: Servicio, fecha: Evaluacion) -> dict:
        return servicio.inventario(fecha)["alertas"]

    @api.get("/donantes/elegibles")
    def donantes(grupo: Grupo, servicio: Servicio, fecha: Evaluacion) -> list[dict]:
        return servicio.donantes_elegibles(grupo, fecha)

    @api.get("/recomendaciones/semanales")
    def recomendaciones(servicio: Servicio, fecha: Evaluacion) -> dict:
        return servicio.inventario(fecha)["recomendaciones"]

    return api


app = crear_app()
