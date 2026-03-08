# Joy-Roam Task List

## Phase 1: Parser + Database + Import + CLI

### Task 1: Project Scaffolding
**Status:** DONE
**Estimate:** 1 hr
**Scope:**
- Create directory structure: `src/`, `tests/`, `scripts/`, `data/`, `docs/design/`
- Create `pyproject.toml` (pytest, ruff as dev deps, python >=3.11)
- Create `.gitignore` (*.db, backups/, mds/, data/, *.xlsx, *.zip, ~$*)
- Create `Makefile` (test, lint, format, import, dev targets)
- Create `src/__init__.py`, `src/config.py`
- Create `tests/conftest.py` with in-memory DB fixture stub
- Verify: `make lint` runs clean on empty project

---

### Task 2: Parser — Link & Tag Extraction
**Status:** DONE
**Estimate:** 2 hrs
**Depends on:** Task 1
**TDD Cycle:**
- Write `tests/test_parser.py`:
  - `test_extract_links` — single and multiple `[[links]]`
  - `test_extract_links_empty` — no links returns empty list
  - `test_extract_links_filters_empty` — `[[]]` returns empty list (empty filtered out)
  - `test_todo_done_not_extracted_as_link` — `{{[[DONE]]}}` is NOT in links
  - `test_extract_tags` — `#books`, `#MyThesis`
  - `test_tags_ignore_header_hashes` — `###` is not a tag
  - `test_tags_ignore_urls` — `#fragment` in URLs skipped
  - `test_extract_metadata` — `Author:: [[Name]]` → key-value pair (matches `::` only, not single `:`)
  - `test_metadata_with_link` — value containing `[[link]]` preserved
  - `test_daily_note_detection` — various date formats
  - `test_not_daily_note` — regular titles
- Implement in `src/parser.py`:
  - `extract_links(text) -> list[str]`
  - `extract_tags(text) -> list[str]`
  - `extract_metadata(lines) -> dict[str, str]`
  - `is_daily_note(title) -> bool`
- Verify: `make test` — all parser extraction tests green

---

### Task 2.5: Parser — Real Data Exploration
**Status:** DONE
**Estimate:** 1-2 hrs
**Depends on:** Task 2
**Scope:**
- Run `extract_links()`, `extract_tags()`, `extract_metadata()` against every file in `mds/`
- **Pattern census** — count files containing each pattern type:
  - `{{[[DONE]]}}` / `{{[[TODO]]}}` task markers
  - Metadata `::` pairs
  - Non-bullet lines (no `- ` prefix, not empty)
  - Empty `[[]]` links
  - Embeds (`{{pdf:`, `{{iframe:`, etc.)
  - Images (`![](...)`)
  - Readwise highlight markers (`#Readwise`, `Location`, `highlights`)
- **Indentation census** — for every bullet line, record the leading-space count. Report the distinct widths and their frequencies (e.g., 0: 1200, 4: 800, 8: 300, 2: 5)
- **Anomaly log** — files that don't match any expected pattern:
  - Files with no bullets at all (content but no `- `)
  - Lines with tab indentation instead of spaces
  - Unusual indent widths (odd numbers, 2-space, etc.)
  - Any `[[link]]` text that contains newlines or nested `[[`
- **Duplicate title check** — detect filenames that would produce the same page title (case collisions, trailing whitespace, normalization issues). List all duplicates for manual review before deciding on a handling strategy
- **Golden test set** — select ~10-15 representative files covering every edge case discovered. Copy their content into `tests/fixtures/` (or inline as test constants) for use as test fixtures throughout the project
- Output a summary report (print to console, not stored)
- Update design decisions in CONTRACTS.md and LLD if new patterns found
- Update Task 3 scope if block tree assumptions change
- **This is a discovery task, not a coding task.** Write a throwaway script, not production code.

---

