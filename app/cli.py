import json
import sqlite3
import sys
from datetime import datetime, time
from pathlib import Path
from tempfile import TemporaryDirectory

from app.database import ORIGEN
from app.domain import REFERENCIA
from app.n231 import Catalogos, DatosInvalidos
from app.schemas import Solicitud
from app.service import BancoSangre

FORMATO_FECHA_HORA = "%Y-%m-%d %H:%M"


def leer_solicitudes(ruta: Path, catalogos: Catalogos) -> list[tuple[datetime, int, Solicitud]]:
    solicitudes = []
    linea = 1
    try:
        with ruta.open(encoding="utf-8-sig") as archivo:
            for linea, texto in enumerate(archivo, start=1):
                datos = json.loads(texto)
                if not isinstance(datos, dict) or not isinstance(datos.get("fecha_hora"), str):
                    raise ValueError("fecha_hora requerida")
                fecha = datetime.strptime(datos["fecha_hora"], FORMATO_FECHA_HORA)
                if fecha.strftime(FORMATO_FECHA_HORA) != datos["fecha_hora"]:
                    raise ValueError("formato de fecha_hora inválido")
                datos["fecha_hora"] = fecha
                solicitud = Solicitud.model_validate(datos)
                if None in (
                    solicitud.establecimiento_deis, solicitud.paciente_id, solicitud.tipo_identificador
                ):
                    raise ValueError("campos de identificación requeridos")
                catalogos.enriquecer(solicitud.establecimiento_deis, solicitud.tipo_identificador)
                solicitudes.append((fecha, linea, solicitud))
    except ValueError:
        raise DatosInvalidos(f"{ruta.name}, línea {linea}: solicitud inválida") from None
    solicitudes.sort()
    return solicitudes


def simular(origen: Path = ORIGEN) -> dict:
    with TemporaryDirectory(prefix="banco-sangre-") as temporal:
        instante = REFERENCIA
        banco = BancoSangre.abrir(
            Path(temporal) / "simulacion.sqlite3", origen, reloj=lambda: instante
        )
        solicitudes = leer_solicitudes(origen / "solicitudes.jsonl", banco.catalogos)
        duplicados = 0
        faltantes = 0
        aceptadas = 0
        resultados = []
        fecha_final = REFERENCIA.date()
        for fecha, _, solicitud in solicitudes:
            instante = fecha
            reserva = banco.reservar(solicitud)
            resultado = reserva.resultado
            duplicados += reserva.repetida
            if not reserva.repetida:
                if resultado["aceptada"]:
                    aceptadas += 1
                else:
                    faltantes += 1
            resultados.append({
                "request_id": solicitud.request_id,
                "fecha_hora": fecha.isoformat(timespec="minutes"),
                "repetida": reserva.repetida,
                "aceptada": resultado["aceptada"],
                "cantidad_solicitada": resultado["cantidad_solicitada"],
                "cantidad_disponible": resultado["cantidad_disponible"],
                "unidades_asignadas": resultado["unidades_asignadas"],
                **({"motivo": resultado["motivo"]} if "motivo" in resultado else {}),
            })
            fecha_final = max(fecha_final, fecha.date())
        instante = datetime.combine(fecha_final, time.max)
        inventario = banco.inventario()
        convocatoria = {
            alerta["grupo"]: banco.donantes_elegibles(alerta["grupo"])
            for alerta in inventario["alertas"]["stock_bajo"]
        }
        return {
            "fecha_evaluacion": fecha_final.isoformat(),
            "solicitudes": len(solicitudes),
            "aceptadas": aceptadas,
            "duplicadas": duplicados,
            "rechazadas_por_falta_stock": faltantes,
            "resultados": resultados,
            **inventario,
            "convocatoria_donantes": convocatoria,
        }


def main() -> int:
    try:
        resumen = simular()
    except DatosInvalidos as error:
        print(f"Datos inválidos: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        archivo = Path(error.filename).name if error.filename else "archivo local"
        print(f"No se pudo acceder a {archivo}", file=sys.stderr)
        return 1
    except sqlite3.Error:
        print("No se pudo completar la operación en SQLite", file=sys.stderr)
        return 1
    print(json.dumps(resumen, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
