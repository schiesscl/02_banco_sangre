# WORKFLOW: SINCRONIZACIÓN DE DOCUMENTACIÓN VIVA

Ejecuta este flujo solo por invocación del desarrollador. Inspecciona el diff de la rama respecto de la base acordada con `rtk git diff <base-acordada> -- <rutas-autorizadas>` y revisa los archivos nuevos que el plan autorice. Si RTK falla, usa Git nativo. En una carpeta sin Git, parte del inventario inicial y de las copias autorizadas.

1. Si cambió el flujo o una frontera entre módulos, actualiza `docs/architecture.md`.
2. Si cambió una entidad, relación, esquema o política de migración, actualiza `docs/data-model.md`.
3. Si cambió una convención o un estándar de rol, actualiza `docs/conventions.md` o el archivo de rol afectado en `docs/roles/`.
4. Si todos los documentos están al día, responde «Docs sincronizados, sin cambios requeridos» y termina sin editar.

Antes de editar cualquier documento que quede fuera de la lista autorizada, pide ampliar el plan. Al terminar el PR, recuerda eliminar o archivar `task-plan.md` según la decisión de cierre.
