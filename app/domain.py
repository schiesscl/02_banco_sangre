from datetime import date, datetime, timedelta
from typing import Literal

Grupo = Literal["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"]
Componente = Literal["globulos_rojos", "plaquetas", "plasma"]

REFERENCIA = datetime(2026, 12, 16)
VIDA_UTIL = {"globulos_rojos": 42, "plaquetas": 5, "plasma": 365}
ESTADOS = ("disponible", "reservada", "transfundida", "descartada")
ABO = {"O": {"O"}, "A": {"A", "O"}, "B": {"B", "O"}, "AB": {"AB", "A", "B", "O"}}
GRUPOS = tuple(abo + rh for abo in ABO for rh in ("-", "+"))
TRANSICIONES = {
    "disponible": {"reservada", "descartada"},
    "reservada": {"disponible", "transfundida", "descartada"},
    "transfundida": set(),
    "descartada": set(),
}


def vencimiento(componente: str, extraccion: date) -> date:
    return extraccion + timedelta(days=VIDA_UTIL[componente])


def nivel_compatibilidad(donante: str, receptor: str, componente: str) -> int | None:
    if donante == receptor:
        return 0
    if componente != "globulos_rojos" or donante[:-1] not in ABO[receptor[:-1]]:
        return None
    if receptor[-1] == "-" and donante[-1] == "+":
        return None
    # Para receptores de otro grupo, O- queda como último recurso (R4).
    return 2 if donante == "O-" else 1


def mensaje_vencimiento(dias: int) -> str:
    if dias == 0:
        return "vence hoy"
    if dias == 1:
        return "vence en 1 día"
    return f"vence en {dias} días"


def elegible(ultima: date, diferido: str, referencia: date) -> bool:
    return diferido == "no" and (referencia - ultima).days >= 90
