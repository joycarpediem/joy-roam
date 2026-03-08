# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Repo Is

Joy-Roam: a lightweight, local linked journal built on SQLite. Replaces Roam Research for personal use. Imported ~805 markdown files from Roam (276 with content, 529 empty placeholders) as a one-time seed. SQLite is the primary data store going forward.

## Session Start Protocol — DO THIS FIRST

Before writing any code in a new session:
1. Read `docs/tasks.md` — find the current task (first TODO whose dependencies are DONE)
2. Read `CHANGELOG.md` — understand what changed recently, what's fragile
3. Read `CONTRACTS.md` — know the invariants for modules you'll touch
4. Read the relevant design doc (`docs/design/lld.md`) for the current task's module
5. Run `make check` — verify everything is green before making changes
6. Only then start the TDD cycle for the current task

**If `make check` fails at step 5:** Do NOT start new work. Fix the failing tests first. Read the test to understand what it expects, read the code it tests, and fix the root cause. Do not delete or weaken a test to make it pass.

**If a task is IN_PROGRESS:** A previous session started it. Read the relevant test and source files to understand what was done. Run the tests for that module. Continue from where it left off — do not restart the task.

## Essential Files

1. **`docs/tasks.md`** — Task list with statuses. Check before starting. Update status (TODO/IN_PROGRESS/DONE) as you go. Follow dependencies.
2. **`CONTRACTS.md`** — Module invariants. **Never violate these.** Update when adding new contracts.
3. **`CHANGELOG.md`** — What changed recently and why. Update after completing each task.
4. **`docs/design/hld.md`** — Requirements, architecture, data safety, phasing.
5. **`docs/design/lld.md`** — SQLite schema, module pseudo code, test plan.
6. **`docs/agentic-dev-practices.md`** — General agentic development guide (project-agnostic).

## Key Design Decisions

1. **SQLite is the source of truth** — not markdown files. Import from `mds/` is one-time.
2. **Block-level storage** — each bullet is a row in `blocks` table with parent-child references. This enables backlink aggregation at the block level (not page level), so querying backlinks for `[[Python]]` returns only the relevant bullet and its children, not the entire source page.
3. **No `is_daily_note` column** — daily notes are detected dynamically from title pattern (e.g., "November 1st, 2021").
4. **No `is_highlight_page` column** — was a Readwise artifact, not useful.
5. **`bookmarked` flag on pages** — user-set flag for quick access to key topics.
6. **Page revisions** — every update saves old content to `page_revisions` before overwriting.
7. **Runtime dependencies** — Phase 1: stdlib only. Phase 2+: `fastapi`, `uvicorn`. Dev deps: pytest, ruff, httpx.
8. **Data never in git** — DB, backups, `mds/`, xlsx, zip files are all gitignored.
9-15. **Parser & import behavior rules** (non-bullet concat, TODO/DONE handling, empty link filtering, relative indent, metadata `::` only, empty page skip, dual storage) — see `CONTRACTS.md` for authoritative details.
16. **Blocks are the source of truth** (Phase 2+) — `pages.content` is a derived/cached field rebuilt from blocks by `rebuild_page_content()`. The block editor sends granular block operations, not full page content.
17. **Auto-save via block-level API** — every block mutation (create, edit, move, delete) persists immediately. No explicit save button. `rebuild_page_content()` keeps FTS in sync after each mutation.

## Architecture

```
Phase 1 (import):  mds/ → parser.py → pages.py → database.py → SQLite DB
Phase 2+ (app):    React Frontend → FastAPI API → database.py → SQLite DB
                                                                  ├── blocks (source of truth)
                                                                  ├── pages (content derived from blocks)
                                                                  ├── links (block → target page title)
                                                                  ├── tags, metadata
                                                                  ├── page_revisions
                                                                  └── pages_fts (full-text search)
```

## Project Structure

```
src/
├── config.py       — paths, settings
├── parser.py       — roam markdown → ParsedPage (no DB access)
├── database.py     — sqlite schema, CRUD, queries (incl. block-level CRUD)
├── pages.py        — high-level page service (parser + database combined, import path)
├── backup.py       — db backup + cleanup
└── api/
    ├── __init__.py
    ├── app.py          — FastAPI app, CORS, lifespan
    ├── deps.py         — dependency injection (db connection)
    ├── models.py       — Pydantic request/response models
    ├── routes_pages.py — page + bookmark endpoints
    ├── routes_blocks.py — block CRUD endpoints
    └── routes_query.py — search, browse, daily notes, recent, autocomplete
frontend/               — React + Vite app (Phase 3)
scripts/
└── import_roam.py  — one-time import CLI
tests/
├── conftest.py     — shared fixtures (in-memory DB, sample data)
├── test_parser.py
├── test_database.py
├── test_pages.py
├── test_import.py
├── test_api.py         — API endpoint tests (Phase 2)
├── test_api_integration.py — API workflow tests (Phase 2)
└── test_refactor.py    — Refactoring tests (shared utilities, fixture consolidation)
```

