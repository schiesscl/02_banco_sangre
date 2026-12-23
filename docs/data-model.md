# Modelo de datos

| Entidad o artefacto | Archivo | Identificador o relación |
| --- | --- | --- |
| Unidad de inventario | `unidades.csv` | `unidad_id`. Registra grupo, componente, fecha de extracción y estado. |
| Solicitud | `solicitudes.jsonl` | `request_id` se repite intencionalmente. `establecimiento_deis` referencia `codigo_deis`. `paciente_id` se interpreta con `tipo_identificador`. |
| Donante ficticio | `donantes.csv` | `donante_id`. Registra grupo, última donación y diferimiento. El inventario carece de una clave de donante. |
| Establecimiento ficticio | `establecimientos.csv` | `codigo_deis`. Región, comuna y servicio de salud referencian los catálogos respectivos. |
| Catálogos versionados | `codigos_n231/*.csv` | Región, comuna, servicio de salud y tipo de identificador son referencias de codificación. |
| Umbrales y aceptación | `umbrales.json`, `ejemplos_aceptacion.json` | Stock mínimo por grupo para el componente configurado, alerta de vencimiento, fecha de referencia y casos CA1–CA7. |

Los fixtures incluyen unidades vencidas marcadas como disponibles y solicitudes imposibles de satisfacer. Conserva esos escenarios y las solicitudes repetidas al preparar entradas de prueba.

Los cambios de esquema requieren aprobación. Como aquí se intercambian archivos, describe la compatibilidad con versiones previas, la conversión reversible si aplica y la actualización coordinada de fixtures y criterios de aceptación. Para actualizar un catálogo de referencia, registra la versión de origen y revisa las claves afectadas.
