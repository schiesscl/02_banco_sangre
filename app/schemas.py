from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, NaiveDatetime, StringConstraints

from app.domain import Componente, Grupo

Identificador = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
EnteroPositivo = Annotated[int, Field(strict=True, gt=0)]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Solicitud(Entrada):
    request_id: Identificador
    receptor_grupo: Grupo
    componente: Componente
    cantidad: Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
    establecimiento_deis: EnteroPositivo | None = None
    paciente_id: Identificador | None = None
    tipo_identificador: EnteroPositivo | None = None
    fecha_hora: NaiveDatetime | None = Field(
        default=None, description="Fecha declarada de la solicitud. La reserva usa el reloj operativo."
    )


class Donacion(Entrada):
    unidad_id: Identificador
    grupo: Grupo
    componente: Componente
    fecha_extraccion: date


class Descarte(Entrada):
    motivo: Literal["vencida", "baja"]
