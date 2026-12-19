# Architecture Overview

Morgenstern separates **editorial tooling** from **creative intellectual property** and splits execution across three runtimes: a Python orchestration engine, a Rust native media/hash worker, and a React 19 UI delivered as either a Tauri 2 desktop app or a multi-account Web/Mobile PWA.

```text
+-----------------------------------------------------------------------+
|  Clients                                                              |
|  - Desktop Studio (React 19 + Tauri 2, src-tauri/ IPC, no HTTP)       |
|  - Web / Mobile PWA (React 19 + Node scripts/web.cjs + SQLite auth)   |
|  - Interactive TUI (Textual + Rich: herramientas/conversational_cli/) |
|  - Headless CLI (morgen: herramientas/cli.py)                         |
+-----------------------------------+-----------------------------------+
                                    |
                                    v  JSON bridge / direct Python calls
+-----------------------------------------------------------------------+
|  Python Editorial Engine (herramientas/)                              |
|  - WorkSchema & Bricks scaffolding (bricks.py, bricks_templates/)     |
|  - Sequential versioning & staging (ArtifactService, lock_manager)    |
|  - Context & Canon (ContextRetriever, VectorStore, CanonGuard)        |
|  - Agents & Review (AgentLoop, ToolRegistry, MultiAgentAuditor,       |
|    EditorialReview, PatchAgent, AutopilotWorker, BudgetGuard)         |
|  - LLM Providers (OpenAI, Anthropic, Gemini, Kimi, DeepSeek, Grok,    |
|    OpenRouter, Ollama, vLLM, Mock)                                    |
|  - Export Pipelines (compilador.py EPUB, audio_pipeline, video)       |
+-----------------+-------------------------------------+---------------+
                  |                                     |
                  v  JSON stdin/stdout                  v  Isolated FS
+-----------------------------------+   +-------------------------------+
|  Rust Native Core                 |   |  Project Bunkers (proyectos/) |
|  herramientas/native/             |   |  (gitignored, self-contained) |
|  - Parallel SHA-256 (rayon)       |   |  - config_proyecto.md         |
|  - WAV LUFS mastering (FFmpeg)    |   |  - Schema hierarchy levels    |
|  - MP4 video rendering (FFmpeg)   |   |  - characters & world canon   |
+-----------------------------------+   |  - .agentes/ (staging, chats, |
                                        |    memory, checkpoints)       |
                                        +-------------------------------+
```

---

## 1. Engine vs. Content Bunkers

- **`herramientas/` (Engine):** Reusable application logic, prompts (`herramientas/prompts/`), Jinja2 templates (`herramientas/bricks_templates/`), validators, and exporters. Contains zero project-specific lore or manuscripts.
- **`proyectos/` (IP Bunkers):** Ignored by Git. Each work lives in its own self-contained directory containing its `config_proyecto.md`, structural levels, world/character files, and `.agentes/` state (staging, chat sessions, memory index, cost ledger, checkpoints). Moving a project folder moves its entire state without cross-project dependencies.

---

## 2. Schema-Driven Hierarchy (`WorkSchema`)

Morgenstern does not assume every book is an `arc -> chapter` novel. [`herramientas/services/work_schema.py`](../herramientas/services/work_schema.py) defines seven built-in schemas:

| Schema | Hierarchy | Characters / World / Tension |
| --- | --- | :---: |
| `novela` | `arcos` -> `capitulos` | Yes |
| `saga` | `tomos` -> `arcos` -> `capitulos` | Yes |
| `manual_tecnico` | `partes` -> `capitulos` -> `secciones` | No |
| `ensayo` | `partes` -> `capitulos` | No |
| `divulgacion` | `partes` -> `capitulos` | No |
| `libro_psicologia` | `partes` -> `capitulos` | No |
| `libro_economia` | `partes` -> `capitulos` | No |