### Task 3: Parser — Block Tree Parsing
**Status:** DONE
**Estimate:** 2-3 hrs
**Depends on:** Task 2.5
**TDD Cycle:**
- Write tests in `tests/test_parser.py`:
  - `test_parse_flat_bullets` — no nesting, 3 top-level blocks
  - `test_parse_nested_bullets` — 2 levels deep, correct parent-child
  - `test_parse_deep_nesting` — 4 levels, verify full tree
  - `test_parse_links_in_blocks` — each block has its own links list
  - `test_parse_empty_content` — returns empty block list
  - `test_parse_non_bullet_continuation` — non-bullet lines joined to previous block's content
  - `test_parse_variable_indentation` — 8-space indent handled correctly via relative detection
  - `test_parse_real_daily_note` — use inline fixture based on actual Nov 1st 2021 content
- Implement in `src/parser.py`:
  - `Block` dataclass
  - `ParsedPage` dataclass
  - `parse_blocks(lines) -> list[Block]` — uses relative indent detection, not divide-by-4
  - `parse_page(title, content) -> ParsedPage`
- Verify: `make test` — all parser tests green

---

### Task 4: Database — Schema & Page CRUD
**Status:** DONE
**Estimate:** 2 hrs
**Depends on:** Task 1
**TDD Cycle:**
- Write `tests/test_database.py`:
  - `test_init_db` — tables exist, WAL mode on, integrity check passes
  - `test_insert_page` — returns id, can retrieve by title
  - `test_insert_duplicate_title` — raises error
  - `test_get_page_not_found` — returns None
  - `test_update_page_creates_revision` — old content in revisions table
  - `test_delete_page` — page gone from DB
  - `test_toggle_bookmark` — flips bookmarked flag
  - `test_get_bookmarked_pages` — returns only bookmarked
- Implement in `src/database.py`:
  - `init_db(db_path) -> Connection`
  - `create_tables(conn)` — includes FTS triggers (INSERT, UPDATE, DELETE on pages → pages_fts)
  - `insert_page(conn, title, content, bookmarked) -> int`
  - `get_page(conn, title) -> Page | None`
  - `update_page(conn, page_id, new_content)`
  - `delete_page(conn, page_id)`
  - `toggle_bookmark(conn, page_id)`
  - `get_bookmarked_pages(conn) -> list[Page]`
- Verify: `make test` — all DB CRUD tests green

---

### Task 3.5: Consistency Audit — After Parser Tasks
**Status:** DONE
**Estimate:** 30 min
**Depends on:** Task 3
**Scope:**
- Re-read CLAUDE.md, CONTRACTS.md, LLD
- Verify parser decisions match implementation (relative indent, non-bullet concat, empty link filter, TODO/DONE handling)
- Verify real data exploration findings (Task 2.5) are reflected in docs
- Document any undocumented decisions found during implementation
- Log audit in CHANGELOG.md

---

### Task 5: Database — Blocks, Links & Backlink Queries
**Status:** DONE
**Estimate:** 2-3 hrs
**Depends on:** Task 4
**TDD Cycle:**
- Write tests in `tests/test_database.py`:
  - `test_insert_blocks` — blocks stored with correct parent-child
  - `test_insert_blocks_with_links` — links table populated from blocks
  - `test_delete_page_cascades_blocks_links` — all cleaned up
  - `test_backlinks_returns_correct_blocks` — page A mentions `[[B]]`, querying B returns only that block from A
  - `test_backlinks_includes_children` — block with children returns subtree
  - `test_backlinks_multiple_sources` — 3 pages link to same target, all returned
  - `test_backlinks_excludes_unrelated` — page A has blocks about Iran and Python, querying Python doesn't return Iran block
- Implement in `src/database.py`:
  - `insert_blocks(conn, page_id, blocks, parent_id=None)`
  - `get_backlinks(conn, target_title) -> list[BacklinkResult]`
  - `get_block_subtree(conn, block_id) -> list[Block]`
- Verify: `make test` — all backlink tests green

---

### Task 6: Database — Tags, Metadata & Full-Text Search
**Status:** DONE
**Estimate:** 2 hrs
**Depends on:** Task 4
**TDD Cycle:**
- Write tests in `tests/test_database.py`:
  - `test_insert_tags` — tags stored for page
  - `test_get_pages_by_tag` — returns correct pages
  - `test_duplicate_tag_ignored` — no error on re-insert
  - `test_insert_metadata` — key-value pairs stored
  - `test_get_metadata` — returns dict for page
  - `test_fts_search` — finds page by keyword in content
  - `test_fts_search_by_title` — finds page by title match
  - `test_fts_no_results` — returns empty list for nonsense query
  - `test_fts_sync_on_update` — updated content searchable (trigger fires automatically, no explicit sync call)
