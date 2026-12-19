# Contributing to Morgenstern

## Engineering Rules

1. **Engine vs. Content Isolation:** Keep `/herramientas/` strictly reusable and content-agnostic. Never commit manuscripts, private lore, `.env` files, or anything under `/proyectos/`.
2. **Schema-Driven Paths:** Query `WorkSchema` (`herramientas/services/work_schema.py`) and pass `slugs: tuple[str, ...]` for leaf levels. Do not hardcode `arcos/capitulos` in new code.
3. **Sequential Versioning & Approval:** Generate text revisions exclusively through `herramientas/services/artifact_service.py` (`siguiente_version_texto`, `ultima_version_texto`, `versiones_texto`). Production operations must stage proposals and require explicit user approval before modifying manuscripts.
4. **No Silent Failures:** Log and propagate errors or transition pipeline tasks to explicit rejected/halted states.
5. **Focused Changes & Honest Evidence:** Keep pull requests scoped to one subsystem or bug fix. Include reproducible commands and scope caveats for any performance claim.
6. **AI Coding Agents:** Read [`AGENTS.md`](AGENTS.md) before editing.

## Required Checks

### Python Engine (`herramientas/` & `tests/`)

```bash
ruff check herramientas tests
mypy herramientas --ignore-missing-imports --python-version 3.12
pytest tests -q
```

`pytest` enforces parallel execution (`pytest-xdist`) and a minimum 75% line coverage gate (`pyproject.toml`). Verify wheel packaging includes prompt and template assets:

```bash
python -m pip wheel . --no-deps -w wheelhouse
```

### Desktop, Web Studio & Rust Cores (`escritorio/` & `herramientas/native/`)

```bash
cd escritorio
npm test
npm run check
cargo fmt --manifest-path ../herramientas/native/Cargo.toml --check
cargo clippy --manifest-path ../herramientas/native/Cargo.toml --all-targets -- -D warnings
cargo test --manifest-path ../herramientas/native/Cargo.toml
cargo fmt --manifest-path src-tauri/Cargo.toml --check
cargo clippy --manifest-path src-tauri/Cargo.toml --all-targets -- -D warnings
cargo test --manifest-path src-tauri/Cargo.toml
python -m pytest ../tests/test_native_runtime.py -q --no-cov
```

### Secret Hygiene

Before committing, review your staged diff and verify no `.env`, API keys, or personal manuscripts are included:

```bash
gitleaks git --redact --staged
```

The repository also ships `.githooks/pre-commit` to block `.env` files and common API key prefixes.

## License

Morgenstern is licensed under the **GNU Affero General Public License v3.0 only** (`AGPL-3.0-only`, see [`LICENSE`](LICENSE)). Unless explicitly stated otherwise, any contribution intentionally submitted for inclusion in Morgenstern is licensed under `AGPL-3.0-only`, without additional terms or conditions.
