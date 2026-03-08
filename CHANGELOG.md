# CHANGELOG

Track what changed, why, and any gotchas for future sessions.

## 2026-03-09 — Task R-1: Extract Shared Utilities (DONE)
- Added `get_block_tree(conn, page_id)` to database.py — public function returning full block tree with `id`, `content`, `indent`, `order`, `children`. Replaces 3 duplicate block-fetching implementations.
- Added `delete_page_parsed_data(conn, page_id)` to database.py — encapsulates 3-table cleanup (blocks, tags, metadata). Replaces raw SQL in pages.py.
- Updated callers: `rebuild_page_content()` uses `get_block_tree()`, routes_pages.py uses `_block_tree_to_response()` wrapper, routes_blocks.py uses `_get_block_children()` from database.py
- Deduplicated `_page_response()` — routes_query.py now imports from routes_pages.py instead of defining its own copy
- Consolidated test fixtures: conftest.py `db` fixture now uses `init_db(":memory:")` instead of stub, test_database.py removed duplicate fixture
- Added Claude Code hooks: PreToolUse hook blocks src/tests/ edits unless design docs were read first
- Added Phase 0 (design-first) to CLAUDE.md Autonomous TDD Cycle
- 173 tests passing, lint clean

---

## 2026-03-08 — Task P3-10: Styling + Polish (DONE)
- Consolidated all inline `<style>` blocks into a single `index.css` stylesheet
- Eliminated duplicate CSS rules (`.wiki-link`, `.backlink-tag`, etc. defined once)
- Added CSS custom properties: `--transition-fast`, `--transition-normal`, `--radius-sm`, `--danger`, `--shadow-lg`
- Sidebar animates open/close with CSS transitions (slide + fade) instead of instant unmount
- Loading states pulse with subtle animation
- Tightened typography: smaller topbar (48px), consistent 26px page titles, tighter letter-spacing
- Responsive: sidebar auto-collapses on screens < 768px
- Backlink cards gain hover shadow
- All transitions use CSS variables for consistency
- Phase 3 complete

---

## 2026-03-08 — Tasks P3-1 to P3-9: React Frontend (DONE)
- **P3-1:** Vite + React + TypeScript scaffold, CSS design tokens, Vite proxy to backend
- **P3-2:** App shell with TopBar (search bar), collapsible Sidebar (nav, favourites, recent), react-router-dom routing
- **P3-3:** BlockNote editor integration with auto-save — converts API blocks to BlockNote format, debounced onChange (500ms), creates/updates blocks via API
- **P3-4:** PageView with metadata, BlockEditor, backlinks panel (clickable `[[links]]` and `#tags`), bookmark toggle
- **P3-5:** JournalFeed with infinite scroll (IntersectionObserver), "New daily note" button, DailyNoteCard previews
- **P3-6:** Sidebar sections — Journal/Browse nav, Favourites (bookmarks), Recent pages, auto-refresh on route change
- **P3-7:** TopBar search with debounced query, dropdown results, keyboard navigation (up/down/enter/escape)
- **P3-8:** BrowsePage — searchable list of pages + tags with ref counts and last ref date
- **P3-9:** `[[link]]` autocomplete overlay — listens for `[[` in contenteditable, fetches suggestions, keyboard nav, inserts `[[title]]` on selection; `#tag` click navigation
- Frontend builds clean (`make frontend-build`), all 157 backend tests passing
- P3-10 (Styling + Polish) deferred until UI design iteration

---

## 2026-03-08 — Task P2-12: Consistency Audit (DONE)
- 18 contracts checked against implementation
- 15 contracts PASS, 3 flagged and resolved:
  1. Multi-step writes in pages.py (pre-existing Phase 1 issue, not introduced in Phase 2 — noted for future fix)
  2. DELETE endpoints return 204 No Content — clarified contract to exclude DELETE (no resource to return)
  3. Shared DB connection — documented as accepted trade-off for single-user local app with WAL mode
- All stable interface signatures verified: `create_block`, `update_block_content`, `rebuild_page_content`, `parse_page`, `init_db`, `get_backlinks`, `search`
- All Phase 2 block CRUD contracts hold: rebuild_page_content called after every mutation, links re-extracted, sibling orders maintained
- API routes never import parser.py directly — confirmed
- Updated CONTRACTS.md with clarified API contracts
- Phase 2 backend complete

---

## 2026-03-08 — Task P2-11: API Integration Tests (DONE)
- 5 multi-step workflow tests: create+edit blocks, backlink updates, daily notes pagination, auto-save flow, browse reflects block edits
- 157 tests passing, lint clean

---