- Implement in `src/database.py`:
  - `insert_tags(conn, page_id, tags)`
  - `get_pages_by_tag(conn, tag) -> list[Page]`
  - `insert_metadata(conn, page_id, metadata)`
  - `get_metadata(conn, page_id) -> dict`
  - `search(conn, query) -> list[SearchResult]`
- Verify: `make test` — all FTS and tag tests green

---

### Task 7: Backup Module
**Status:** DONE
**Estimate:** 1 hr
**Depends on:** Task 4
**TDD Cycle:**
- Write `tests/test_backup.py`:
  - `test_backup_creates_file` — backup file exists in target dir
  - `test_backup_is_valid_db` — can open backup and query it
  - `test_cleanup_keeps_n` — only N most recent backups kept
  - `test_backup_on_startup` — creates backup + cleans old ones
- Implement `src/backup.py`:
  - `backup_db(db_path, backup_dir) -> Path`
  - `cleanup_old_backups(backup_dir, keep=10)`
  - `backup_on_startup(db_path, backup_dir)`
- Verify: `make test`

---

### Task 8: Page Service
**Status:** DONE
**Estimate:** 2 hrs
**Depends on:** Tasks 3, 5, 6
**TDD Cycle:**
- Write `tests/test_pages.py`:
  - `test_create_page_stores_content` — page in DB with correct content
  - `test_create_page_extracts_links` — links table has entries
  - `test_create_page_extracts_tags` — tags table has entries
  - `test_create_page_extracts_metadata` — metadata table has entries
  - `test_create_page_searchable` — FTS finds the new page
  - `test_update_page_saves_revision` — old content in revisions
  - `test_update_page_reparses_links` — old links gone, new links present
  - `test_delete_page_full_cleanup` — page, blocks, links, tags, metadata, FTS all gone
  - `test_get_page_with_backlinks` — returns page + backlink blocks
- Implement `src/pages.py`:
  - `create_page(conn, title, content) -> int`
  - `update_page(conn, page_id, new_content)`
  - `delete_page(conn, page_id)`
  - `get_page_with_backlinks(conn, title) -> PageView`
- Verify: `make test`

---

### Task 8.5: Consistency Audit — After Page Service
**Status:** DONE
**Estimate:** 30 min
**Depends on:** Task 8
**Scope:**
- Re-read CLAUDE.md, CONTRACTS.md, LLD
- Verify page service contracts match implementation
- Verify all design decisions are reflected in code
- Check for undocumented patterns that emerged
- Log audit in CHANGELOG.md

---

### Task 9: Import Script
**Status:** DONE
**Estimate:** 2 hrs
**Depends on:** Task 8
**TDD Cycle:**
- Write `tests/test_import.py`:
  - `test_import_content_files` — pages with content imported correctly
  - `test_import_skips_empty_no_pages_created` — empty files skipped, no placeholder pages in DB
  - `test_import_link_integrity` — links connect imported pages
  - `test_import_stats` — summary counts match expectations
  - `test_import_special_characters` — filenames with parens, spaces handled
  - `test_import_idempotent` — running twice doesn't duplicate (errors or skips)
- Implement `scripts/import_roam.py`:
  - CLI with `--source` arg
  - Read all `.md` files, parse, insert via page service
  - Print summary stats
- Verify: `make test`, then manual `make import` against real `mds/`

---

### Task 10: Integration Tests (Cross-Module Workflows)
**Status:** DONE
**Estimate:** 2 hrs
**Depends on:** Task 8
**Scope:**
- Write `tests/test_integration.py` — multi-step workflow tests:
  - Create page → update → query backlinks → verify revision exists AND new links correct AND old links gone AND FTS returns new content
  - Import 5 files → delete one → verify backlinks from remaining pages still work (no crashes from dangling refs)
  - Update page to remove a `[[link]]` → verify link gone from backlinks
  - Create page with `[[NonExistent]]` link → verify no crash, link stored with target_title
  - Bookmark pages → query bookmarked → correct results
- These test the seams between parser, database, and page service
- Verify: `make check` all green

---