- Structural folders and character directories use 3-digit numeric prefixes (`001_`, `002_`, ...).
- Services address any leaf node by `slugs: tuple[str, ...]` rather than fixed `(arc, chapter)` pairs.
- Manuscript revisions are stored as sequential files (`texto_v001.md`, `texto_v002.md`, ...) managed exclusively by [`herramientas/services/artifact_service.py`](../herramientas/services/artifact_service.py). Saves verify the current head revision under a file lock to reject stale overwrites.

---

## 3. Orchestration, Approval & Guardrails

Every AI-assisted workflow runs behind explicit isolation boundaries:

- **Staging & Approval (`ArtifactService`, `ConfirmationService`):** Generated drafts and rewrites land in `.agentes/staging/`. Applying a proposal requires explicit user review and diff approval.
- **14-Tool Sandbox (`herramientas/services/tooling/`):**
  - 7 core tools (`schema_core.py`): `read`, `create_artifact`, `edit_staging`, `audit`, `plan`, `search_lore`, `compile_verify`.
  - 7 workspace management tools (`schema_extra.py`): `init_project`, `create_container`, `update_system_prompt`, `status`, `create_arc`, `create_chapter`, `create_character`.
- **Context & Canon:**
  - `ContextRetriever` combines TF-IDF with `sqlite-vec` embeddings (`VectorStore`, `EmbeddingClient`).
  - `ContextShield` bounds context window payloads.
  - `CanonGuard` performs offline validation against project rules, characters, aliases, and timeline facts.
  - `character_appearances.py` traces explicit character and alias mentions across saved chapter heads and links them back to specific revisions.
- **Editorial Review (`herramientas/desktop/editorial_review.py` & `multi_agent_audit.py`):**
  - Multi-agent specialist auditors (canon, style, structure, format, narrative, synthesis) plus `PatchAgent` for targeted revisions.
  - Chapter traffic-light scoring evaluates saved revisions (>=60 words) across three weighted axes — projection (25%), progression (35%), coherence (40%) — on a `0.0–5.0` scale with literal source-quote verification against the submitted context.
- **Cost & Autopilot Safety:** `BudgetGuard`, `RateLimiter`, `StreamingCircuitBreaker`, `StateMachine`, and `AutopilotWorker` enforce daily limits and halt safely (`AUTO_HALTED`) on repeated failure.

---

## 4. Desktop Bridge, Web Server & Rust Native Worker

### Desktop Studio (`escritorio/src-tauri/`)
- Rust Tauri 2 host spawns the Python bridge (`herramientas/desktop/bridge.py`) per operation over stdio JSON and exits on completion.
- Zero Electron, zero background Node server, and zero API keys passed to React.
- Lazy imports in `bridge.py` keep cold startup at ~`0.33 s` / `27 MiB` RSS on Linux.

### Web & Mobile PWA (`escritorio/scripts/web.cjs`, `web-accounts.cjs`)
- Single Node 22+ HTTP server binding `127.0.0.1` (intended for local use or behind an HTTPS reverse proxy).
- Stores accounts (`scrypt`), sessions, and monthly metered OpenAI counters in `accounts.sqlite`, and isolates each user's works under `workspaces/<account-id>/`.
- Shares the same React 19 UI components (`App.tsx`, `WorkOutline.tsx`, `Characters.tsx`, `EditorialReview.tsx`) and Python engine bridge as the desktop app.

### Rust Native Worker (`herramientas/native/src/main.rs`)
- Stateless CLI binary invoked via JSON on stdin; returns structured JSON on stdout.
- Supports three operations: `hash_files` (parallel SHA-256 via `rayon`), `master_audio` (FFmpeg LUFS/true-peak mastering), and `render_video` (FFmpeg MP4 rendering).
- Enforces thread caps (`MORGENSTERN_MEDIA_THREADS`, `MORGENSTERN_HASH_CONCURRENCY`), timeouts (`MORGENSTERN_MEDIA_TIMEOUT_SECONDS`), and atomic temp-file publication.
- When `morgenstern-native` is not built, the Python CLI falls back to its pure-Python implementation; if a configured native binary fails, the error propagates rather than failing silently.
