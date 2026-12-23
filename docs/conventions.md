# Convenciones

- Mantén los nombres de campos y archivos existentes en `snake_case`, junto con sus tildes, valores enumerados, codificación UTF-8 y formatos documentados. Conserva fechas e identificadores según el contrato de cada archivo.
- Usa Conventional Commits cuando trabajes en un checkout Git. La forma es `tipo(alcance): descripción`, por ejemplo, `docs(data): documentar los casos de aceptación`.
- Limita los cambios al comportamiento aprobado. Si se incorpora código, separa lectura y escritura de archivos, validación y reglas del dominio. Reutiliza el lector o validador existente cuando esté disponible.
- Para código nuevo, centraliza la traducción de errores en el punto de entrada. Distingue archivo ilegible, formato inválido y rechazo de negocio. Incluye archivo y fila o línea cuando aporten contexto. Evita volcar registros completos y conserva la causa para diagnóstico.