### Task 11: Real Data Import & Cleanup
**Status:** DONE
**Estimate:** 1-2 hrs
**Depends on:** Tasks 9, 10
**Scope:**
- Run full import against real `mds/` directory
- **Roundtrip validation** — automated script (can be a test) that verifies:
  - For every non-empty `.md` file in `mds/`, a page with matching title exists in the DB
  - Every imported page has block count > 0
  - `pages.content` matches the original file content (byte-for-byte or after consistent newline normalization)
  - Link counts match: links extracted from raw markdown vs links stored in DB for each page
  - No extra pages in DB that don't correspond to a source file
  - Flag any mismatches for manual review
- Spot-check via Python REPL:
  - Query backlinks for known pages (e.g., "RTMIS", "Tom")
  - Search for known terms
  - Verify block-level context is correct (no cross-contamination)
- Fix any bugs found (with regression tests first)
- Final `make check` all green
- Update task statuses and CHANGELOG

---

### Task 11.5: Final Consistency Audit
**Status:** DONE
**Estimate:** 30 min
**Depends on:** Task 11
**Scope:**
- Final re-read of CLAUDE.md, CONTRACTS.md, LLD, HLD
- Verify all design decisions match the real imported data
- Verify all contracts match final implementation
- Reconcile any discrepancies found during real data import
- Log audit in CHANGELOG.md

---

## Phase 2: Backend — API + Database Evolution

### Task P2-1: Design Doc Updates
**Status:** DONE
**Estimate:** 1 hr
**Scope:**
- Update HLD: new architecture (FastAPI + React), updated phasing, new requirements (F13-F17)
- Update LLD: block-level CRUD pseudo code, API schemas, Pydantic models, schema changes (`last_viewed_at`), new queries (browse, autocomplete, daily notes pagination), test plan
- Update CONTRACTS.md: blocks as source of truth, block mutation contracts, API contracts
- Update CLAUDE.md: new decisions (16-17), project structure, dependencies, stable interfaces, phasing

---

### Task P2-2: Dependencies + Project Structure
**Status:** DONE
**Estimate:** 1 hr
**Depends on:** P2-1
**Scope:**
- Add `fastapi`, `uvicorn[standard]` to pyproject.toml dependencies
- Add `httpx` to dev dependencies (for FastAPI TestClient)
- Create `src/api/` package: `__init__.py`, `app.py`, `deps.py`, `models.py`, `routes_pages.py`, `routes_blocks.py`, `routes_query.py`
- Update Makefile: add `serve` target
- Update `.gitignore`: add `node_modules/`, `frontend/dist/`
- Verify: `make lint` passes on new empty files
**Tests:** None (scaffolding only)

---

### Task P2-3: Database — Block-Level CRUD
**Status:** DONE
**Estimate:** 3 hrs
**Depends on:** P2-1
**TDD Cycle:**
- Write tests in `tests/test_database.py`:
  - `test_create_block` — single block created with correct content/order
  - `test_create_block_shifts_siblings` — inserting at order 1 shifts existing siblings
  - `test_update_block_content` — content updated, old links removed, new links inserted
  - `test_move_block_indent` — block moved under new parent, indent updated
  - `test_move_block_reorder` — block moved to different order, sibling orders adjusted
  - `test_delete_block_cascades_children` — deleting parent removes children and their links
  - `test_delete_block_closes_gap` — sibling orders re-packed after deletion
  - `test_rebuild_page_content` — pages.content reconstructed from block tree
  - `test_rebuild_page_content_updates_fts` — FTS searchable after rebuild
- Implement in `src/database.py`:
  - `create_block(conn, page_id, content, parent_id=None, order=0) -> int`
  - `update_block_content(conn, block_id, content) -> None`
  - `move_block(conn, block_id, new_parent_id, new_order) -> None`
  - `delete_block(conn, block_id) -> None`
  - `rebuild_page_content(conn, page_id) -> None`
- Verify: `make check`

---

### Task P2-4: Database — Recent Pages + Schema Migration
**Status:** DONE
**Estimate:** 1 hr
**Depends on:** P2-1
**TDD Cycle:**
- Write tests:
  - `test_last_viewed_at_column_exists` — schema has the column
  - `test_record_page_view` — last_viewed_at updated
  - `test_get_recent_pages` — returns pages in most-recent-viewed-first order
  - `test_get_recent_pages_excludes_unviewed` — pages with NULL last_viewed_at excluded
