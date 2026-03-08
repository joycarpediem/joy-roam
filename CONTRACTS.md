# CONTRACTS.md — Module Invariants

These are rules that must NEVER be violated. Read this before modifying any module.
When adding a new contract, include the reason it exists.

## Parser (`src/parser.py`)
- NEVER imports database.py or any module that touches the DB. Pure functions only.
- `parse_page()` always returns a `ParsedPage`, even for empty content (empty lists, not None).
- `extract_links()` returns deduplicated titles in order of first appearance.
- `extract_tags()` never extracts `###` header markers or URL fragments as tags.
- `parse_blocks()` returns an empty list for empty/whitespace-only content, never None.
- `extract_links()` must filter out empty strings. Reason: `[[]]` exists in real data and must be silently dropped.
- `extract_links()` must NOT extract `DONE`/`TODO` from `{{[[DONE]]}}`/`{{[[TODO]]}}`. Reason: user decision — these are task markers kept as raw text, not page references.
- `parse_blocks()` must concatenate non-bullet lines with the previous block. Reason: real data has multi-line paragraphs without bullet markers.
- `parse_blocks()` must use relative indent change detection, not fixed 4-space division. Reason: real data has variable spacing.
- Metadata extraction matches `::` only, never single `:`. Reason: avoids false positives from URLs and other colon-containing text.
- `extract_references()` combines `[[links]]` and `#tags` into a single deduplicated list. Reason: user treats tags and links as the same concept (tags for single words, brackets for multi-word). Block-level `links` field uses `extract_references`, not `extract_links`.
- `extract_links()` and `extract_tags()` remain separate functions for cases that need them independently (e.g., page-level tag list).

## Database (`src/database.py`)
- Every function that modifies data takes a `conn` (sqlite3.Connection) as its first argument.
- `update_page()` MUST save a revision to `page_revisions` BEFORE overwriting content. No exceptions.
- `delete_page()` relies on ON DELETE CASCADE. Never manually delete from child tables (blocks, links, tags, metadata).
- `init_db()` always enables WAL mode and runs integrity_check.
- All multi-step write operations are wrapped in a transaction.
- `pages_fts` is kept in sync with `pages` via SQLite triggers (INSERT, UPDATE, DELETE). Application code must NOT manually call `sync_fts()`. Reason: triggers make sync impossible to forget as new code paths are added (API, UI, CLI).
- **Blocks are the source of truth** for content structure (Phase 2+). `pages.content` is a derived/cached field rebuilt from blocks by `rebuild_page_content()`. Reason: the block editor sends granular block operations (create, edit, move, delete) — not full page content.
- Every block mutation (`create_block`, `update_block_content`, `move_block`, `delete_block`) MUST call `rebuild_page_content()` to keep `pages.content` and FTS in sync. Reason: without this, search results and export would go stale.
- `update_block_content()` MUST re-extract links from the new content. Reason: block text changes may add or remove `[[links]]` and `#tags`.
- `move_block()` MUST update sibling orders at both the old and new positions. Reason: gaps or collisions in order values break block tree rendering.
- `delete_block()` cascades to children via ON DELETE CASCADE (same as `delete_page`). MUST close the sibling order gap after deletion.

- `get_block_tree(conn, page_id)` is the single source of truth for fetching a page's block tree. Returns list of dicts with `id`, `content`, `indent`, `order`, `children`. API routes and `rebuild_page_content()` MUST use this function — no duplicate block-fetching SQL in route files. Reason: block tree query was duplicated 3x (database.py, routes_pages.py, routes_blocks.py), causing inconsistent field sets and maintenance burden.
- `delete_page_parsed_data(conn, page_id)` is the only way to clear a page's parsed data (blocks, tags, metadata) without deleting the page itself. `pages.py` MUST use this instead of raw SQL DELETEs. Reason: encapsulates the 3-table cleanup and ensures CASCADE handles link deletion.

## Page Service (`src/pages.py`)
- `pages.py` is the ONLY module that combines parser + database.
- `scripts/import_roam.py` calls `pages.py` functions, never `database.py` directly for page operations.
- `create_page()` must parse content and insert blocks/links/tags/metadata/FTS in one transaction.
- `update_page()` must delete old blocks/links/tags/metadata, re-parse, and re-insert in one transaction.
- Phase 1 page-level functions (`create_page`, `update_page`) remain for the import path. Phase 2 block-level operations go through `database.py` directly from the API layer. Reason: the API needs granular block CRUD, not full-page re-parse.

## API (`src/api/`)
- API routes NEVER import `parser.py` directly. Block content parsing (link extraction) is handled by `database.py` block CRUD functions. Reason: keeps the same layering — API calls database functions, parser is called internally.
- Every API endpoint that modifies data MUST return the updated resource in the response, except DELETE endpoints which return 204 No Content. Reason: the frontend needs the server-assigned IDs and computed fields without a separate GET. DELETE has no resource to return.
- The API uses a single shared SQLite connection stored in `app.state.db` for the server lifetime. This is acceptable for single-user local use with WAL mode. All endpoints are synchronous (no async DB access). Reason: connection-per-request adds complexity unnecessary for a single-user local app.

## Backup (`src/backup.py`)
- Never deletes the current database file.
- `cleanup_old_backups()` always keeps at least N backups (default 10).

## General
- No module outside `src/` imports from `scripts/`.
- Test files never modify files in `mds/`.
- Regression tests (docstring starting with "Regression:") must never be deleted.
