# Web & Mobile Studio

The multi-account web server exposes the same React 19 writing studio, revision locking, character tracking, editorial review, and EPUB export over HTTP/HTTPS for desktop and mobile browsers (installable as a PWA).

For complete deployment and desktop documentation, see [`../docs/DESKTOP_AND_WEB.md`](../docs/DESKTOP_AND_WEB.md).

## Personal Local Run

```bash
npm ci
npm run build
npm run web:local
```

Open `http://127.0.0.1:1478` and create the first account (email + password >=12 characters). Subsequent sign-ups require an invite code. Data is stored under `$XDG_DATA_HOME/morgenstern-web` (Linux) or `%LOCALAPPDATA%/morgenstern-web` (Windows), overridable via `MORGENSTERN_WEB_DATA`.

## Shared Invite-Gated Server

```bash
export MORGENSTERN_WEB_DATA="${XDG_DATA_HOME:-$HOME/.local/share}/morgenstern-web"
read -rs -p "Registration invite code: " MORGENSTERN_WEB_INVITE && echo
export MORGENSTERN_WEB_INVITE
export MORGENSTERN_WEB_ORIGIN="https://studio.example.org"
npm run web:serve
```

- Place behind an HTTPS reverse proxy forwarding to `127.0.0.1:${MORGENSTERN_WEB_PORT:-1478}`, preserving `Host` and permitting `2 MB` request bodies.
- The backend verifies `Origin` and `X-Morgenstern-Account` on mutating endpoints and sets `HttpOnly` + `Secure` cookies over HTTPS.
- See [OpenAI Integration](OPENAI.md) for optional metered AI quotas and [`../docs/ROADMAP.md`](../docs/ROADMAP.md) for tracked multi-user hardening items.