- Implement in `src/database.py`:
  - Add `last_viewed_at` column to pages table in schema
  - `record_page_view(conn, page_id) -> None`
  - `get_recent_pages(conn, limit=20) -> list`
- Note: existing DB needs migration (ALTER TABLE). Handle in `init_db()`.
- Verify: `make check`

---

### Task P2-5: Database — Browse Query
**Status:** DONE
**Estimate:** 1.5 hrs
**Depends on:** P2-1
**TDD Cycle:**
- Write tests:
  - `test_browse_list_pages_with_counts` — pages returned with correct backlink counts
  - `test_browse_list_tags_with_counts` — tags returned with correct page counts
  - `test_browse_list_combined` — pages and tags in one result set
  - `test_browse_list_filter` — text filter narrows results
  - `test_browse_list_last_ref_date` — last reference date is correct
- Implement in `src/database.py`:
  - `get_browse_list(conn, query=None) -> list[dict]`
- Verify: `make check`

---

### Task P2-6: Database — Autocomplete + Daily Notes Pagination
**Status:** DONE
**Estimate:** 1.5 hrs
**Depends on:** P2-1
**TDD Cycle:**
- Write tests:
  - `test_autocomplete_prefix_match` — returns matching titles
  - `test_autocomplete_no_match` — returns empty list
  - `test_autocomplete_limit` — respects limit parameter
  - `test_get_daily_notes_order` — newest first
  - `test_get_daily_notes_pagination` — `before` parameter filters correctly
  - `test_get_daily_notes_excludes_non_daily` — topic pages not included
- Implement in `src/database.py`:
  - `autocomplete_pages(conn, prefix, limit=10) -> list[str]`
  - `get_daily_notes(conn, before=None, limit=10) -> list`
- Verify: `make check`

---

### Task P2-7: FastAPI App Setup
**Status:** DONE
**Estimate:** 1.5 hrs
**Depends on:** P2-2
**TDD Cycle:**
- Write tests in `tests/test_api.py`:
  - `test_health_check` — GET /api/health returns 200
  - `test_cors_headers` — CORS headers present in response
- Implement in `src/api/`:
  - `app.py`: FastAPI app with lifespan (init_db, backup_on_startup), CORS middleware, static file mounting
  - `deps.py`: `get_db()` dependency that returns connection from app state
  - Health check endpoint
- Verify: `make check`

---

### Task P2-8: API — Page + Bookmark Endpoints
**Status:** DONE
**Estimate:** 2 hrs
**Depends on:** P2-7
**TDD Cycle:**
- Write tests in `tests/test_api.py`:
  - `test_create_page_api` — POST /api/pages returns 201 with page
  - `test_get_page_api` — GET /api/pages/{title} returns page with blocks + backlinks
  - `test_get_page_not_found_api` — 404 for nonexistent page
  - `test_delete_page_api` — DELETE /api/pages/{id} returns 204
  - `test_toggle_bookmark_api` — PUT /api/pages/{id}/bookmark flips flag
  - `test_get_bookmarks_api` — GET /api/bookmarks returns bookmarked pages
- Implement in `src/api/`:
  - `models.py`: Pydantic models (CreatePageRequest, PageResponse, PageWithBacklinksResponse, BacklinkResponse, BlockResponse)
  - `routes_pages.py`: page + bookmark endpoints
- Verify: `make check`

---

### Task P2-9: API — Block Mutation Endpoints
**Status:** DONE
**Estimate:** 2 hrs
**Depends on:** P2-3, P2-7
**TDD Cycle:**
- Write tests in `tests/test_api.py`:
  - `test_create_block_api` — POST /api/pages/{id}/blocks returns 201 with block
  - `test_update_block_api` — PUT /api/blocks/{id} returns updated block
  - `test_move_block_api` — PUT /api/blocks/{id}/move returns moved block
  - `test_delete_block_api` — DELETE /api/blocks/{id} returns 204
  - `test_block_edit_rebuilds_content` — page content updated after block edit
