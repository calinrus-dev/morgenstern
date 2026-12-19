# CLI & Interactive TUI Guide

Morgenstern exposes both a scriptable headless CLI (`morgen`) and a full-screen Textual terminal interface (`morgenstern` / `morgen-tui`).

---

## 1. Installation Scripts

Platform helpers create `.venv`, install base dependencies, configure `.githooks/pre-commit`, and optionally compile the Rust native worker:

```bash
# Linux / macOS
MORGENSTERN_BUILD_NATIVE=1 ./setup.sh

# Windows (PowerShell)
powershell -NoProfile -File setup.ps1 -BuildNative -Desktop
```

Base installs skip heavy TTS and embedding dependencies. Add them only when needed:

```bash
pip install -e ".[audio,embeddings]"   # Kokoro/PyTorch TTS + sentence-transformers
pip install -e ".[audio_coqui]"        # Coqui TTS
pip install -e ".[audio_f5]"           # F5-TTS
```

---

## 2. Headless CLI (`morgen`)

Console scripts registered in [`pyproject.toml`](../pyproject.toml):

| Command | Entry Point | Role |
| --- | --- | --- |
| `morgen` | `herramientas.cli:main` | Unified headless CLI |
| `morgenstern` / `morgen-tui` | `herramientas.conversational_cli.main:main` | Full-screen Textual TUI |
| `morgen-build` | `herramientas.compilador:main` | Markdown -> EPUB compiler |
| `morgen-validate` | `herramientas.validadores:main` | Structure, format, EPUB, and budget validator |
| `morgen-audio` | `herramientas.audio_pipeline:main` | TTS audiobook synthesis & mastering |
| `morgen-video` | `herramientas.video_pipeline:main` | Promotional video rendering (FFmpeg) |
| `morgen-bricks` | `herramientas.bricks:main` | Jinja2 project/node/character scaffolding |

### Primary `morgen` Subcommands

```bash
morgen doctor [--json] [--offline]      # Verify Python, FFmpeg, sqlite-vec, Rust core, and providers
morgen config                           # Interactive initial configuration assistant
morgen init <slug> [--schema novela]    # Create a new isolated project bunker under proyectos/
morgen create <slug> ...                # Scaffold arcs, parts, chapters, sections, or characters
morgen status <slug>                    # Show work structure, versions, and production metrics
morgen build <slug> ...                 # Draft a leaf node into staging with approval checks
morgen export <slug> ...                # Compile EPUB, audio, or video deliverables
morgen autopilot <slug> ...             # Run approved tasks with budget & emergency halt guards
morgen restore <slug> ...               # Restore a project to a local Git checkpoint
morgen gc                               # Clean temporary staging/cache artifacts
morgen prueba                           # Run a smoke check against the configured pipeline
```

---

## 3. Interactive TUI (`morgenstern`)

Launch without external API calls using the mock provider:

```bash
morgenstern --provider mock
```

### Keyboard Shortcuts
- `Ctrl+P` — Switch project
- `Ctrl+N` — Switch structural node
- `Ctrl+M` — Switch provider/model
- `Ctrl+H` — Switch chat session (`Ctrl+Shift+N` new chat, `Ctrl+Shift+P` new project)
- `Ctrl+U` / `Ctrl+D` — Scroll chat from any focused widget
- `Enter` / `Shift+Enter` — Send / insert newline
- `Escape` — Cancel active agent response while preserving partial output

### Slash Commands
Type `/` in the input bar for inline completion (run `/help` for the full list):

- **Navigation & Sessions:** `/project`, `/node`, `/chat`, `/save`, `/clear`, `/theme`, `/exit`
- **Providers & Control:** `/model`, `/provider`, `/fallback`, `/doctor`, `/stream`, `/auto`, `/tools`
- **Production & Review:** `/create`, `/build`, `/export`, `/plan`, `/goal`, `/autopilot`, `/accept`, `/deny`, `/preview`, `/diffs`
- **Inspection & Safety:** `/status`, `/dashboard`, `/costs`, `/context`, `/lore`, `/history`, `/checkpoint`, `/restore`, `/todo`, `/copy`

---

## 4. Environment Configuration

Copy [`.env.example`](../.env.example) to `.env` in the repository root. Never commit `.env`.

Supported LLM providers (`herramientas/providers/`):
- **Cloud:** OpenAI (`OPENAI_API_KEY`), Anthropic (`ANTHROPIC_API_KEY`), Google Gemini (`GEMINI_API_KEY`), Kimi/Moonshot (`KIMI_API_KEY`), OpenRouter (`OPENROUTER_API_KEY`), DeepSeek (`DEEPSEEK_API_KEY`), xAI Grok (`GROK_API_KEY` or `XAI_API_KEY`).
- **Local:** Ollama (`OLLAMA_BASE_URL`), vLLM (`VLLM_BASE_URL`).
- **Offline Testing:** `mock` (zero network calls).
