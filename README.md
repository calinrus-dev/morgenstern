# Morgenstern

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-AGPL--3.0--only-B91C1C.svg" alt="License: GNU AGPL-3.0" /></a>
  <a href="https://github.com/calinrus-dev/morgenstern/actions/workflows/ci.yml"><img src="https://github.com/calinrus-dev/morgenstern/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-11141A.svg" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/Rust-Tauri%202%20%2B%20Native%20Core-11141A.svg" alt="Rust Tauri 2 + Native Core" />
  <img src="https://img.shields.io/badge/UI-React%2019%20%2B%20TypeScript-11141A.svg" alt="React 19 + TypeScript" />
</p>

Morgenstern is a local-first writing studio and editorial production pipeline. Write and revise structured works in the **Tauri 2 desktop app**, the **multi-account Web/Mobile PWA**, the **Textual TUI**, or the **headless CLI** (`morgen`). A **Python engine** (`herramientas/`) manages schemas, sequential versioning, canon checks, staged LLM proposals, multi-agent editorial review, and EPUB/audio/video pipelines. A **Rust native worker** (`herramientas/native/`) handles parallel SHA-256 hashing and supervised FFmpeg media jobs.

[Quick Start](#quick-start) · [Desktop & Web Studio](docs/DESKTOP_AND_WEB.md) · [CLI & TUI Guide](docs/CLI_AND_TUI.md) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

> [!IMPORTANT]
> **Honest Project Status (v14.0):** Core writing, `WorkSchema` hierarchy, sequential revision control, offline canon checks, staged AI proposals, editorial traffic-light review, EPUB export, Tauri 2 desktop packaging, multi-account web server, and the Rust native worker are implemented and covered by CI across Linux and Windows. Production multi-user reverse-proxy hardening, full-work import/export manifests, and IndexedDB offline sync remain staged in [`docs/ROADMAP.md`](docs/ROADMAP.md).

---

## Quick Start

Start with an offline verification that needs no API keys, no GPU, and no desktop toolchain. Requires Python 3.11+ and Git.

```bash
git clone https://github.com/calinrus-dev/morgenstern.git
cd morgenstern
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
morgen doctor --json --offline
```

Look for clean offline checks in the JSON output. From here, choose a runtime path:

| Goal | Command from the repository root | What to check |
| --- | --- | --- |
| Run the interactive TUI offline | `morgenstern --provider mock` | Full-screen Textual workspace with project tree, slash commands, and zero external API calls. |
| Launch the Tauri 2 desktop app | `cd escritorio && npm ci && npm run desktop:dev` | Requires Node >=22.12, Rust stable, and system WebView (`libwebkit2gtk-4.1-dev` on Linux; WebView2 + MSVC on Windows). |
| Run the personal Web/Mobile PWA | `cd escritorio && npm ci && npm run build && npm run web:local` | Opens `http://127.0.0.1:1478`. First account registers locally; subsequent sign-ups require an invite. |
| Compile the Rust native core for CLI | `MORGENSTERN_BUILD_NATIVE=1 ./setup.sh` | Builds `bin/morgenstern-native` (`setup.ps1 -BuildNative` on Windows) for batch SHA-256 and FFmpeg jobs. |
| Run the headless CLI in Docker | `docker build -t morgenstern . && docker run --rm morgenstern doctor --json --offline` | Multi-stage Rust + Python image running as non-root `morgen` user. |
| Validate a contribution | `ruff check herramientas tests && mypy herramientas --ignore-missing-imports --python-version 3.12 && pytest tests -q` | See [Contributing](CONTRIBUTING.md) for the full Python, TypeScript, and Rust check gates. |

Optional extras are opt-in and excluded from the base install:

```bash
pip install -e ".[audio,embeddings]"   # Kokoro/PyTorch TTS + sentence-transformers
pip install -e ".[audio_coqui]"        # Coqui TTS backend
pip install -e ".[desktop]"            # PyInstaller for portable desktop bundle
```

Configure LLM providers via environment variables or a local `.env` copied from [`.env.example`](.env.example). API keys stay in the local process environment or `.env`; they are never sent to the React frontend.

---

## Platform & Capability Matrix

Every subsystem marked **Verified** is exercised by [`.github/workflows/ci.yml`](.github/workflows/ci.yml) on Ubuntu and Windows.

| Subsystem | Status | What Works Today | Honest Limitations / Next |
| --- | :---: | :--- | :--- |
| **Python Editorial Engine (`herramientas/`)** | **Verified** | Strict engine vs. content bunker separation (`herramientas/` vs. ignored `proyectos/`), 7 built-in `WorkSchema` hierarchies (`novela`, `saga`, `manual_tecnico`, `ensayo`, `divulgacion`, `libro_psicologia`, `libro_economia`), Jinja2 `bricks` scaffolding, sequential `texto_vNNN.md` versioning with revision lock checks, `CanonGuard`, `ContextShield`, `BudgetGuard`, `sqlite-vec` hybrid retrieval, and Git project checkpoints. | Semantic canon detection is heuristic/partial; legacy projects with invalid slugs require explicit repair before migration. |
| **Desktop Studio (`escritorio/`, Tauri 2)** | **Verified** | React 19 + TypeScript + Tauri 2 native shell (zero Electron, zero resident Node), dark-first editor, work outline, character appearances & evolution notes, persistent per-node chat, staged Factory (`goal -> tasks -> approval -> diff -> apply/discard`), editorial review, and EPUB export. CI builds Linux `.deb`/`.AppImage` and Windows NSIS bundles. | Relies on a local Python factory by default (`desktop:build:portable` bundles Python via PyInstaller without TTS models or FFmpeg). Audio/video batch pipelines run from the CLI. |
| **Multi-Account Web & Mobile PWA (`escritorio/scripts/web.cjs`)** | **Verified** | Per-account SQLite auth (`scrypt` + HttpOnly/Secure sessions + Origin checks + `X-Morgenstern-Account` guard), isolated server-side workspaces, local draft recovery with conflict comparison, invite-gated sign-ups, metered monthly OpenAI quotas (`store=false`), editorial traffic-light scoring, and EPUB download. | Reverse-proxy rate limiting per client IP, IndexedDB offline edit queue, and Tauri-to-Web work import/export are staged in [`docs/ROADMAP.md`](docs/ROADMAP.md). |
| **Rust Native Worker (`herramientas/native/`)** | **Verified** | Standalone JSON-over-stdin/stdout binary (`morgenstern-native`) for bounded parallel SHA-256 (`rayon`), WAV LUFS mastering, and MP4 rendering via supervised `ffmpeg`/`ffprobe` with timeouts and atomic temp-file replacement. Falls back cleanly to Python when absent. | FFmpeg performs the actual audio/video encoding; Rust supervises concurrency, timeouts, and atomic publication. |
| **LLM Providers & Multi-Agent Audit (`herramientas/providers/`)** | **Verified** | Unified async clients for OpenAI (including Responses API with `store=false`), Anthropic, Gemini, Kimi/Moonshot, OpenRouter, DeepSeek, Grok, Ollama, vLLM, and offline `mock`. 14-tool `ToolRegistry` sandbox, `MultiAgentAuditor`, and `PatchAgent` surgical rewrites. | Live provider integration tests are excluded from default offline CI runs; token cost figures are local estimates, not provider billing invoices. |
| **Export Pipelines (EPUB, Audio, Video)** | **Verified (EPUB/Media contract)** | Versioned EPUB 3 compilation (`EbookLib`) respecting full `WorkSchema` hierarchy, incremental SHA-256 delivery cache (`ManifestManager`), TTS audio pipeline (Kokoro ONNX / F5-TTS / Coqui), and FFmpeg promotional video rendering. | TTS models and weights are downloaded only when audio extras are explicitly installed and invoked. |

---

## Core Entry Points

```bash
# Headless CLI (scripts declared in pyproject.toml)
morgen doctor --json --offline                 # Local environment and dependency diagnostics
morgen init my-book --schema novela            # Scaffold an isolated project under proyectos/
morgen status my-book                          # Inspect work hierarchy, versions, and state
morgen build my-book --arc 001 --chapter 001   # Draft a leaf node with approval/staging controls
morgen export my-book --epub                   # Build a versioned EPUB delivery
morgen autopilot my-book                       # Execute approved task queue with budget & halt guards

# Full-screen interactive TUI (Textual + Rich)
morgenstern --provider mock                    # Launch offline; use /help for slash commands

# Desktop & Web Studio (from escritorio/)
npm run desktop:dev                            # Tauri 2 native window + Rust sidecar
npm run desktop:build                          # Platform installer (deb/rpm/AppImage or NSIS)
npm run web:local                              # Personal multi-device web server on 127.0.0.1:1478
```

See [`docs/CLI_AND_TUI.md`](docs/CLI_AND_TUI.md) for all subcommands, slash commands, and keyboard shortcuts, and [`docs/DESKTOP_AND_WEB.md`](docs/DESKTOP_AND_WEB.md) for Tauri packaging, HTTPS reverse-proxy setup, Android USB testing, and metered OpenAI configuration.

---

## Measured Performance

Reproduce local hashing measurements after compiling the Rust worker (`npm run native:build` inside `escritorio/`):

```bash
.venv/bin/python escritorio/scripts/benchmark-native.py
```

| Workload | Baseline | Measured | Scope & Notes |
| --- | ---: | ---: | --- |
| **Batch SHA-256 (16 x 8 MiB warm files)** | `224 ms` (Python) | **`107 ms`** (Rust, 2 threads) | Median on warm disk cache via `benchmark-native.py`. Below 4 files or 1 MiB total, Morgenstern stays in Python to avoid process spawn overhead. Does not measure FFmpeg encoding speed. |
| **Desktop bridge cold start (`list_projects`)** | `3.36 s` / `95 MiB` RSS | **`0.33 s`** / **`27 MiB`** RSS | Median of 3 Linux processes after deferring heavy imports in `herramientas/desktop/bridge.py`. Excludes WebView window memory and optional TTS/embedding models. |

---

## Repository Layout & Documentation

| Path | Contents |
| :--- | :--- |
| [`herramientas/`](herramientas/) | Core Python engine: CLI (`cli.py`), `bricks` scaffolding, EPUB/audio/video pipelines, and `desktop/bridge.py`. |
| [`herramientas/services/`](herramientas/services/) | Decoupled domain services: `WorkSchema`, `ArtifactService`, `CanonGuard`, `ContextRetriever`, `VectorStore`, `MultiAgentAuditor`, `AutopilotWorker`, `BudgetGuard`, `ToolRegistry`. |
| [`herramientas/providers/`](herramientas/providers/) | Async LLM provider adapters (OpenAI, Anthropic, Gemini, Kimi, OpenRouter, DeepSeek, Grok, Ollama, vLLM, Mock). |
| [`herramientas/conversational_cli/`](herramientas/conversational_cli/) | Active Textual full-screen TUI (`morgenstern` / `morgen-tui`). |
| [`herramientas/native/`](herramientas/native/) | Standalone Rust worker (`morgenstern-native`) for parallel SHA-256 and supervised FFmpeg jobs. |
| [`escritorio/`](escritorio/) | React 19 + TypeScript frontend, Tauri 2 Rust host (`src-tauri/`), and multi-account Web/Mobile server (`scripts/web.cjs`). |
| [`tests/`](tests/) | Python unit/contract test suite (`pytest` with >=75% coverage gate and Python/Rust contract tests). |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Engine/content isolation, `WorkSchema`, versioning, staging, Rust protocol, and security boundaries. |
| [`docs/DESKTOP_AND_WEB.md`](docs/DESKTOP_AND_WEB.md) | Desktop builds, portable packaging, multi-account web hosting, Android USB PWA, and OpenAI metering. |
| [`docs/CLI_AND_TUI.md`](docs/CLI_AND_TUI.md) | Headless CLI commands, interactive TUI reference, and environment configuration. |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Verified fixes and staged milestones for offline sync, backup/import, evaluation, and multi-user deployment. |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) & [`SECURITY.md`](SECURITY.md) | Required verification gates, engineering rules, and vulnerability reporting. |

---

## Contributing & License

Start with [`CONTRIBUTING.md`](CONTRIBUTING.md) and [open issues](https://github.com/calinrus-dev/morgenstern/issues). AI coding agents should read [`AGENTS.md`](AGENTS.md) before editing.

Licensed under the **GNU Affero General Public License v3.0 only** (`AGPL-3.0-only` — see [`LICENSE`](LICENSE)).

Under GNU AGPL-3.0, if you modify Morgenstern and distribute it **or make a modified version available to users over a network** (including hosting the Web Studio as a service), you must make the complete corresponding source code of your modified version available under the same AGPL-3.0 license.

<p align="center">
  <img src="escritorio/public/brand.svg" alt="Morgenstern Emblem" width="88" />
</p>