## 2026-03-08 — Tasks P2-7 to P2-10: FastAPI App + All API Endpoints (DONE)
- **P2-7:** FastAPI app with CORS, lifespan (init_db + backup), health check endpoint
- **P2-8:** Page CRUD endpoints: create, get (with blocks + backlinks), delete, bookmark toggle, list bookmarks
- **P2-9:** Block mutation endpoints: create, update content, move (reparent/reorder), delete
- **P2-10:** Query endpoints: daily notes (paginated), create daily note, search, browse, recent, autocomplete
- Pydantic models for all request/response types
- Dependency injection via `get_db()` from app state
- Test fixture creates isolated test app (no lifespan) with `check_same_thread=False` for cross-thread safety
- 17 new API tests covering all endpoints
- 152 tests passing, lint clean

---

## 2026-03-08 — Tasks P2-4, P2-5, P2-6: Recent Pages, Browse, Autocomplete, Daily Notes (DONE)
- **P2-4:** Added `last_viewed_at` column to pages schema, `record_page_view()`, `get_recent_pages()`, migration for existing DBs
- **P2-5:** Implemented `get_browse_list()` — pages + tags with reference counts and last ref date, optional text filter
- **P2-6:** Implemented `autocomplete_pages()` (prefix match with limit), `get_daily_notes()` (paginated, sorted by date, before cursor)
- Daily notes sorted by parsed date (not created_at) for correct chronological order
- 14 new tests: 4 recent pages, 4 browse query, 3 autocomplete, 3 daily notes
- 133 tests passing, lint clean

---

## 2026-03-08 — Task P2-3: Database — Block-Level CRUD (DONE)
- Implemented `create_block`, `update_block_content`, `move_block`, `delete_block`, `rebuild_page_content`
- `create_block` shifts sibling orders, extracts links via `extract_references`, rebuilds page content
- `update_block_content` re-extracts links (delete old, insert new), rebuilds page content
- `move_block` closes gap at old position, opens gap at new position, updates indent recursively
- `delete_block` cascades to children via CASCADE, closes sibling order gap
- `rebuild_page_content` renders block tree to markdown, updates `pages.content` (FTS syncs via trigger)
- 11 new tests: create/shift/links/parent, update content, move indent/reorder, delete cascade/gap, rebuild content/FTS
- 119 tests passing, lint clean

---

## 2026-03-08 — Task P2-2: Dependencies + Project Structure (DONE)
- Added `fastapi`, `uvicorn[standard]` to pyproject.toml dependencies
- Added `httpx` to dev dependencies
- Created `src/api/` package: `__init__.py`, `app.py`, `deps.py`, `models.py`, `routes_pages.py`, `routes_blocks.py`, `routes_query.py`
- Added `serve` target to Makefile (`uvicorn src.api.app:app --reload --port 8000`)
- Updated `.gitignore`: added `node_modules/`, `frontend/dist/`
- 108 tests still passing, lint clean

---

## 2026-03-08 — Phase 2 + Phase 3 Planning Complete
- UI spec finalized: journal feed (infinite scroll, editable daily notes), page view (BlockNote editor + backlinks), sidebar (favourites, recent, browse), search, browse page
- Architecture decision: blocks become source of truth, pages.content is derived/cached, block-level API for auto-save
- Tech stack chosen: FastAPI + React + BlockNote + Vite
- 22 tasks defined: 12 backend (P2-1 to P2-12), 10 frontend (P3-1 to P3-10)
- Design docs updated: HLD (new requirements F13-F17, architecture, phasing), LLD (block CRUD, API schemas, Pydantic models, test plan), CONTRACTS.md (6 new contracts), CLAUDE.md (new decisions, project structure, stable interfaces)
- Key design change: `pages.content` shifts from source of truth to derived field rebuilt from blocks

---

