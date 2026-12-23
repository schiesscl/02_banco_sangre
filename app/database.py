import json
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import closing, contextmanager
from datetime import date
from pathlib import Path

from app.domain import ESTADOS, GRUPOS, VIDA_UTIL, vencimiento
from app.n231 import DatosInvalidos, filas_por_clave

ORIGEN = Path(__file__).resolve().parent.parent

ESQUEMA = """
CREATE TABLE IF NOT EXISTS unidades (
    unidad_id TEXT PRIMARY KEY NOT NULL,
    grupo TEXT NOT NULL,
    componente TEXT NOT NULL,
    fecha_extraccion TEXT NOT NULL,
    fecha_vencimiento TEXT NOT NULL,
    estado TEXT NOT NULL CHECK (
        estado IN ('disponible', 'reservada', 'transfundida', 'descartada')
    ),
    reservada_en TEXT,
    request_id TEXT,
    motivo TEXT CHECK (motivo IN ('vencida', 'baja'))
);
CREATE INDEX IF NOT EXISTS unidades_estado_componente
    ON unidades (estado, componente, fecha_vencimiento);

CREATE TABLE IF NOT EXISTS donantes (
    donante_id TEXT PRIMARY KEY NOT NULL,
    grupo TEXT NOT NULL,
    fecha_ultima_donacion TEXT NOT NULL,
    diferido TEXT NOT NULL CHECK (diferido IN ('si', 'no'))
);

CREATE TABLE IF NOT EXISTS solicitudes_procesadas (
    request_id TEXT PRIMARY KEY NOT NULL,
    fecha_hora TEXT NOT NULL,
    receptor_grupo TEXT NOT NULL,
    componente TEXT NOT NULL,
    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
    aceptada INTEGER NOT NULL CHECK (aceptada IN (0, 1)),
    resultado TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS solicitudes_demanda
    ON solicitudes_procesadas (componente, aceptada, fecha_hora);

CREATE TABLE IF NOT EXISTS historial_estados (
    historial_id INTEGER PRIMARY KEY,
    unidad_id TEXT NOT NULL REFERENCES unidades (unidad_id),
    estado_anterior TEXT,
    estado_nuevo TEXT NOT NULL,
    fecha_hora TEXT NOT NULL,
    motivo TEXT,
    request_id TEXT
);
CREATE TRIGGER IF NOT EXISTS historial_sin_actualizacion
BEFORE UPDATE ON historial_estados BEGIN
    SELECT RAISE(ABORT, 'historial_estados es inmutable');
END;
CREATE TRIGGER IF NOT EXISTS historial_sin_eliminacion
BEFORE DELETE ON historial_estados BEGIN
    SELECT RAISE(ABORT, 'historial_estados es inmutable');
END;
CREATE TRIGGER IF NOT EXISTS historial_sin_reemplazo
BEFORE INSERT ON historial_estados
WHEN EXISTS (
    SELECT 1 FROM historial_estados WHERE historial_id = NEW.historial_id
) BEGIN
    SELECT RAISE(ABORT, 'historial_estados es inmutable');
END;

CREATE TABLE IF NOT EXISTS carga_inicial (
    id INTEGER PRIMARY KEY CHECK (id = 1)
);
"""

INSERTAR_UNIDAD = """
    INSERT INTO unidades
        (unidad_id, grupo, componente, fecha_extraccion, fecha_vencimiento, estado)
    VALUES (?, ?, ?, ?, ?, ?)
"""


def _unidad(fila: dict[str, str]) -> tuple[str, tuple]:
    grupo, componente, estado = fila["grupo"], fila["componente"], fila["estado"]
    if grupo not in GRUPOS or componente not in VIDA_UTIL or estado not in ESTADOS:
        raise ValueError("grupo, componente o estado inválido")
    extraccion = date.fromisoformat(fila["fecha_extraccion"])
    unidad_id = fila["unidad_id"]
    return unidad_id, (
        unidad_id, grupo, componente, extraccion.isoformat(),
        vencimiento(componente, extraccion).isoformat(), estado,
    )


def _donante(fila: dict[str, str]) -> tuple[str, tuple]:
    grupo, diferido = fila["grupo"], fila["diferido"]
    if grupo not in GRUPOS or diferido not in {"si", "no"}:
        raise ValueError("grupo o diferimiento inválido")
    ultima = date.fromisoformat(fila["fecha_ultima_donacion"])
    donante_id = fila["donante_id"]
    return donante_id, (donante_id, grupo, ultima.isoformat(), diferido)


def leer_umbrales(origen: Path) -> tuple[dict[str, int], dict[str, int]]:
    ruta = origen / "umbrales.json"
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise DatosInvalidos(f"{ruta.name}, línea {error.lineno}: JSON inválido") from None
    except UnicodeError:
        raise DatosInvalidos(f"{ruta.name}: codificación inválida") from None
    if not isinstance(datos, dict) or datos.get("componente") != "globulos_rojos":
        raise DatosInvalidos(f"{ruta.name}: componente de stock inválido")
    stock = datos.get("umbral_stock_disponible_por_grupo")
    alertas = datos.get("alerta_vencimiento_dias")
    for valores, claves in ((stock, GRUPOS), (alertas, VIDA_UTIL)):
        if (
            not isinstance(valores, dict)
            or valores.keys() != set(claves)
            or any(type(valor) is not int or valor < 0 for valor in valores.values())
        ):
            raise DatosInvalidos(f"{ruta.name}: umbrales inválidos")
    return stock, alertas


class BaseDatos:
    def __init__(self, ruta: Path):
        self.ruta = ruta

    def conectar(self) -> sqlite3.Connection:
        conexion = sqlite3.connect(self.ruta, isolation_level=None, timeout=30)
        conexion.row_factory = sqlite3.Row
        conexion.execute("PRAGMA busy_timeout=30000")
        conexion.execute("PRAGMA foreign_keys=ON")
        return conexion

    @contextmanager
    def transaccion(self) -> Iterator[sqlite3.Connection]:
        with closing(self.conectar()) as conexion:
            # Tomar el bloqueo de escritura antes de leer el stock evita asignar la misma unidad dos veces.
            conexion.execute("BEGIN IMMEDIATE")
            try:
                yield conexion
                conexion.commit()
            except BaseException:
                conexion.rollback()
                raise

    def inicializar(self) -> None:
        with closing(self.conectar()) as conexion:
            conexion.execute("PRAGMA journal_mode=WAL")
            conexion.executescript(ESQUEMA)

    def cargar(self, origen: Path) -> None:
        with self.transaccion() as conexion:
            if conexion.execute("SELECT id FROM carga_inicial").fetchone():
                return
            unidades = filas_por_clave(
                origen / "unidades.csv",
                ("unidad_id", "grupo", "componente", "fecha_extraccion", "estado"),
                _unidad,
            )
            donantes = filas_por_clave(
                origen / "donantes.csv",
                ("donante_id", "grupo", "fecha_ultima_donacion", "diferido"),
                _donante,
            )
            self.insertar_datos(conexion, unidades.values(), donantes.values())
            conexion.execute("INSERT INTO carga_inicial (id) VALUES (1)")

    @staticmethod
    def insertar_datos(
        conexion: sqlite3.Connection, unidades: Iterable[tuple], donantes: Iterable[tuple]
    ) -> None:
        conexion.executemany(INSERTAR_UNIDAD, unidades)
        conexion.executemany(
            """
            INSERT INTO donantes (donante_id, grupo, fecha_ultima_donacion, diferido)
            VALUES (?, ?, ?, ?)
            """,
            donantes,
        )
