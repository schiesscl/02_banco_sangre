# Higiene de herramientas

- Usa `rtk` para comandos de salida extensa y compatibles, como `rtk git diff` o `rtk rg`. Si la compresión oculta datos necesarios, usa `rtk bypass <comando>` con las rutas autorizadas. Si RTK falta o falla, usa el comando nativo.
- Si `.codegraph/` existe, `codegraph status` confirma si el índice contiene código. Para código indexado, empieza con `codegraph_explore` o `codegraph explore`, localiza símbolos con `codegraph query` y acota las consultas a las rutas autorizadas. Si falta un índice, espera a que el desarrollador decida indexar.
- Para evitar el coste de cargar herramientas MCP, usa `git`, `gh` y `rg` para sus funciones nativas. Mantén activas dos o tres herramientas MCP como máximo, con CodeGraph primero cuando aporte valor. Agrupa consultas relacionadas y solicita solo la salida necesaria.
- Abre los documentos y workflows bajo demanda. Las políticas de alcance del plan se aplican también a lecturas indirectas, diffs y comandos que ejecuten otras herramientas.
