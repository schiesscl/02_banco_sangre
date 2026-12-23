# WORKFLOW: REVISIÓN ADVERSARIAL (RED-TEAM)

Ejecuta esta revisión defensiva solo por invocación del desarrollador antes del commit. Contrasta `task-plan.md` con la evidencia del ticket. En Git, lista primero nombres mediante `git status --short --untracked-files=all` y `git diff --name-status <base-acordada>`. Distingue cambios preexistentes mediante el estado inicial acordado. Lee contenido solo de rutas autorizadas, con `rtk git diff <base-acordada> -- <rutas-autorizadas>` y lectura dirigida de archivos nuevos permitidos. Recurre a la salida nativa si RTK falla o resume evidencia necesaria. Sin Git, usa el inventario inicial y copias autorizadas. Si falta evidencia para evaluar un criterio, regístrala como bloqueo.

1. **Blast Radius.** ¿Incluye el ticket archivos o cambios fuera de la lista autorizada?
2. **Criterios de aceptación.** ¿Falta algún requisito verificable o caso límite?
3. **Ponytail.** ¿Hay código muerto, abstracciones innecesarias o dependencias evitables?
4. **Seguridad.** ¿Hay validaciones faltantes, riesgo de inyección, exposición de datos o errores silenciados? Documenta el hallazgo y su corrección.
5. **Pruebas.** ¿Cubren los comportamientos de riesgo y aportan evidencia de ejecución?

Formato de salida obligatorio

- **VEREDICTO:** `PASS` o `FAIL`.
- **HALLAZGOS BLOQUEANTES:** lista concisa con `archivo:línea` cuando exista una línea relevante. Si el veredicto es `PASS`, escribe «Ninguno».