- Implement in `src/api/`:
  - `models.py`: CreateBlockRequest, UpdateBlockRequest, MoveBlockRequest
  - `routes_blocks.py`: block CRUD endpoints
- Verify: `make check`

---

### Task P2-10: API — Daily Notes, Search, Browse, Recent, Autocomplete
**Status:** DONE
**Estimate:** 2.5 hrs
**Depends on:** P2-4, P2-5, P2-6, P2-7
**TDD Cycle:**
- Write tests in `tests/test_api.py`:
  - `test_daily_notes_api` — GET /api/daily-notes returns paginated daily notes
  - `test_create_daily_note_api` — POST /api/daily-notes creates today's note
  - `test_search_api` — GET /api/search?q= returns results
  - `test_browse_api` — GET /api/browse returns pages + tags with counts
  - `test_recent_api` — GET /api/recent returns recently viewed
  - `test_autocomplete_api` — GET /api/autocomplete?q= returns matching titles
- Implement in `src/api/`:
  - `models.py`: SearchResultResponse, BrowseItemResponse, DailyNoteResponse
  - `routes_query.py`: all query endpoints
- Verify: `make check`

---

### Task P2-11: API Integration Tests
**Status:** DONE
**Estimate:** 2 hrs
**Depends on:** P2-8, P2-9, P2-10
**Scope:**
- Write `tests/test_api_integration.py`:
  - `test_create_page_then_edit_blocks` — create page → add block → edit → verify content rebuilt
  - `test_block_edit_updates_backlinks` — edit block to add [[link]] → verify backlink appears
  - `test_daily_notes_feed` — create 3 daily notes → paginate → verify order
  - `test_auto_save_flow` — create → update → move → verify all persisted
  - `test_browse_reflects_block_edits` — edit block to add link → browse shows updated counts
- Verify: `make check`

---

### Task P2-12: Consistency Audit
**Status:** DONE
**Estimate:** 30 min
**Depends on:** P2-11
**Scope:**
- Re-read CLAUDE.md, CONTRACTS.md, LLD, HLD
- Verify all Phase 2 contracts match implementation
- Verify API endpoints match LLD spec
- Verify block CRUD contracts hold
- Log audit in CHANGELOG.md

---

## Phase 3: React Frontend

### Task P3-1: React + Vite Scaffolding
**Status:** DONE
**Estimate:** 1 hr
**Depends on:** P2-8
**Scope:**
- Initialize `frontend/` with Vite + React + TypeScript
- Install dependencies: `@blocknote/core`, `@blocknote/react`, `react-router-dom`
- Configure Vite proxy: `/api/*` → `http://localhost:8000`
- Add to Makefile: `frontend-dev`, `frontend-build` targets
- Verify: `npm run dev` starts, proxy works

---

### Task P3-2: Layout + Routing
**Status:** DONE
**Estimate:** 2 hrs
**Depends on:** P3-1
**Scope:**
- App shell: top search bar, collapsible sidebar, main content area
- Routes: `/` (journal feed), `/page/:title` (page view), `/browse` (browse page)
- Sidebar component with Favourites, Recent, Browse nav items
- Toggle open/close sidebar
- Clean modern styling with accents (not bare-bones, not over-designed)
**Tests:** Component tests for sidebar toggle, route rendering

---

### Task P3-3: Block Editor Component
**Status:** DONE
**Estimate:** 3 hrs
**Depends on:** P3-1, P2-9
**Scope:**
- BlockNote editor integration
- Enter to create new block, Tab/Shift+Tab to indent/outdent
- Bold/italic/highlight formatting
- Slash commands
- Auto-save: debounced API calls on block content change
- Block creation/deletion via API
**Tests:** Component tests for auto-save trigger, block creation callback

---

### Task P3-4: Page View
**Status:** DONE
**Estimate:** 2.5 hrs
**Depends on:** P3-3, P2-8
**Scope:**
- Fetch page data from `GET /api/pages/{title}`
- Render block editor with page's block tree
- Display metadata (Author, Category, URL) if present
- Read-only clickable backlinks section at bottom
- Click backlink → navigate to source page
**Tests:** Component tests for backlink rendering, navigation on click

---

