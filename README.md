# Problema 2 · Banco de sangre: que no se venza ni falte

**Datos 100 % ficticios.** Las reglas de compatibilidad y vida útil corresponden al desafío.

## 1. Propósito clínico-operativo

El sistema ayuda a aprovechar las bolsas que vencen antes, conserva los glóbulos rojos `O-` como último recurso para otros grupos e impide reservar o transfundir unidades vencidas. Cada cambio de estado queda registrado por unidad. Los umbrales de stock permiten priorizar a qué donantes convocar y estimar cuántas unidades pedir para la semana.

- **Stack.** Python 3.12+ (desarrollado y verificado en Python 3.15), FastAPI, Pydantic v2, SQLite transaccional mediante `sqlite3` estándar, sin ORM externo, y Pytest.
- **Arquitectura.** `domain` concentra las reglas, `n231` valida catálogos, `database` gestiona SQLite y `service` aplica las transacciones. `schemas` valida entradas, `main` expone la API y `cli` reproduce la jornada.
- **Dedicación aproximada.** ~4 horas.
- **Datos.** El inventario, los donantes, los pacientes y el establecimiento del ejercicio son ficticios.

## 2. Ejecución rápida

Desde la raíz del proyecto, con Python 3.12 o posterior instalado, ejecuta el bloque de tu entorno. La suite contiene 45 pruebas. La simulación crea una base temporal y genera un resumen JSON.

**Windows · PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -v
python -m app.cli
uvicorn app.main:app --reload
```

**Linux/macOS · Bash**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -v
python -m app.cli
uvicorn app.main:app --reload
```

