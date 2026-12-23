# Arquitectura

El proyecto es un paquete de datos de un desafío de banco de sangre. Su estructura observable separa entradas, referencias, parámetros y resultados esperados. Las flechas describen su consumo conceptual por una implementación futura.

```text
solicitudes.jsonl ────────────┐
unidades.csv ────────────────┤
donantes.csv ────────────────┼─> Validación y reglas del desafío
establecimientos.csv ────────┤         │
codigos_n231/*.csv ──────────┤         v
umbrales.json ───────────────┘   Resultados a contrastar
                                       ^
                                       │
                            ejemplos_aceptacion.json
```

- Entradas y catálogos son archivos fuente. `umbrales.json` contiene parámetros del desafío y `ejemplos_aceptacion.json` contiene las expectativas CA1–CA7.
- La auditoría de raíz y dos niveles encontró `.venv` con Python 3.15.1 y un índice CodeGraph con cero archivos, nodos y aristas. La carpeta carece de metadatos Git y de manifiestos de implementación. Lenguaje de aplicación, framework, ORM, base de datos, linter y suite quedan sin declarar. La estructura observada corresponde a un paquete de fixtures con fronteras lógicas de datos.
- `LEEME.txt` documenta la naturaleza ficticia de los datos, los casos intencionales y el alcance de los catálogos N231. El modelo lógico está en `data-model.md`.