### Task P3-5: Daily Notes Feed
**Status:** DONE
**Estimate:** 3 hrs
**Depends on:** P3-3, P2-10
**Scope:**
- Home screen (`/` route)
- Infinite scroll: fetch from `GET /api/daily-notes?before=&limit=`
- Each daily note rendered as a full editable block editor
- "New daily note" button → `POST /api/daily-notes` → prepend to feed
- Today's note at top
**Tests:** Component tests for infinite scroll trigger, new note creation

---

### Task P3-6: Sidebar — Favourites + Recent
**Status:** DONE
**Estimate:** 1.5 hrs
**Depends on:** P3-2, P2-8
**Scope:**
- Fetch bookmarks from `GET /api/bookmarks`
- Fetch recent from `GET /api/recent`
- Click item → navigate to `/page/{title}`
- Auto-refresh on page view (recent updates)
**Tests:** Component tests for list rendering, navigation

---

### Task P3-7: Search
**Status:** DONE
**Estimate:** 2 hrs
**Depends on:** P3-2, P2-10
**Scope:**
- Search bar in top area
- Debounced query to `GET /api/search?q=`
- Results dropdown with title and snippet
- Click result → navigate to `/page/{title}`
- Keyboard navigation (up/down/enter)
**Tests:** Component tests for debounce, result rendering

---

### Task P3-8: Browse Page
**Status:** DONE
**Estimate:** 2 hrs
**Depends on:** P3-2, P2-10
**Scope:**
- Route: `/browse`
- Fetch from `GET /api/browse?q=`
- Searchable list of all pages + hashtags
- Each item shows: name, reference count, last reference date, type (page/tag)
- Click → navigate to `/page/{title}`
**Tests:** Component tests for filtering, item rendering

---

### Task P3-9: `[[link]]` Autocomplete + `#tag` Support
**Status:** DONE
**Estimate:** 2.5 hrs
**Depends on:** P3-3, P2-10
**Scope:**
- In BlockNote editor, typing `[[` triggers autocomplete dropdown
- Fetch suggestions from `GET /api/autocomplete?q=`
- Select suggestion → insert as link
- `#tag` text styled distinctly and clickable (navigates to tag page)
**Tests:** Component tests for autocomplete trigger, suggestion rendering

---

### Task P3-10: Styling + Polish
**Status:** DONE
**Estimate:** 3 hrs
**Depends on:** P3-4, P3-5, P3-6, P3-7, P3-8
**Scope:**
- Consistent design system: typography, colors, spacing
- Clean modern aesthetic with accents (warm, not sterile)
- Responsive sidebar
- Loading states, empty states
- Smooth transitions
**Tests:** Manual verification only

---

## Refactoring: Code Quality + Maintainability

### Task R-1: Extract Shared Block Tree Function
**Status:** DONE
**Estimate:** 1 hr
**Scope:**
- Add `get_block_tree(conn, page_id)` to database.py — public function returning full block tree with `id`, `content`, `indent`, `order`, `children` fields
- Add `delete_page_parsed_data(conn, page_id)` to database.py — deletes blocks (cascades links), tags, metadata without deleting the page
- Update all callers: `rebuild_page_content()`, `_get_page_blocks()` in routes_pages.py, `_get_block_response()` in routes_blocks.py, `update_page()` in pages.py
- Update conftest.py `db` fixture to use `init_db(":memory:")` instead of stub
- Update test_api.py/test_api_integration.py `client` fixture to use `init_db` instead of duplicating schema setup
- Deduplicate `_page_response()` (defined in both routes_pages.py and routes_query.py)
**Tests:** `tests/test_refactor.py` — 16 tests for new functions and fixture consolidation

---

### Task R-2: Frontend Shared Utilities (future)
**Status:** TODO
**Depends on:** R-1
**Scope:**
- Extract shared `renderInlineContent()` for `[[link]]` and `#tag` parsing (duplicated 4x across JournalFeed, ReadView, Sidebar, BrowsePage)
- Extract shared daily note title format function (defined in 3 places: routes_query.py, database.py, parser.py)
- Fix BlockEditor unmount: flush pending changes and clear timer on unmount
- Sanitize search snippets in TopBar (currently uses `dangerouslySetInnerHTML`)

---

## Phase 4: Polish (future)
_Candidates: graph view, tag browser, keyboard shortcuts._
