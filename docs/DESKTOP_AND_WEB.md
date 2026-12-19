# Desktop & Web Studio Guide

Morgenstern shares one React 19 + TypeScript editorial UI and Python backend across two client modes:

1. **Desktop Studio (Tauri 2):** Native Linux and Windows desktop app connected directly to your local factory via Tauri IPC (no Electron, no resident Node server).
2. **Multi-Account Web & Mobile PWA:** Self-hosted Node 22+ server with per-account SQLite authentication, isolated workspaces, local draft recovery, and installable mobile PWA support.

---

## 1. Desktop Studio (Tauri 2)

### Prerequisites
- Python 3.11+ engine installed in the repository root (`pip install -e ".[dev]"`)
- Node `>=22.12` and stable Rust (`rust-version = 1.77.2`)
- `ffmpeg` and `ffprobe` on `PATH` for audio/video pipelines
- **Linux (Debian/Ubuntu):** `sudo apt install libwebkit2gtk-4.1-dev libgtk-3-dev librsvg2-dev patchelf`
- **Windows:** Visual Studio C++ Build Tools (MSVC) and WebView2

### Development

```bash
cd escritorio
npm ci
npm run desktop:dev
```

`desktop:dev` compiles the Rust native worker (`morgenstern-native`) and starts the Vite dev server (`http://127.0.0.1:1477`) inside Tauri. For UI-only iteration in a browser, run `npm run dev` (localhost-only, origin-validated).

To point the desktop app at a separate factory directory or virtual environment, set `MORGENSTERN_ROOT` and `MORGENSTERN_PYTHON` before launching, or connect it from **Settings -> Connect Factory** inside the installed app.

### Packaging & Distribution

```bash
cd escritorio
npm run desktop:build
```

- **Linux:** Produces `.deb`, `.rpm`, and `.AppImage` bundles.
- **Windows:** Produces an NSIS installer.
- **Default bundle:** Ships the native Tauri UI and `morgenstern-native` sidecar; connects to an existing Python environment and uses the system WebView.
- **Portable bundle (optional):** `npm run desktop:build:portable` packages the Python engine with PyInstaller (`pip install -e ".[desktop]"` from repo root). Excludes FFmpeg and optional TTS/embedding weights.

### Rust Native Worker Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `MORGENSTERN_NATIVE_BIN` | auto-detected | Explicit path to `morgenstern-native` binary |
| `MORGENSTERN_MEDIA_THREADS` | `2` (`1–16`) | Bounded FFmpeg worker threads |
| `MORGENSTERN_MEDIA_TIMEOUT_SECONDS` | `900` | Subprocess timeout for audio/video jobs |
| `MORGENSTERN_HASH_CONCURRENCY` | `2` (`1–16`) | Rayon thread pool size for batch SHA-256 |

---

## 2. Multi-Account Web & Mobile Studio

### Personal Local Startup

```bash
cd escritorio
npm ci
npm run build
npm run web:local
```

Open `http://127.0.0.1:1478` and create the initial account (email + password of at least 12 characters). Subsequent registrations require an operator invite code.

Default personal data directory (`MORGENSTERN_WEB_DATA`):
- Linux: `${XDG_DATA_HOME:-~/.local/share}/morgenstern-web`
- Windows: `%LOCALAPPDATA%/morgenstern-web`

### Shared Invite-Gated Server

Set environment variables through your service manager (example in Bash):

```bash
export MORGENSTERN_WEB_DATA="${XDG_DATA_HOME:-$HOME/.local/share}/morgenstern-web"
read -rs -p "Registration invite code: " MORGENSTERN_WEB_INVITE && echo
export MORGENSTERN_WEB_INVITE
export MORGENSTERN_WEB_ORIGIN="https://studio.example.org"
npm run web:serve
```

- Keep `MORGENSTERN_WEB_DATA` absolute, external to the git checkout, and restricted to the service user. It stores `accounts.sqlite` (scrypt verifiers, sessions, quota counters) and `workspaces/<account-id>/`.
- Bind behind an HTTPS reverse proxy forwarding to `127.0.0.1:${MORGENSTERN_WEB_PORT:-1478}`, preserving the public `Host` header and allowing request bodies up to `2 MB`.
- Stop the server before taking a filesystem backup of `MORGENSTERN_WEB_DATA` to guarantee SQLite + workspace consistency.

### Testing on Android Over USB

With USB debugging enabled on an Android device and `npm run web:local` running:

```bash
adb reverse --no-rebind tcp:1478 tcp:1478
```

Open `http://127.0.0.1:1478` in Android Chrome, sign in, and optionally install the PWA from the browser menu. Remove forwarding afterwards with `adb reverse --remove tcp:1478`.

---

## 3. OpenAI Integration & Metered Quotas

### Desktop Mode
1. Create a project-scoped API key in your OpenAI organization and set `OPENAI_API_KEY` in the engine environment or `.env`.
2. In Desktop **Settings**, select OpenAI (`https://api.openai.com/v1`) and pick a model (default `gpt-6.1-terra`; alternatives include `gpt-5.4-mini` and `gpt-4.1-mini`).
3. Requests use the OpenAI Responses API with `store=false`. Keys are detected locally and never forwarded to React.

### Web Server Metered Mode
In personal mode (`web:local`), if `OPENAI_API_KEY` is present, defaults allow `30` global monthly requests and `10` per account. In shared mode (`web:serve`), set all three explicitly:

| Variable | Purpose |
| --- | --- |
| `OPENAI_API_KEY` | Operator API key passed only to the Python engine during an explicit AI call |
| `MORGENSTERN_WEB_CHAT_MONTHLY_REQUESTS` | Positive integer global cap per UTC month (set `0` to disable) |
| `MORGENSTERN_WEB_CHAT_ACCOUNT_MONTHLY_REQUESTS` | Positive integer per-account cap per UTC month |

- Quota slots are reserved atomically in SQLite before contacting the provider (timeouts/errors still count because the provider may have received the call) and reset each UTC month.
- **Editorial traffic-light review** evaluates saved chapters (`>=60` words) with `Guided`, `Intermediate`, or `Strict` profiles using structured Responses output (`store=false`, max 1,800 output tokens), sharing the chat quota. Reading cached scores or work averages consumes zero quota.
- **EPUB download** (`POST /api/epub`) works even when the AI assistant is disabled.
