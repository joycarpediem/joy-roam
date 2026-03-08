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

## Phase 2: FastAPI API (future)

### Task P2-X: rebuild_blocks() Utility
**Status:** TODO (Phase 2)
**Scope:**
- Implement `rebuild_blocks(conn, page_id)` — re-parses `pages.content` and reconstructs blocks
- Delete existing blocks for the page, re-run `parse_page` + `insert_blocks`
- Useful if blocks get corrupted or parser logic changes
- Add to page service as a recovery/maintenance function

_Remaining Phase 2 tasks to be defined when Phase 1 is complete._

## Phase 3: Frontend (future)
_Tasks to be defined when Phase 2 is complete._
