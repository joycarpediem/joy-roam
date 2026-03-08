# CHANGELOG

Track what changed, why, and any gotchas for future sessions.

## 2026-03-08 — Critical Review Decisions Applied

Applied 12 decisions from critical review of the requirement review methodology:

1. **Single source of truth** — CONTRACTS.md is sole authority on module behavior. CLAUDE.md decisions 9-15 now reference CONTRACTS.md instead of restating rules. LLD edge cases section defers to CONTRACTS.md on conflicts.
2. **Parser data exploration** — Added Task 2.5 (run extraction functions against all `mds/` files before building block tree parser). Task 3 now depends on 2.5.
3. **FTS via SQLite triggers** — `pages_fts` sync moved from application code (`sync_fts()`) to SQLite triggers (INSERT/UPDATE/DELETE). Added contract in CONTRACTS.md. Removed `sync_fts` from LLD pseudo code (sections 2.3, 2.4, 2.6). Updated Task 4 (create triggers in init_db), Task 6 (trigger fires automatically).
4. **Consistency audit timing** — First audit moved from Task 4.5 to Task 3.5 (after parser tasks, before DB). Verifies real data exploration findings are reflected in docs.
5. **`rebuild_blocks()` utility** — Added Task P2-X in Phase 2 for re-parsing `pages.content` to reconstruct blocks (recovery/maintenance).

Decisions requiring no doc changes: requirement review threshold (keep as-is), transaction granularity (single transaction for import), Block.content data contract (tests define behavior), IN_PROGRESS recovery (existing rules cover it), parallel agent section (keep in agentic-dev-practices.md), `make check` speed (deferred), automated parser smoke test (skipped — Task 2.5 handles discovery).

---

## 2026-03-08 — Requirement Review & Doc Updates

Performed senior-dev requirement review of the design. 9 issues identified and resolved:

1. **Non-bullet lines** → concatenate with previous bullet (continuation text)
2. **`{{[[DONE]]}}`/`{{[[TODO]]}}`** → keep as-is in block text, do NOT extract as links
3. **529 empty placeholder pages** → skip during import; `links.target_title` handles missing pages
4. **Single-colon metadata (`Author:`)** → match `::` only; accept misses from single-colon files
5. **Empty `[[]]` links** → filter out silently during extraction
6. **Duplicate metadata blocks** → overwrite (dict[str, str]); duplication is a Readwise artifact
7. **Page revision storage** → full snapshots; storage is a non-issue at this scale
8. **Dual storage (pages.content + blocks)** → keep both; content = safety net, blocks = structured queries
9. **Indentation parsing** → relative change detection, not divide-by-4; handles variable spacing

Documentation updates across all files:
- CLAUDE.md: added decisions 9-15, autonomous TDD cycle, consistency audit protocol, design decision change protocol, requirement review rule
- CONTRACTS.md: added 5 new parser contracts (empty links, TODO/DONE, non-bullet lines, relative indent, metadata `::`)
- LLD: updated parser pseudo code (relative indent, non-bullet concat, link filtering), import (skip empty), edge cases
- HLD: added empty pages to "not in scope"
- tasks.md: updated Tasks 2, 3, 9 with new tests; added audit tasks 4.5, 8.5, 11.5
- agentic-dev-practices.md: added requirement review protocol, autonomous TDD loop, parallel agents guidance

---

## 2026-03-08 — Project Setup & Design
- Created design docs: `docs/design/hld.md` (requirements, architecture) and `docs/design/lld.md` (schema, pseudo code, test plan)
- Created task breakdown: `docs/tasks.md` (10 tasks, Phase 1)
- Created `CONTRACTS.md` for module invariants
- Key decisions made:
  - Block-level storage for backlink aggregation (not page-level)
  - Dropped `is_daily_note` column (detect from title pattern)
  - Dropped `is_highlight_page` (Readwise artifact, not useful)
  - Added `bookmarked` flag on pages for user-set quick access
  - SQLite is sole source of truth, markdown import is one-time
