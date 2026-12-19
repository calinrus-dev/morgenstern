# Security Policy

## Reporting a Vulnerability

Please report suspected security issues — including path traversal in workspace/project handlers, authentication or session bypasses in the Web Studio, origin/CSRF validation flaws, credential leaks across the desktop/web bridge, command injection in FFmpeg/subprocess wrappers, or SSRF in provider URL handling — privately via [GitHub Security Advisories](https://github.com/calinrus-dev/morgenstern/security/advisories/new) rather than opening a public issue.

Include:
- Affected component (`herramientas/`, `herramientas/native/`, `escritorio/src-tauri/`, or `escritorio/scripts/web.cjs`)
- Minimal reproduction steps, request payload, or CLI command
- Expected vs. observed behavior

## Security Architecture & Boundaries

- **Credential Isolation:** LLM API keys live in environment variables or the local `.env` file (excluded by `.gitignore` and `.githooks/pre-commit`). Keys are read only inside the backend engine when executing an explicit request and are never exposed to React state or browser storage.
- **Desktop Sandbox (Tauri 2):** `escritorio/src-tauri/tauri.conf.json` enforces a strict Content Security Policy (`default-src 'self'; object-src 'none'; base-uri 'none'`). The installed desktop app runs no embedded HTTP server and no resident Node process.
- **Web Studio Authentication & Isolation (`escritorio/scripts/web.cjs`):**
  - Passwords are stored as `scrypt` verifiers in `accounts.sqlite` inside an external data directory (`MORGENSTERN_WEB_DATA`) outside the repository.
  - Session cookies are `HttpOnly` and marked `Secure` under HTTPS.
  - Every mutating request validates the exact `Origin` header against `MORGENSTERN_WEB_ORIGIN` and verifies the active account header (`X-Morgenstern-Account`).
  - Each account's manuscripts live in an isolated workspace directory; revision locking prevents stale concurrent writes from overwriting newer revisions.
  - Optional OpenAI usage reserves monthly global and per-account quota slots atomically in SQLite before calling the provider, with `store=false` on the Responses API.
- **Native Worker & Subprocesses (`herramientas/native/`):** Receives structured JSON over stdin, enforces bounded concurrency and explicit execution timeouts, avoids shell interpolation, and publishes outputs atomically via temporary files.
- **Private Network / SSRF Validation:** `herramientas/utils/validation.py` validates slugs, canonical paths, and private/loopback URL boundaries before accessing external endpoints.

## Deployment Notes

When hosting the Web Studio for multiple accounts:
1. Keep `MORGENSTERN_WEB_DATA` outside the repository with owner-only filesystem permissions.
2. Bind the Node server to `127.0.0.1` behind an HTTPS reverse proxy, set `MORGENSTERN_WEB_ORIGIN` to the exact public origin, and preserve the `Host` header.
3. Configure per-client rate limiting at the reverse proxy layer (see [`docs/ROADMAP.md`](docs/ROADMAP.md) for tracked multi-user hardening items).
4. Use a project-scoped API key with explicit spending caps on the provider dashboard.