Abre [la documentación interactiva en `/docs`](http://127.0.0.1:8000/docs). La API usa `banco_sangre.sqlite3` por defecto. Para elegir otro archivo, define `BANCO_SANGRE_DB` antes de iniciar Uvicorn, por ejemplo con `$env:BANCO_SANGRE_DB = 'banco_sangre_demo.sqlite3'` en PowerShell o `export BANCO_SANGRE_DB=banco_sangre_demo.sqlite3` en Bash.

### Endpoints HTTP

| Método | Ruta | Éxito | Errores de dominio o entrada |
| --- | --- | --- | --- |
| `POST` | `/donaciones` | `201` alta de unidad | `409` unidad duplicada, `422` extracción futura o entrada inválida |
| `POST` | `/reservas` | `201` reserva aceptada | `409` stock compatible insuficiente, `422` entrada o código N°231 desconocido |
| `POST` | `/unidades/{unidad_id}/transfundir` | `200` unidad transfundida | `404` unidad inexistente, `409` conflicto de estado o de fecha efectiva, `422` formato inválido de `fecha_hora` |
| `POST` | `/unidades/{unidad_id}/descartar` | `200` unidad descartada | `404` unidad inexistente, `409` transición inválida o unidad vigente con motivo `vencida`, `422` entrada inválida |
| `GET` | `/unidades/{unidad_id}/historial` | `200` eventos en orden de registro, o `[]` para una unidad sin eventos | `404` unidad inexistente |
| `GET` | `/stock` | `200` stock disponible por componente y grupo | — |
| `GET` | `/alertas` | `200` listas `vencimiento` y `stock_bajo` | — |
| `GET` | `/donantes/elegibles?grupo=...` | `200` donantes elegibles del grupo | `422` grupo faltante o inválido |
| `GET` | `/recomendaciones/semanales` | `200` recomendación por grupo de glóbulos rojos | — |
| `GET`, `HEAD` | `/openapi.json` | `200` esquema OpenAPI | — |
| `GET`, `HEAD` | `/docs` | `200` documentación interactiva | — |
| `GET`, `HEAD` | `/docs/oauth2-redirect` | `200` página incluida por la documentación interactiva | — |
| `GET`, `HEAD` | `/redoc` | `200` documentación de referencia | — |

Ejecuta los cuatro ejemplos en orden desde Bash, con la API ya iniciada y una base nueva. Los ejemplos comparten la unidad ficticia `DEMO-PL-01`.

**1. Dar de alta una donación**

```bash
curl -sS -X POST http://127.0.0.1:8000/donaciones \
  -H 'Content-Type: application/json' \
  -d '{"unidad_id":"DEMO-PL-01","grupo":"AB-","componente":"plaquetas","fecha_extraccion":"2026-12-11"}'
```

**2. Reservar con enriquecimiento N°231**

```bash
curl -sS -X POST http://127.0.0.1:8000/reservas \
  -H 'Content-Type: application/json' \
  -d '{"request_id":"REQ-DEMO-01","receptor_grupo":"AB-","componente":"plaquetas","cantidad":1,"establecimiento_deis":999003,"paciente_id":"PAC-DEMO-01","tipo_identificador":7,"fecha_hora":"2026-12-16T00:00:00"}'
```

**3. Transfundir y leer el historial**

```bash
curl -sS -X POST http://127.0.0.1:8000/unidades/DEMO-PL-01/transfundir
curl -sS http://127.0.0.1:8000/unidades/DEMO-PL-01/historial
```

**4. Consultar alertas y donantes elegibles**

```bash
curl -sS http://127.0.0.1:8000/alertas
curl -sS 'http://127.0.0.1:8000/donantes/elegibles?grupo=O-'
```

## 3. Estados e invariantes temporales

```mermaid
stateDiagram-v2
    disponible --> reservada: reserva aceptada
    reservada --> transfundida: transfusión
    reservada --> disponible: 24 h o más sin uso y aún vigente
    disponible --> descartada: vencida o baja
    reservada --> descartada: vencida o baja
```

| Transición | Condición o respuesta |
| --- | --- |
| `disponible → reservada` | La unidad está vigente, es compatible y alcanza el stock para completar el pedido. |
| `reservada → transfundida` | La fecha efectiva debe estar entre `reservada_en` y el reloj operativo, inclusive. Si una reserva importada carece de hora, se aplican los límites conocidos de extracción y reloj operativo. |
| `reservada → disponible` | El barrido libera reservas con hora registrada al cumplir 24 horas sin uso y con la unidad aún vigente. |
| `disponible` o `reservada → descartada` | Motivo `baja` o `vencida`. Si la reserva cumple 24 horas y la unidad ya venció, prevalece el descarte. |
| `disponible → transfundida`, salida de un estado terminal o fecha efectiva fuera de rango | `409`. Se exige una reserva previa. `transfundida` y `descartada` son estados terminales. |

La transición y su evento se escriben en la misma transacción. `historial_estados` protege los eventos contra modificación y borrado. Cada evento registra `unidad_id`, `estado_anterior`, `estado_nuevo`, `fecha_hora`, `motivo` y `request_id` cuando corresponden. El historial también devuelve `historial_id`. En una transfusión, `fecha_hora` es un parámetro opcional. Si se omite, el servicio usa su reloj operativo.

## 4. Decisiones de diseño y límites

**Compatibilidad, protección de `O-` y FEFO (R3–R4).** Para glóbulos rojos, por ABO el receptor O admite O, A admite A y O, B admite B y O, y AB admite los cuatro grupos. Por Rh, un receptor negativo admite donante negativo y uno positivo admite ambos. El nivel 0 prioriza el grupo idéntico, incluido `O-` para un receptor `O-`. El nivel 1 incluye los compatibles distintos de `O-` y el nivel 2 deja `O-` como último recurso para otros grupos. Dentro de cada nivel, FEFO prioriza la menor `fecha_vencimiento` y usa `unidad_id` para resolver empates. Así se reduce merma dentro de la prioridad de compatibilidad y se conserva el respaldo universal de glóbulos rojos para los casos que lo necesitan.

**Vencimiento y fecha de extracción (R1, R5, R7).** La vida útil se calcula desde `fecha_extraccion` y suma 42 días para glóbulos rojos, 5 para plaquetas y 365 para plasma. Si `fecha_vencimiento < fecha_operativa` (`dias < 0`), el barrido descarta la unidad disponible o reservada. Si ambas fechas coinciden, la unidad sigue vigente ese día y genera `vence hoy` cuando está disponible. La ventana de alerta es inclusiva y alcanza 1 día para plaquetas y 3 para glóbulos rojos y plasma. El alta rechaza con `422` una extracción futura. La reserva, el stock, las alertas y la recomendación excluyen unidades precargadas con `fecha_extraccion > fecha_operativa`.

**Descarte persistente ante un faltante (CA6).** El barrido, la evaluación de candidatas y el resultado de la solicitud forman parte de la misma transacción. Un `409` por stock es un resultado de negocio que se confirma en SQLite junto con los descartes por `vencida` y sus eventos. Así, otro pedido ve el inventario actualizado. Un fallo técnico revierte la transacción.

**Separación de consultas y comandos (CQS) y reloj operativo.** La API separa las consultas de inventario de los comandos explícitos de alta, reserva, transfusión y descarte. R5 exige que las consultas de stock, alertas y recomendaciones apliquen el barrido persistente. Esa actualización depende del reloj del servicio, fijo por defecto en `2026-12-16T00:00:00` e inyectable mediante `crear_app(reloj=...)`. Los GET de inventario carecen de un parámetro de fecha y la fecha declarada en una reserva carece de efecto sobre el barrido. La CLI avanza su propio reloj con las fechas de las solicitudes.

**Idempotencia y concurrencia (R6).** SQLite usa `WAL`, `busy_timeout=30000` e `isolation_level=None`. `BEGIN IMMEDIATE` toma el bloqueo de escritura antes de leer el stock, de modo que dos reservas simultáneas ven estados consistentes. La prueba usa dos hilos sincronizados con `threading.Barrier(2)` que compiten por una unidad en el mismo archivo SQLite. Repetir un `request_id` devuelve el mismo resultado guardado y el mismo código HTTP, incluso si cambia la `fecha_hora` declarada o si la solicitud original fue rechazada.

**Pedidos de varias unidades.** El pedido se reserva completo o se rechaza. Si se piden 30 unidades `O-` y hay 12 compatibles, la respuesta es `409` con `"cantidad_solicitada": 30`, `"cantidad_disponible": 12` y `"unidades_asignadas": []`. Evitar un bloqueo parcial deja las 12 unidades visibles para que el equipo solicitante decida si emite un pedido ajustado o evalúa su protocolo de transfusión masiva o derivación en red. `cantidad_disponible` es el conteo compatible al evaluar el pedido.

**Recomendación semanal.** `GET /recomendaciones/semanales` calcula estos valores por grupo de glóbulos rojos después del barrido.

| Campo | Cálculo |
| --- | --- |
| `stock_disponible` | Unidades vigentes en estado `disponible`, con extracción hasta la fecha operativa. |
| `umbral_minimo` | Objetivo configurado para el grupo en `umbrales.json`. |
| `vencen_7_dias` | Unidades de ese stock con vencimiento entre hoy y hoy + 7 días, inclusive. |
| `stock_util_fin_semana` | `stock_disponible - vencen_7_dias`. |
| `reposicion_minima_segura` | `max(0, umbral_minimo - stock_util_fin_semana)`. |
| `demanda_insatisfecha_hoy` | Suma de `cantidad` de solicitudes únicas rechazadas por stock ese día, agrupadas por grupo receptor. Cada rechazo asignó cero unidades. |
| `unidades_recomendadas_pedir` | `reposicion_minima_segura + demanda_insatisfecha_hoy`. |

La recomendación combina la cobertura de un umbral con la demanda ya observada. Los consumos futuros y las entregas previstas quedan fuera de la fórmula.

**Alcance y N°231.** La interfaz gráfica, la autenticación y la compatibilidad cruzada ABO/Rh para plaquetas y plasma quedan fuera del alcance. Estos dos componentes admiten reservas con grupo idéntico y participan en altas, vencimientos y alertas. Los catálogos N°231 de DEIS MINSAL en `codigos_n231/` se leen como UTF-8 con BOM y separador `;`. En el dataset, `tipo_identificador: 7` se valida y se devuelve con `tipo_identificador_valor`. El `establecimiento_deis` se contrasta con `establecimientos.csv` y la respuesta incorpora el establecimiento con los códigos y etiquetas de región, comuna y servicio de salud. El alcance de la norma aquí se limita a la codificación de esos datos.

## 5. Resultados de la simulación del 2026-12-16

`python -m app.cli` reprodujo **40 líneas de solicitudes** sobre **200 unidades y 80 donantes**. Procesó **34 solicitudes aceptadas**, **5 duplicadas** y **1 rechazada**. Las duplicadas fueron `REQ-0004`, `REQ-0012`, `REQ-0021`, `REQ-0029` y `REQ-0034`. Los pedidos de receptores `B-` usaron primero su propio grupo y, al agotarse, recurrieron a `O-`. La solicitud `REQ-0031` pidió una unidad `O-` y encontró **0 compatibles**.

| Estado final | Unidades |
| --- | ---: |
| `disponible` | 60 |
| `reservada` | 71 |
| `transfundida` | 42 |
| `descartada` | 27 |
| **Total** | **200** |

El barrido añadió **9 descartes** a los 18 que ya figuraban en el inventario. Las **15 unidades de glóbulos rojos** disponibles y vigentes al inicio que vencían dentro de la ventana de siete días fueron asignadas durante la jornada. La combinación de compatibilidad y FEFO dejó **0 unidades disponibles de glóbulos rojos** por vencer en esa ventana. Se emitieron **6 alertas de plaquetas** (4 vencen hoy y 2 vencen en 1 día) y **8 alertas de stock bajo** de glóbulos rojos.

`convocatoria_donantes` agrupa a los donantes elegibles de cada grupo bajo umbral. Exige al menos 90 días desde la última donación y `diferido = "no"`. La lista de cada grupo se ordena de la donación más antigua a la más reciente y desempata por `donante_id`.

| Grupo | Stock disponible | Umbral mínimo | Reposición mínima segura | Demanda insatisfecha hoy | Unidades recomendadas | Donantes elegibles |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `O-` | 0 | 10 | 10 | 1 | 11 | 5 |
| `O+` | 19 | 25 | 6 | 0 | 6 | 19 |
| `A-` | 3 | 8 | 5 | 0 | 5 | 4 |
| `A+` | 6 | 20 | 14 | 0 | 14 | 12 |
| `B-` | 0 | 4 | 4 | 0 | 4 | 3 |
| `B+` | 2 | 10 | 8 | 0 | 8 | 1 |
| `AB-` | 0 | 2 | 2 | 0 | 2 | 1 |
| `AB+` | 0 | 4 | 4 | 0 | 4 | 1 |
| **Total** | **30** | **83** | **53** | **1** | **54** | **46** |

## 6. Cómo se usó y validó la inteligencia artificial

### Spec-Driven Development (SDD)

La especificación se redactó antes del código y fue la fuente de verdad para implementar y verificar los cambios. Esa secuencia distingue el trabajo de la generación improvisada (*vibe coding*). Cada creación o modificación de código de producción estuvo precedida por una fase de planificación y por la aprobación humana explícita de la especificación.

- **Especificación de sistema inmutable.** `AGENTS.md` fijó las fronteras de alcance, la preferencia por `sqlite3`, `csv` y `json` de la biblioteca estándar, y las reglas de uso de herramientas.
- **Especificación de tarea.** `task-plan.md` reunió las reglas R1–R8, los criterios CA1–CA7, los contratos HTTP y de datos, y la lista de archivos con permisos `READ-ONLY` o `CREATE/WRITE`. Los modelos de entrada hacen cumplir el contrato de campos con `extra="forbid"`.

### Ciclo de trabajo

1. **Especificación y análisis de dominio.** Se usó **Google AI Studio con Gemini 4 Carbon** como par de diseño fuera del código para auditar los datos de entrada y precisar invariantes antes de programar. La preservación de `O-`, la persistencia del descarte ante un rechazo (CA6), la frontera `dias == 0` (R7) y la integración de los catálogos DEIS de la Norma Técnica N°231 se concretaron en `task-plan.md` dentro del IDE.
2. **Ejecución gobernada.** Se usó **Codex con GPT-6.2 Sol** en el IDE para implementar cambios únicamente en las rutas aprobadas. RTK comprimió salidas de terminal y diffs, con comandos nativos de Git o PowerShell como alternativa cuando RTK fallaba o una opción era incompatible. CodeGraph permitió navegar por símbolos y sus llamadas para acotar el código que el agente debía cargar en contexto. Estas herramientas y las instrucciones del agente se usaron durante el desarrollo. Para ejecutar la entrega basta Python 3.12 o posterior con las dependencias de `requirements.txt`.
3. **Verificación contra la especificación.** `ejemplos_aceptacion.json` sirvió como especificación ejecutable de CA1–CA7 mediante Pytest. La suite cubrió además la matriz ABO/Rh, los estados, la liberación a las 24 horas, la simulación completa y una carrera con dos hilos y `threading.Barrier(2)` sobre SQLite con `WAL` y `BEGIN IMMEDIATE`. Se cotejaron las huellas SHA-256 de las 12 fuentes `READ-ONLY` antes y después, se atendieron avisos estáticos de SonarQube y se revisó el comportamiento contra la especificación mediante Revisión Adversaria. Los comentarios se reservaron para invariantes y decisiones no evidentes.

### Segundo ciclo SDD

La primera implementación pasó **40/40** pruebas. La Revisión Adversaria detectó tres defectos temporales que la suite inicial no cubría. El equipo actualizó `task-plan.md` con los contratos correctivos, aprobó el alcance y añadió una prueba de regresión para cada defecto. La validación final obtuvo **45/45** pruebas aprobadas y veredicto **`PASS`**.

| Defecto detectado | Contrato verificado por la regresión |
| --- | --- |
| Una fecha del cliente podía adelantar el barrido persistente en SQLite. | Solo el reloj operativo gobierna los descartes y las liberaciones. |
| Una transfusión podía registrarse antes de la reserva. | Se exige `reservada_en <= fecha_efectiva` cuando existe hora de reserva. Una fecha anterior devuelve `409` y la igualdad es válida. |
| Una extracción futura podía ingresar por alta o aparecer disponible. | Se exige `fecha_extraccion <= fecha_operativa`. El alta futura devuelve `422` y las precargas futuras quedan fuera del stock y de las candidatas a reserva. |