## 2026-03-08 — Tags as Links (block-level tag aggregation)
- Added extract_references() that combines [[links]] and #tags into a single list
- Block.links now includes tags (e.g., #Akvo → link to "Akvo")
- get_backlinks() now works for both [[links]] and #tags with zero schema changes
- Re-imported: 1259 links (up from 732, +527 from tags)
- Verified: get_backlinks("Akvo") returns 52 results, get_backlinks("books") returns 60
- 108 tests passing (7 new: extract_references tests + block-level tag tests)
- Updated CONTRACTS.md with extract_references contract
- Design decision: tags and links are the same concept in this codebase

---

## 2026-03-08 — Task 11.5: Final Consistency Audit (DONE)
- All contracts verified against final implementation — no violations
- LLD schema matches database.py exactly
- All 5 stable interface signatures match
- Real data import roundtrip validated (276/276, zero errors)
- No design decision changes needed
- Phase 1 complete

---

## 2026-03-08 — Task 11: Real Data Import & Cleanup (DONE)
- Imported 276 pages (529 empty skipped) into data/joyroam.db
- DB stats: 5217 blocks, 732 links, 472 tags, 292 metadata entries
- Roundtrip validation PASSED: all 276 pages match source, blocks > 0, content byte-identical, links present
- Spot-checked: RTMIS backlinks (15 results with block-level children), FTS search (24 agriculture results, 88 Readwise results)
- Top backlinked pages: July 3rd 2023 (44), Journal (29), marginal revolution -DE (25)
- No bugs found — no regression tests needed

---

## 2026-03-08 — Task 10: Integration Tests (DONE)
- 6 cross-module workflow tests: create-update-query, delete preserves backlinks, link removal from backlinks, nonexistent page links, bookmarks, full page view
- Total: 101 tests passing

---

## 2026-03-08 — Task 9: Import Script (DONE)
- Implemented import_roam() function and CLI in scripts/import_roam.py
- Skips empty files, returns stats dict (pages, skipped, links, tags)
- 6 tests: content import, empty skip, link integrity, stats, special characters, idempotency
- Total: 95 tests passing

---

## 2026-03-08 — Task 8: Page Service (DONE)
- Implemented create_page, update_page, delete_page, get_page_with_backlinks
- pages.py is the only module combining parser + database (per contract)
- 12 tests: content storage, link/tag/metadata extraction, FTS, block creation, revision, reparse on update, full cleanup, backlink integration
- Total: 89 tests passing

---

## 2026-03-08 — Task 7: Backup Module (DONE)
- Implemented backup_db, cleanup_old_backups, backup_on_startup
- 4 tests: file creation, valid DB check, cleanup keeps N, startup integration
- Total: 77 tests passing

---

## 2026-03-08 — Task 6: Database — Tags, Metadata & Full-Text Search (DONE)
- Implemented insert_tags, get_pages_by_tag, insert_metadata, get_metadata, search
- 9 new tests: tag CRUD, duplicate tag handling, metadata insert/get, FTS search by content/title, no results, sync on update
- Total: 73 tests passing

---

## 2026-03-08 — Task 5: Database — Blocks, Links & Backlink Queries (DONE)
- Implemented insert_blocks() with recursive child insertion and link extraction
- Implemented get_backlinks() with child subtree fetching
- 8 new tests: block storage, link population, cascade delete, backlink correctness, children inclusion, multi-source, exclusion, nonexistent target
- Total: 64 tests passing

---

## 2026-03-08 — Task 4: Database — Schema & Page CRUD (DONE)
- Implemented init_db() with schema, FTS table, triggers, WAL mode, integrity check
- Implemented insert_page, get_page, update_page, delete_page, toggle_bookmark, get_bookmarked_pages
- 15 tests: schema/WAL/FK, CRUD, revisions, bookmarks, FTS triggers (insert/update/delete)
- Total: 56 tests passing

---

## 2026-03-08 — Task 3.5: Consistency Audit (DONE)
- All 10 parser contracts verified against implementation — no violations
- LLD signatures and dataclasses match code
- Task 2.5 findings (4-space multiples, no duplicates) confirmed in docs
- No undocumented decisions found

---

## 2026-03-08 — Task 3: Parser — Block Tree Parsing (DONE)
- Implemented parse_blocks() with relative indent detection via stack
- Implemented parse_page() combining blocks, tags, metadata extraction
- 14 new tests: flat/nested/deep nesting, links in blocks, non-bullet continuation, sibling/child ordering, empty bullets, real daily note content, ParsedPage integration
- Total: 41 tests passing

---

## 2026-03-08 — Task 2.5: Real Data Exploration (DONE)
- Ran extraction against all 805 files (529 empty, 276 with content)
- Key findings:
  - No duplicate titles (exact or case-insensitive) — no collision handling needed
  - Indentation is strictly 4-space multiples (4/8/12/16/20/24) — simpler than expected
  - Only 2 files with empty [[]] links, 17 with non-bullet lines
  - 85 Readwise files with Author/Category/Full Title/URL metadata
  - Speaker 0:/Speaker 1: lines are podcast transcripts (single colon) — correctly excluded by :: rule
  - 2 files use Author: (single colon) — acceptable data loss per design decision
- No contract or LLD changes needed — all assumptions hold
- Keeping relative indent detection despite 4-space regularity (more robust)

---

## 2026-03-08 — Task 2: Parser — Link & Tag Extraction (DONE)
- Implemented extract_links(), extract_tags(), extract_metadata(), is_daily_note()
- 26 tests covering: single/multiple links, empty link filtering, DONE/TODO exclusion, deduplication, header hash exclusion, URL fragment exclusion, double-colon-only metadata, daily note pattern matching
- Block and ParsedPage dataclass stubs included for Task 3

---

## 2026-03-08 — Task 1: Project Scaffolding (DONE)
- Created directory structure: src/, tests/, scripts/, data/, backups/
- Created pyproject.toml (pytest, ruff as dev deps, python >=3.11)
- Created Makefile (test, lint, format, import, check, dev targets)
- Created .gitignore (db, backups, mds, data, xlsx, zip, ipynb, DS_Store)
- Created src/__init__.py, src/config.py (paths and settings)
- Created tests/conftest.py (db fixture stub, sample_content fixture)
- Added smoke test (test_smoke.py) for import verification
- Verified: `make check` passes (lint clean, 1 test green)

---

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
