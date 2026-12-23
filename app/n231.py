import csv
from collections.abc import Callable, Iterator
from pathlib import Path

CATALOGOS = {
    "tipo_identificador": "tipo_identificador_v1.0.0.csv",
    "region": "region_v1.0.0.csv",
    "comuna": "comuna_v1.0.0.csv",
    "servicio_salud": "servicios_salud_v1.0.0.csv",
}


class DatosInvalidos(ValueError):
    """Una fuente contiene datos que incumplen su contrato."""


def leer_csv(
    ruta: Path, columnas: tuple[str, ...], separador: str = ","
) -> Iterator[tuple[int, dict[str, str]]]:
    # Consumir el BOM permite validar por nombre las columnas del formato N°231.
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo, delimiter=separador, strict=True)
        try:
            if lector.fieldnames != list(columnas):
                raise DatosInvalidos(f"{ruta.name}, línea 1: columnas inválidas")
            for fila in lector:
                if None in fila or any(not valor or not valor.strip() for valor in fila.values()):
                    raise DatosInvalidos(f"{ruta.name}, línea {lector.line_num}: campos inválidos")
                yield lector.line_num, fila
        except (csv.Error, UnicodeError) as error:
            raise DatosInvalidos(f"{ruta.name}, línea {max(1, lector.line_num)}: CSV inválido") from error


def filas_por_clave[K, V](
    ruta: Path,
    columnas: tuple[str, ...],
    convertir: Callable[[dict[str, str]], tuple[K, V]],
    separador: str = ",",
) -> dict[K, V]:
    datos = {}
    for linea, fila in leer_csv(ruta, columnas, separador):
        try:
            clave, valor = convertir(fila)
            if clave in datos:
                raise ValueError("clave repetida")
            datos[clave] = valor
        except (ValueError, OverflowError):
            raise DatosInvalidos(f"{ruta.name}, línea {linea}: valores o referencias inválidos") from None
    return datos


class Catalogos:
    def __init__(self, origen: Path):
        self.tablas = {
            nombre: filas_por_clave(
                origen / "codigos_n231" / archivo,
                ("Código", "Valor"),
                lambda fila: (int(fila["Código"]), fila["Valor"]),
                ";",
            )
            for nombre, archivo in CATALOGOS.items()
        }
        self.establecimientos = filas_por_clave(
            origen / "establecimientos.csv",
            ("codigo_deis", "nombre", "region_codigo", "comuna_codigo", "servicio_salud_codigo"),
            self._establecimiento,
        )

    def _establecimiento(self, fila: dict[str, str]) -> tuple[int, dict]:
        deis = int(fila["codigo_deis"])
        resultado = {"codigo_deis": deis, "nombre": fila["nombre"]}
        for nombre in ("region", "comuna", "servicio_salud"):
            campo = f"{nombre}_codigo"
            codigo = int(fila[campo])
            etiqueta = self.tablas[nombre].get(codigo)
            if etiqueta is None:
                raise ValueError(f"código de {nombre} desconocido")
            resultado[campo] = codigo
            resultado[f"{nombre}_valor"] = etiqueta
        return deis, resultado

    def enriquecer(self, deis: int | None, tipo: int | None) -> dict:
        resultado = {}
        if deis is not None:
            if deis not in self.establecimientos:
                raise DatosInvalidos("establecimiento_deis desconocido")
            resultado["establecimiento"] = self.establecimientos[deis].copy()
        if tipo is not None:
            if tipo not in self.tablas["tipo_identificador"]:
                raise DatosInvalidos("tipo_identificador desconocido")
            resultado["tipo_identificador"] = tipo
            resultado["tipo_identificador_valor"] = self.tablas["tipo_identificador"][tipo]
        return resultado
