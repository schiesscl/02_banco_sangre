# Entorno local

Abre la carpeta que contiene `AGENTS.md` como raíz del workspace. Los adaptadores son archivos de texto con rutas relativas al proyecto.

| Cliente | Entrada de instrucciones |
| --- | --- |
| Codex en VS Code y GitHub Copilot | `AGENTS.md`. Copilot también dispone de `.github/copilot-instructions.md`. [VS Code](https://code.visualstudio.com/docs/agent-customization/custom-instructions) |
| Claude Code | `CLAUDE.md` importa `@AGENTS.md`. [Claude Code](https://code.claude.com/docs/en/memory) |
| Gemini CLI | `GEMINI.md` importa `@./AGENTS.md`. [Gemini CLI](https://geminicli.com/docs/cli/gemini-md/#modularize-context-with-imports) |
| Google Antigravity | `AGENTS.md` en la raíz. `.antigravity/rules.md` es el puntero solicitado. [Descubrimiento de reglas](https://antigravity.google/docs/rules/?tab=ide) |
| Cursor y Windsurf | `AGENTS.md` en la raíz, con `.cursorrules` como puntero adicional de Cursor. [Cursor](https://cursor.com/docs/context/rules) · [Windsurf](https://docs.windsurf.com/windsurf/cascade/agents-md) |
| MiniMax Code CLI | `AGENTS.md` en modo de trabajo con contexto de workspace. [MiniMax Code](https://code.minimax.io/docs/cli/quick-start) |

## Windows (PowerShell)

RTK se instala con WinGet. Abre otra terminal si se acaba de actualizar el `PATH`.

```powershell
winget install rtk-ai.rtk
```

```powershell
rtk --version
rtk init -g --dry-run
rtk init -g
rtk gain
```

CodeGraph se instala con el script oficial. Ábrelo para inspeccionarlo antes de ejecutarlo, luego reinicia la terminal para cargar el `PATH` actualizado.

```powershell
irm https://raw.githubusercontent.com/colbymchenry/codegraph/main/install.ps1 | iex
```

```powershell
codegraph --version
codegraph install
codegraph init
codegraph status
```

## macOS y Linux (zsh/bash)

Usa el tap oficial de Homebrew, o el instalador oficial donde no uses Homebrew. Si el instalador agrega RTK a `~/.local/bin`, incorpora ese directorio al `PATH` de tu shell.

```bash
brew install rtk-ai/tap/rtk
```

```bash
curl -fsSL https://raw.githubusercontent.com/rtk-ai/rtk/master/install.sh | sh
```

```bash
rtk --version
rtk init -g --dry-run
rtk init -g
rtk gain
```

Inspecciona el instalador de CodeGraph antes de ejecutarlo. En una nueva terminal, corre los comandos de configuración desde la raíz del proyecto.

```bash
curl -fsSL https://raw.githubusercontent.com/colbymchenry/codegraph/main/install.sh | sh
```

```bash
codegraph --version
codegraph install
codegraph init
codegraph status
```

## Opciones de RTK y CodeGraph

- `rtk init -g` configura Claude Code por defecto. Usa `--codex`, `--copilot`, `--gemini` o `--agent <nombre>` según `rtk init --help`. Si tu versión ofrece las opciones interactivas solicitadas, selecciona `y` para aplicar el parche de configuración y habilitar el proxy, `1` para usar el hook `SessionStart` y `N` para lecturas sobredimensionadas. El proxy es opcional y modifica el flujo de peticiones del agente. Si cambia el menú, sigue las etiquetas que describan esas funciones. [Instalación de RTK](https://github.com/rtk-ai/rtk/blob/develop/docs/guide/getting-started/installation.md) · [Proxy de RTK](https://github.com/rtk-ai/rtk#readme)
- Si `rtk gain` falla por permisos de SQLite, usa `RTK_DB_PATH` con la ruta a un archivo de base de datos dentro de un directorio local existente y escribible. Si el inicializador de Claude no encuentra su carpeta, apunta `CLAUDE_CONFIG_DIR` al directorio de configuración de Claude que quieras usar. [Base de seguimiento de RTK](https://github.com/rtk-ai/rtk/blob/develop/docs/usage/TRACKING.md)
- `codegraph install` conecta el MCP a los clientes seleccionados y es opcional para uso exclusivo de CLI. `codegraph init` crea el índice desde la raíz y requiere la decisión del desarrollador. Si `.codegraph/` ya existe, empieza por `codegraph status`. [CodeGraph](https://github.com/colbymchenry/codegraph#get-started)

## System 1 local opcional (Laya)

Usa un Python compatible instalado (por ejemplo, Python 3.12) y un entorno separado. En Windows, verifica que `python --version` resuelva al intérprete y no al alias de Microsoft Store. Usa una ruta absoluta al intérprete si es necesario.

```powershell
python -m venv .venv-laya
./.venv-laya/Scripts/python.exe -m pip install huggingface_hub laya tiktoken sentencepiece
./.venv-laya/Scripts/python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('convaiinnovations/laya')"
```

```bash
python3 -m venv .venv-laya
./.venv-laya/bin/python -m pip install huggingface_hub laya tiktoken sentencepiece
./.venv-laya/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('convaiinnovations/laya')"
```

Para macOS Intel, sustituye la línea de instalación por la siguiente para usar las versiones compatibles con las ruedas de PyTorch publicadas para esa plataforma.

```bash
./.venv-laya/bin/python -m pip install 'numpy<2' 'torch==2.2.2' 'transformers==4.57.6' huggingface_hub laya tiktoken sentencepiece
```

El primer `snapshot_download` requiere red y espacio para el contenido del repositorio del modelo. El entorno virtual y la caché son locales. [Laya en PyPI](https://pypi.org/project/laya/) · [Checkpoint en Hugging Face](https://huggingface.co/convaiinnovations/laya)

En la auditoría se comprobaron en Windows RTK 1.0.1 (`init -g --dry-run` y `gain` con rutas locales temporales) y CodeGraph 1.6.2 (`status` sobre el índice existente). Los comandos de instalación se comprobaron contra la documentación de sus proyectos.
