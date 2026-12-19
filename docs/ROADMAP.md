# Roadmap & Known Limits

This document tracks verified milestones and open engineering work across the desktop studio, multi-account web server, and Python/Rust core.

---

## Recently Completed (v14.0 Studio & Web Consolidation)

- **Metered Web OpenAI Quota Isolation:** Decoupled web monthly SQLite quota reservations from the local CLI daily USD budget cap so valid metered web requests are not rejected prematurely.
- **Optimistic Revision Locking:** Saves verify the current head revision under file lock; attempting to overwrite a stale historical revision is rejected and routed through explicit diff comparison.
- **Resilient Browser Draft Recovery:** Local drafts are keyed by `(account, project, chapter)` and survive tab reloads or route changes, presenting side-by-side comparison when another device publishes a newer revision.
- **Collision-Safe Scaffolding & Schema-Aware EPUB:** New levels and characters reject folder/slug collisions; EPUB compilation follows full multi-level `WorkSchema` ordering (including multi-volume sagas).
- **Canonical Index & Character Appearances:** `CanonGuard` indexes both current Bricks cards and legacy character sheets with explicit aliases; character views link appearances directly to saved chapter revisions.
- **Editorial Traffic-Light Review:** Per-chapter structured review (projection 25%, progression 35%, coherence 40%, scale `0.0–5.0`) with literal source-quote verification and work-level coverage averages.

---

## Planned Milestones

### 1. Data Portability & Backup Reliability
- **Automated Backup & Restore Verification:** Scripted consistent backups of `accounts.sqlite` and `workspaces/` with clean-room restore verification before upgrades.
- **Full-Work Import/Export Manifests:** Portable archive format with schema and SHA-256 integrity manifests, pre-write collision preview, and lossless round-trip between Desktop (Tauri) and Web workspaces.
- **Legacy Slug Repair Tool:** Inventory and dry-run migration tool for older works containing invalid slug lengths or legacy `texto.md` naming.

### 2. Editorial Review Quality
- **Retrieval-Backed Review Context:** Reuse `ContextRetriever` to rank relevant lore, character sheets, and prior scenes for editorial review rather than fixed window excerpts, with paragraph-level quote links.
- **Synthetic Evaluation Harness:** Versioned benchmark suite covering all three rigor profiles (`Guided`, `Intermediate`, `Strict`), deliberate contradictions, short drafts, and repeat-run stability checks.
- **Author Goal Tracking:** Persist revision goals, per-suggestion resolved/dismissed states, and cross-revision score progression.

### 3. Mobile Offline Experience
- **IndexedDB Sync Queue:** Explicit draft states (`local`, `syncing`, `saved`, `conflict`) with automatic reconnect retries and opt-in offline chapter caching.
- **Character Timeline Synthesis:** Aggregate verified appearances into a per-character event timeline with accept/edit/dismiss proposals backed by source quotes.
- **One-Handed Mobile Ergonomics:** End-to-end validation on physical Android Chrome and iOS Safari viewports (`320–430 px`) with on-screen keyboard and intermittent connectivity.

### 4. Production Multi-User Hardening
- **Reverse-Proxy-Aware Rate Limiting:** Trusted proxy IP extraction so rate limits isolate individual clients and accounts rather than grouping traffic behind `127.0.0.1`.
- **Operational Telemetry & Retention:** Zero-AI healthcheck endpoints, disk/backup alerts, and retention pruning for temporary EPUB export directories.
- **Visible Quota & Provider Diagnostics:** Surface remaining monthly web studio quota and distinct provider billing/balance errors directly in the UI.
