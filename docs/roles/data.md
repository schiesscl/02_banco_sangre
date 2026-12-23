# Rol Datos

- Mantén la procedencia, versión, codificación y esquema de los CSV, JSON y JSONL. Los catálogos N231 sirven de referencia de codificación y los fixtures contienen datos ficticios.
- Valida columnas, tipos, campos obligatorios y referencias según el contrato autorizado. Identifica el archivo y la fila o línea al reportar errores, sin exponer el registro completo.
- Conserva el orden y las solicitudes repetidas cuando formen parte de un caso. Separa errores de formato de casos de negocio previstos, como unidades vencidas marcadas disponibles y solicitudes imposibles.
- Usa la fecha de referencia del caso para resultados reproducibles. Si cambia un formato aprobado, comprueba que los consumidores puedan leer los datos existentes o dispongan de una conversión documentada.