## Development Workflow

- **TDD** — write tests first, then implement. Red → Green → Refactor.
- **Build order follows dependency layers:**
  1. `parser.py` (no dependencies)
  2. `database.py` (no app dependencies)
  3. `pages.py` (depends on parser + database)
  4. `import_roam.py` (depends on all three)
- **Always run `make test` before moving to the next module.**
- **Always run `make lint` before committing.**

## Autonomous TDD Cycle

When working on a task from docs/tasks.md, run this cycle WITHOUT asking for permission at each step:

**Phase 0 — Design first (BEFORE any code):**
0a. Add the task to `docs/tasks.md` with scope and test plan (if not already there)
0b. Update `docs/design/lld.md` with new functions, signatures, pseudo code
0c. Update `CONTRACTS.md` with any new invariants
0d. Update `docs/design/hld.md` if architecture or phasing changes
0e. Update `CLAUDE.md` if new stable interfaces, decisions, or project structure changes

**Phase 1 — TDD cycle (only after Phase 0 is complete):**
1. Read the task scope and relevant tests/contracts
2. Write tests for the current task (RED)
3. Run `make test` — confirm tests fail for the right reason
4. Write minimal implementation (GREEN)
5. Run `make test` — if tests fail, read the error, fix the code, re-run
6. Repeat step 5 until all tests pass (max 10 iterations on the same failure)
7. Refactor if needed while keeping tests green
8. Run `make check` (lint + all tests including integration)
9. If lint fails, fix and re-run
10. Update docs/tasks.md status and CHANGELOG.md

## Environment

- Always use `make test`, `make lint`, `make check` — never invoke pytest or ruff directly
- The project uses conda/system Python; do not hunt for venv paths

**STOP and ask the user if:**
- You've hit 10 failed iterations on the same test
- You need to change a stable interface signature
- You need to violate a contract in CONTRACTS.md
- You need to change the database schema
- A test failure suggests a design problem (not a code bug)
- The task scope is ambiguous or seems wrong

