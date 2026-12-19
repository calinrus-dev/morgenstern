# Morgenstern · Desktop & Web Studio

React 19 + TypeScript + Tauri 2 desktop client and multi-account Node web server sharing the Python editorial engine (`../herramientas/`) and Rust native media/hash worker (`../herramientas/native/`).

Full operational documentation lives in [`../docs/DESKTOP_AND_WEB.md`](../docs/DESKTOP_AND_WEB.md).

## Quick Commands

```bash
npm ci
npm run desktop:dev             # Launch Tauri 2 native window + Rust sidecar
npm run dev                     # Frontend-only dev server on 127.0.0.1:1477
npm run desktop:build           # Native installer (deb/rpm/AppImage or NSIS)
npm run desktop:build:portable  # Optional bundle embedding Python via PyInstaller
npm run native:build            # Compile Rust worker into ../bin/ and Tauri sidecar
npm run build && npm run web:local  # Personal multi-account web server (127.0.0.1:1478)
```

## Verification

```bash
npm test
npm run check
cargo fmt --manifest-path src-tauri/Cargo.toml --check
cargo clippy --manifest-path src-tauri/Cargo.toml --all-targets -- -D warnings
cargo test --manifest-path src-tauri/Cargo.toml
cargo test --manifest-path ../herramientas/native/Cargo.toml
```

See also:
- [Multi-Account Web & Mobile Setup](WEB.md)
- [OpenAI Integration & Metered Quotas](OPENAI.md)
- [Architecture Overview](../docs/ARCHITECTURE.md)
- [Roadmap](../docs/ROADMAP.md)