**Do NOT stop for:**
- Normal test failures during red-green cycle
- Lint errors you can fix
- Import errors from modules you need to create (that's expected in TDD)

## Commands

```bash
make test      # pytest tests/ (unit tests only)
make lint      # ruff check src/ tests/
make format    # ruff format src/ tests/
make import    # python scripts/import_roam.py --source mds/
make check     # lint + test + integration tests — RUN BEFORE EVERY COMMIT
make dev       # test + lint
make serve     # uvicorn src.api.app:app --reload --port 8000 (Phase 2)
```

## Process Rules

- **Run `make check` before any commit. Do not commit if it fails.**
- **When fixing a bug:** write a regression test FIRST that reproduces it, then fix. Name it `test_*_regression` or start docstring with "Regression:". Never delete regression tests.
- **When changing a function signature:** grep for all callers and update them in the same commit.
- **After completing a task:** update status in `docs/tasks.md` and add entry to `CHANGELOG.md`.
- **Before modifying a module:** re-read its section in `CONTRACTS.md`.

## Consistency Audit

Run after every 3 completed tasks:
1. Re-read CLAUDE.md, CONTRACTS.md, and `docs/design/lld.md`
2. Verify design decisions match the implemented code
3. Verify contracts match the actual implementation
4. Document any undocumented decisions discovered during implementation
5. Log audit completion in CHANGELOG.md

## Changing a Design Decision

If implementation reveals a design decision should change:
1. Do NOT silently write code that contradicts a documented decision
2. Document the reason for the change in CHANGELOG.md
3. Update all affected docs (CLAUDE.md, CONTRACTS.md, LLD, tasks.md) in the same commit as the code change
4. Never change just the code — docs and code must stay in sync

## Do NOT Do These

- **Do not add features, refactoring, or "improvements" beyond the current task scope.** If you notice something worth improving, note it in CHANGELOG.md under a "Future" heading — do not act on it.
- **Do not delete or weaken a test to make it pass.** Fix the code, not the test. The only exception is if the test itself has a bug (wrong expected value).
- **Do not add new dependencies** without asking the user. Approved runtime deps: `fastapi`, `uvicorn`. Approved dev deps: `pytest`, `ruff`, `httpx`.
- **Do not create new files** that aren't in the project structure above. If a new file seems needed, ask first.
- **Do not refactor working code** unless the current task specifically requires it. "While I'm here" refactors are how regressions start.
- **Do not change the database schema** without updating `docs/design/lld.md` in the same commit. Schema and docs must always match.
- **Do not implement a new feature request without first presenting a requirement review.** The review has two phases that MUST happen in order:
  - **Phase 1 — Pushback (present FIRST, before any scoping):** Question whether this is needed at all. Challenge assumptions. Propose simpler alternatives (can existing features solve this? is this premature?). Ask the user to clarify intent. Do NOT proceed to Phase 2 until the user confirms the feature is still wanted after pushback.
  - **Phase 2 — Technical scoping (only after Phase 1 is resolved):** Clarify scope, check impact on existing code, check conflicts with design decisions, identify edge cases, and flag risks. Present the analysis before writing code.
  - **Exceptions:** bug fixes, pre-defined tasks in `docs/tasks.md`, and typo/formatting fixes.

## Stable Interfaces (do not change signatures without updating all callers)

These are frozen once implemented. Changing them requires updating every caller in the same commit:
- `parse_page(title: str, content: str) -> ParsedPage`
- `init_db(db_path: str | Path) -> sqlite3.Connection`
- `create_page(conn, title, content) -> int`
- `get_backlinks(conn, target_title) -> list[BacklinkResult]`
- `search(conn, query) -> list[SearchResult]`
- `create_block(conn, page_id, content, parent_id, order) -> int` (Phase 2)
- `update_block_content(conn, block_id, content) -> None` (Phase 2)
- `rebuild_page_content(conn, page_id) -> None` (Phase 2)
- `get_block_tree(conn, page_id) -> list[dict]` (Refactoring)
- `delete_page_parsed_data(conn, page_id) -> None` (Refactoring)

## Roam Markdown Patterns (for parser)

- `[[wiki-links]]` — bidirectional page references
- `#hashtags` — tags (not `###` headers)
- `Key:: value` — metadata pairs (Author::, Category::, URL::)
- `{{[[DONE]]}}` / `{{[[TODO]]}}` — task markers, kept verbatim in block text (NOT extracted as links)
- Indentation varies (4, 8, 12 spaces) — parser uses relative change detection, not divide-by-4
- Non-bullet lines (no `- ` prefix) exist in real data — treated as continuations of the previous bullet
- Daily note titles: `"Month Dth, YYYY"` (e.g., "November 1st, 2021")

## Phasing

- **Phase 1 (done):** Parser + Database + Import + CLI
- **Phase 2 (done):** FastAPI API + DB evolution (block-level CRUD, REST endpoints, auto-save)
- **Phase 3 (done):** React Frontend (BlockNote editor, journal feed, search, browse, sidebar, Notion-style polish)
- **Refactoring (current):** Deduplicate block tree queries, extract shared utilities, fixture consolidation
- **Phase 4:** Polish (graph view, tag browser, keyboard shortcuts)

## Safety Rules

- Never delete or modify files in `mds/` — that's the original export
- Always wrap multi-step DB operations in transactions
- Always save a revision before updating page content
- Run `PRAGMA integrity_check` on DB init
- Keep at least 10 recent backups in `backups/`

## Real Data Examples (for writing accurate tests and parsers)

Daily note with nested bullets and mixed topics:
```
- Read about [[Iran]] war escalation
    - Sanctions impact on oil prices
- Worked on [[Python]] project
    - Refactored the parser module
    - Fixed bug in [[SQLite]] queries
```

Highlight page with metadata:
```
- Author:: [[Abhijit Banerjee, Esther Duflo]]
- Full Title:: Poor Economics
- Category:: #books
- ### Highlights first synced by #Readwise [[August 29th, 2021]]
    - This urge to reduce the poor to a set of clichés... ([Location 183](https://readwise.io/...))
        - **Note**: Broad-stoke take on the poor
```

Topic page with tags and nested commentary:
```
- Why do we need field scale mapping
    - Because there is considerable variations...
        - #projects. When we collect data for agri baselines...
```

Task markers: `{{[[DONE]]}} See if resources can be diverted`
Embeds: `{{pdf: https://firebasestorage.googleapis.com/...}}`
Images: `![](https://firebasestorage.googleapis.com/...)`
