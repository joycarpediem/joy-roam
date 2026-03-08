# Joy-Roam: Low-Level Design

## 1. SQLite Schema

### 1.1 pages

```sql
CREATE TABLE pages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           TEXT UNIQUE NOT NULL,
    content         TEXT NOT NULL DEFAULT '',   -- derived from blocks (cached for FTS/export)
    bookmarked      BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_viewed_at  TIMESTAMP                  -- NULL until first view (Phase 2)
);
```

- `title` is unique and derived from the filename (minus `.md` extension)
- `content` stores the full raw markdown — **derived/cached field** rebuilt from blocks (Phase 2+). Still used for FTS and export.
- `bookmarked` is a user-set flag for quick access to key pages
- `last_viewed_at` tracks when the page was last opened (for Recent pages sidebar)

### 1.2 blocks

```sql
CREATE TABLE blocks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id     INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    parent_id   INTEGER REFERENCES blocks(id) ON DELETE CASCADE,
    content     TEXT NOT NULL DEFAULT '',   -- text of this single bullet
    "order"     INTEGER NOT NULL,           -- position among siblings
    indent      INTEGER NOT NULL DEFAULT 0  -- nesting depth (0 = top-level)
);

CREATE INDEX idx_blocks_page ON blocks(page_id);
CREATE INDEX idx_blocks_parent ON blocks(parent_id);
```

- Each bullet line becomes one block
- `parent_id` is NULL for top-level bullets, otherwise points to the parent bullet
- `order` preserves sibling ordering
- `indent` is the nesting depth (0, 1, 2, ...) for convenience

### 1.3 links

```sql
CREATE TABLE links (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source_block_id INTEGER NOT NULL REFERENCES blocks(id) ON DELETE CASCADE,
    source_page_id  INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    target_title    TEXT NOT NULL,
    UNIQUE(source_block_id, target_title)
);

CREATE INDEX idx_links_target ON links(target_title);
CREATE INDEX idx_links_source_page ON links(source_page_id);
CREATE INDEX idx_links_source_block ON links(source_block_id);
```

- Links connect a specific **block** (not page) to a target page title
- `source_page_id` is denormalized for efficient "all links from page X" queries
- `target_title` is text (not a foreign key) because the target page may not exist yet

### 1.4 tags

```sql
CREATE TABLE tags (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    tag     TEXT NOT NULL,
    UNIQUE(page_id, tag)
);

CREATE INDEX idx_tags_tag ON tags(tag);
```

### 1.5 metadata

```sql
CREATE TABLE metadata (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    key     TEXT NOT NULL,
    value   TEXT NOT NULL,
    UNIQUE(page_id, key, value)
);

CREATE INDEX idx_metadata_key ON metadata(key);
```

- Stores `Key:: value` pairs like `Author:: [[Abhijit Banerjee]]`

### 1.6 page_revisions

```sql
CREATE TABLE page_revisions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id    INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    content    TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_revisions_page ON page_revisions(page_id);
```

- On every page update, the **old** content is saved here before overwriting

### 1.7 pages_fts (Full-Text Search)

```sql
CREATE VIRTUAL TABLE pages_fts USING fts5(
    title, content, tokenize='porter unicode61'
);
```

- Kept in sync with `pages` table via SQLite triggers (trigger-based sync, not application code)

-- FTS sync triggers (created in init_db)
CREATE TRIGGER pages_fts_insert AFTER INSERT ON pages BEGIN
    INSERT INTO pages_fts (rowid, title, content) VALUES (new.id, new.title, new.content);
END;

CREATE TRIGGER pages_fts_update AFTER UPDATE ON pages BEGIN
    DELETE FROM pages_fts WHERE rowid = old.id;
    INSERT INTO pages_fts (rowid, title, content) VALUES (new.id, new.title, new.content);
END;

CREATE TRIGGER pages_fts_delete AFTER DELETE ON pages BEGIN
    DELETE FROM pages_fts WHERE rowid = old.id;
END;

---

## 2. Module Design

### 2.1 `src/config.py` — Paths and Settings

```python
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
DB_PATH = PROJECT_ROOT / "data" / "joyroam.db"
BACKUP_DIR = PROJECT_ROOT / "backups"
MDS_DIR = PROJECT_ROOT / "mds"

# Ensure directories exist
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
BACKUP_DIR.mkdir(parents=True, exist_ok=True)
```

### 2.2 `src/parser.py` — Roam Markdown Parser

**Responsibility:** Parse a single markdown file into structured data. No database access.

#### Data Structures

```python
@dataclass
class Block:
    content: str          # text of this bullet (without leading "- ")
    indent: int           # nesting level (0 = top-level)
    children: list[Block] # child bullets
    links: list[str]      # [[wiki-links]] found in this block's content
    order: int            # position among siblings

@dataclass
class ParsedPage:
    title: str
    raw_content: str      # original markdown
    blocks: list[Block]   # parsed bullet tree
    tags: list[str]       # #hashtags found anywhere in content
    metadata: dict[str, str]  # Key:: value pairs
```

#### Parsing Logic

**Block tree parsing (relative indent detection):**

```
function parse_blocks(lines):
    stack = [(root, -1)]     # (block, indent_level)
    prev_block = None
    for each line:
        spaces = count_leading_spaces(line)
        stripped = line.lstrip()

        # Non-bullet line: concatenate with previous block
        if not stripped.startswith("- ") and prev_block is not None:
            prev_block.content += "\n" + stripped
            prev_block.links = extract_links(prev_block.content)
            continue

        text = strip_bullet_prefix(stripped)  # remove "- "

        # Relative indent: compare raw space count to parent's space count
        # Do NOT divide by 4 — real data has variable spacing
        indent = determine_relative_depth(spaces, stack)

        block = Block(content=text, indent=indent)
        block.links = extract_links(text)

        # walk stack back to find parent
        while stack[-1].indent >= indent:
            stack.pop()

        stack[-1].block.children.append(block)
        stack.push((block, indent))
        prev_block = block
```

**Link extraction:**

```
function extract_links(text) -> list[str]:
    # Match [[...]] but not nested [[...[[...]]...]]
    pattern = r'\[\[([^\[\]]+)\]\]'
    matches = regex.findall(pattern, text)

    # Filter out empty strings (from [[]] in real data)
    matches = [m for m in matches if m.strip()]

    # Filter out DONE/TODO from {{[[DONE]]}}/{{[[TODO]]}} — kept as raw text
    matches = [m for m in matches if m not in ("DONE", "TODO")]

    return matches
```

**Tag extraction:**

```
function extract_tags(text) -> list[str]:
    # Match #word but not ### headers and not inside URLs
    pattern = r'(?<!\w)#(\w+)'
    # Exclude: lines starting with ###, tags inside URLs
    return deduplicate(regex.findall(pattern, text))
```

**Metadata extraction (matches `::` only, not single `:`):**

```
function extract_metadata(lines) -> dict[str, str]:
    results = {}
    for line in lines:
        # Only match double-colon (::). Single colon is NOT metadata.
        match = regex.match(r'^-\s*(\w[\w\s]*)::(.+)$', stripped(line))
        if match:
            key = match.group(1).strip()
            value = match.group(2).strip()
            results[key] = value   # dict overwrites duplicates (Readwise artifact)
    return results
```

**Daily note detection:**

```
function is_daily_note(title) -> bool:
    # Match: "November 1st, 2021", "April 28th, 2024", etc.
    pattern = r'^(January|February|...|December)\s+\d{1,2}(st|nd|rd|th),\s+\d{4}$'
    return regex.match(pattern, title) is not None
```

#### Edge Cases

> `CONTRACTS.md` is the authoritative source for parser behavior rules. This section provides context and examples; defer to `CONTRACTS.md` on any conflict.

- Empty files → **skipped during import** (no placeholder page created). `links.target_title` handles references to non-existent pages.
- Non-bullet lines (no `- ` prefix) → **concatenated with previous bullet** as continuation text
- Variable indentation (4, 8, 12 spaces) → **relative change detection**, not divide-by-4
- Empty `[[]]` links → **filtered out silently** during extraction
- `{{[[DONE]]}}` / `{{[[TODO]]}}` → **kept as-is in block text**. Inner `DONE`/`TODO` are NOT extracted as links.
- Nested `[[links]]` inside metadata values: `Author:: [[Name]]` → extract both as metadata and as link
- `#Readwise` in headers like `### Highlights first synced by #Readwise` → still extract as tag
- Metadata matches `::` only — single `:` is not treated as metadata

---

### 2.3 `src/database.py` — SQLite Operations

**Responsibility:** Schema creation, low-level CRUD, queries, backup, integrity.

#### Initialization

```
function init_db(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA integrity_check")  # raises on corruption
    create_tables_if_not_exist(conn)
    return conn
```

#### Page Operations

```
function insert_page(conn, title, content, bookmarked=False) -> page_id:
    INSERT INTO pages (title, content, bookmarked) VALUES (?, ?, ?)
    RETURN lastrowid

function get_page(conn, title) -> Page:
    SELECT * FROM pages WHERE title = ?

function update_page(conn, page_id, new_content):
    BEGIN TRANSACTION
    -- save old content as revision
    INSERT INTO page_revisions (page_id, content)
        SELECT id, content FROM pages WHERE id = ?
    -- update page
    UPDATE pages SET content = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?
    COMMIT

function delete_page(conn, page_id):
    DELETE FROM pages WHERE id = ?  -- cascades to blocks, links, tags, metadata

function toggle_bookmark(conn, page_id):
    UPDATE pages SET bookmarked = NOT bookmarked WHERE id = ?

function get_bookmarked_pages(conn) -> list[Page]:
    SELECT * FROM pages WHERE bookmarked = TRUE ORDER BY title
```

#### Block Operations

```
function insert_blocks(conn, page_id, blocks, parent_id=None):
    for i, block in enumerate(blocks):
        INSERT INTO blocks (page_id, parent_id, content, "order", indent)
            VALUES (?, ?, ?, ?, ?)
        block_id = lastrowid

        # insert links for this block
        for link_target in block.links:
            INSERT OR IGNORE INTO links (source_block_id, source_page_id, target_title)
                VALUES (block_id, page_id, link_target)

        # recurse for children
        insert_blocks(conn, page_id, block.children, parent_id=block_id)
```

#### Backlink Queries

This is the core feature — aggregating notes about a topic.

```
function get_backlinks(conn, target_title) -> list[BacklinkResult]:
    """
    For a given page title, find all blocks that link to it,
    and return each block with its full subtree (children).
    """
    -- Step 1: find all blocks that directly reference this title
    SELECT b.id, b.page_id, b.content, b.parent_id, p.title as source_page_title
    FROM links l
    JOIN blocks b ON l.source_block_id = b.id
    JOIN pages p ON b.page_id = p.id
    WHERE l.target_title = ?

    -- Step 2: for each matching block, fetch its children recursively
    for each block_row:
        children = get_block_subtree(conn, block_row.id)
        yield BacklinkResult(
            source_page=block_row.source_page_title,
            block_content=block_row.content,
            children=children
        )

function get_block_subtree(conn, block_id) -> list[Block]:
    """Recursively fetch all children of a block."""
    SELECT * FROM blocks WHERE parent_id = ? ORDER BY "order"
    for each child:
        child.children = get_block_subtree(conn, child.id)
    return children
```

**Example output for `get_backlinks("Python")`:**

```
[
  BacklinkResult(
    source_page="November 1st, 2021",
    block_content="Worked on [[Python]] project",
    children=[
      Block("Refactored the parser module"),
      Block("Fixed bug in [[SQLite]] queries")
    ]
  ),
  BacklinkResult(
    source_page="March 5th, 2022",
    block_content="Learning [[Python]] async patterns",
    children=[
      Block("asyncio vs threading"),
      Block("Read [[trio]] docs")
    ]
  )
]
```

#### Block Tree Retrieval

```
function get_block_tree(conn, page_id) -> list[dict]:
    """Fetch the full block tree for a page, ordered.
    Each node has: id, content, indent, order, children.
    Used by rebuild_page_content and API routes."""
    SELECT id, content, indent, "order" FROM blocks
        WHERE page_id = ? AND parent_id IS NULL ORDER BY "order"
    for each root:
        root.children = get_block_children(conn, root.id)  -- recursive
    return roots
```

#### Delete Parsed Data

```
function delete_page_parsed_data(conn, page_id):
    """Delete blocks (cascades links), tags, metadata for a page.
    Does NOT delete the page itself. Used by pages.py update_page."""
    DELETE FROM blocks WHERE page_id = ?   -- CASCADE deletes links
    DELETE FROM tags WHERE page_id = ?
    DELETE FROM metadata WHERE page_id = ?
```

#### Full-Text Search

```
function search(conn, query) -> list[SearchResult]:
    SELECT p.id, p.title, snippet(pages_fts, 1, '<b>', '</b>', '...', 30)
    FROM pages_fts
    JOIN pages p ON pages_fts.rowid = p.id
    WHERE pages_fts MATCH ?
    ORDER BY rank
```

#### Backup

```
function backup_db(db_path, backup_dir):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = backup_dir / f"joyroam_backup_{timestamp}.db"
    shutil.copy2(db_path, dest)
    return dest
```

---

### 2.4 `src/pages.py` — Page Service (High-Level Operations)

**Responsibility:** Combines parser + database for page lifecycle operations.

```
function create_page(conn, title, content):
    BEGIN TRANSACTION
    page_id = insert_page(conn, title, content)
    parsed = parse_page(title, content)
    insert_blocks(conn, page_id, parsed.blocks)
    insert_tags(conn, page_id, parsed.tags)
    insert_metadata(conn, page_id, parsed.metadata)
    -- FTS sync handled automatically by SQLite trigger
    COMMIT
    return page_id

function update_page(conn, page_id, new_content):
    BEGIN TRANSACTION
    update_page_with_revision(conn, page_id, new_content)
    delete_page_parsed_data(conn, page_id)  -- blocks (CASCADE links), tags, metadata
    parsed = parse_page(get_page_title(conn, page_id), new_content)
    insert_blocks(conn, page_id, parsed.blocks)
    insert_tags(conn, page_id, parsed.tags)
    insert_metadata(conn, page_id, parsed.metadata)
    -- FTS sync handled automatically by SQLite trigger
    COMMIT

function delete_page(conn, page_id):
    DELETE FROM pages WHERE id = page_id  -- cascades everything; FTS trigger handles cleanup

function get_page_with_backlinks(conn, title):
    page = get_page(conn, title)
    backlinks = get_backlinks(conn, title)
    return PageView(page=page, backlinks=backlinks)
```

---

### 2.5 `src/backup.py` — Backup Management

```
function backup_on_startup(db_path, backup_dir):
    backup_db(db_path, backup_dir)
    cleanup_old_backups(backup_dir, keep=10)

function cleanup_old_backups(backup_dir, keep):
    backups = sorted(backup_dir.glob("joyroam_backup_*.db"))
    for old in backups[:-keep]:
        old.unlink()
```

---

### 2.6 `scripts/import_roam.py` — One-Time Import

```
function main(source_dir, db_path):
    conn = init_db(db_path)
    backup_on_startup(db_path, BACKUP_DIR)

    md_files = sorted(source_dir.glob("*.md"))
    stats = {pages: 0, links: 0, tags: 0, skipped: 0}

    BEGIN TRANSACTION
    for file in md_files:
        title = file.stem
        content = file.read_text()

        if content.strip() == "":
            stats.skipped += 1
            continue  # skip empty files — no placeholder pages

        parsed = parse_page(title, content)
        page_id = insert_page(conn, title, content)
        insert_blocks(conn, page_id, parsed.blocks)
        insert_tags(conn, page_id, parsed.tags)
        insert_metadata(conn, page_id, parsed.metadata)
        -- FTS sync handled automatically by SQLite trigger

        stats.pages += 1
        stats.links += count_links(parsed)
        stats.tags += len(parsed.tags)
    COMMIT

    print_summary(stats)
```

---

## 3. Test Plan

### 3.1 `tests/conftest.py` — Shared Fixtures

```python
@pytest.fixture
def db():
    """In-memory SQLite database for testing."""
    conn = init_db(":memory:")
    yield conn
    conn.close()

@pytest.fixture
def sample_content():
    """Real-ish Roam content for parser tests."""
    return textwrap.dedent("""
    - Read about [[Iran]] war
        - Sanctions and oil
    - Worked on [[Python]] project
        - Refactored parser
        - Fixed [[SQLite]] bug
    """)
```

### 3.2 `tests/test_parser.py`

| Test | Input | Assertion |
|------|-------|-----------|
| `test_extract_links` | `"talked to [[Alice]] about [[Bob]]"` | `["Alice", "Bob"]` |
| `test_extract_tags` | `"#books and #MyThesis"` | `["books", "MyThesis"]` |
| `test_tags_skip_headers` | `"### Highlights by #Readwise"` | `["Readwise"]` (not `###`) |
| `test_extract_metadata` | `"- Author:: [[Banerjee]]"` | `{"Author": "[[Banerjee]]"}` |
| `test_parse_blocks_nesting` | 3-level nested bullets | correct parent-child tree |
| `test_empty_content` | `""` | empty blocks, no links, no tags |
| `test_todo_done_not_extracted_as_link` | `"{{[[DONE]]}} task"` | links does NOT include `"DONE"` |
| `test_extract_links_filters_empty` | `"see [[]] and [[Python]]"` | `["Python"]` (empty filtered) |
| `test_daily_note_detection` | `"November 1st, 2021"` | `is_daily_note = True` |
| `test_not_daily_note` | `"agriculture"` | `is_daily_note = False` |
| `test_links_in_metadata` | `"- Author:: [[Name]]"` | link `"Name"` extracted |

### 3.3 `tests/test_database.py`

| Test | Operation | Assertion |
|------|-----------|-----------|
| `test_insert_and_get_page` | insert + get | title, content match |
| `test_update_creates_revision` | update page | revision row exists with old content |
| `test_delete_cascades` | delete page | blocks, links, tags, metadata gone |
| `test_backlinks_block_level` | insert 2 pages with links | backlinks return correct blocks only |
| `test_backlinks_with_children` | nested blocks with link | backlink includes child blocks |
| `test_fts_search` | insert + search | results found by keyword |
| `test_bookmark` | toggle bookmark | bookmarked flag flips |
| `test_integrity_check` | init_db | no exception raised |

### 3.4 `tests/test_pages.py`

| Test | Operation | Assertion |
|------|-----------|-----------|
| `test_create_page_extracts_links` | create page with `[[links]]` | links table populated |
| `test_update_page_saves_revision` | update page | old content in revisions |
| `test_update_page_reparses_links` | change content links | links table updated |
| `test_delete_page_cleans_up` | delete | all related rows gone |
| `test_get_page_with_backlinks` | create 2 linked pages | backlinks returned |

### 3.5 `tests/test_import.py`

| Test | Operation | Assertion |
|------|-----------|-----------|
| `test_import_sample_files` | import 5 temp .md files | correct page count in DB |
| `test_import_skips_empty` | import mix of empty + content | empty pages exist but have no blocks |
| `test_import_link_integrity` | import files that link to each other | links table connects them |
| `test_import_idempotent` | import twice | no duplicate pages (error or skip) |

---

## 4. Project Structure

```
joy-roam/
├── .gitignore
├── CLAUDE.md
├── Makefile
├── pyproject.toml
├── docs/design/
│   ├── hld.md                  # this document's companion
│   └── lld.md                  # this document
├── src/
│   ├── __init__.py
│   ├── config.py               # paths, settings
│   ├── parser.py               # roam markdown -> ParsedPage
│   ├── database.py             # sqlite schema, CRUD, queries
│   ├── pages.py                # high-level page service
│   └── backup.py               # db backup + cleanup
├── scripts/
│   └── import_roam.py          # one-time import CLI
├── tests/
│   ├── conftest.py
│   ├── test_parser.py
│   ├── test_database.py
│   ├── test_pages.py
│   └── test_import.py
├── data/                       # gitignored, holds joyroam.db
├── mds/                        # gitignored, roam export
└── backups/                    # gitignored, db backups
```

---

## 5. Makefile Targets

```makefile
test:       pytest tests/ -v
lint:       ruff check src/ tests/
format:     ruff format src/ tests/
import:     python scripts/import_roam.py --source mds/
backup:     python -c "from src.backup import backup_db; ..."
dev:        test + lint
```

---

## 6. Dependencies (`pyproject.toml`)

```
[project]
requires-python = ">=3.11"
dependencies = []           # stdlib only (sqlite3, pathlib, dataclasses, re)

[project.optional-dependencies]
dev = ["pytest", "ruff"]
```

No external runtime dependencies. SQLite and all parsing use the standard library.

---

## 7. Phase 2: Block-Level CRUD (database.py additions)

> Phase 1 functions (`insert_blocks`, `insert_page`, etc.) remain for the import path. Phase 2 adds granular block operations for the editor.

### 7.1 Block-Level CRUD

```
function create_block(conn, page_id, content, parent_id=None, order=0) -> block_id:
    """Create a single block. Extract and insert links. Return new block ID."""
    INSERT INTO blocks (page_id, parent_id, content, "order", indent)
        VALUES (?, ?, ?, ?, computed_indent)
    block_id = lastrowid

    # Shift siblings: increment order of existing siblings at >= this position
    UPDATE blocks SET "order" = "order" + 1
        WHERE page_id = ? AND parent_id IS ? AND "order" >= ? AND id != block_id

    # Extract and insert links
    refs = extract_references(content)
    for ref in refs:
        INSERT OR IGNORE INTO links (source_block_id, source_page_id, target_title)
            VALUES (block_id, page_id, ref)

    rebuild_page_content(conn, page_id)
    return block_id

function update_block_content(conn, block_id, new_content):
    """Update a block's text. Re-extract links."""
    UPDATE blocks SET content = ? WHERE id = ?

    # Re-extract links: delete old, insert new
    DELETE FROM links WHERE source_block_id = ?
    refs = extract_references(new_content)
    page_id = get_page_id_for_block(conn, block_id)
    for ref in refs:
        INSERT OR IGNORE INTO links (source_block_id, source_page_id, target_title)
            VALUES (block_id, page_id, ref)

    rebuild_page_content(conn, page_id)

function move_block(conn, block_id, new_parent_id, new_order):
    """Move a block to a new parent and/or order. Update indent."""
    old_parent_id, old_order, page_id = get_block_position(conn, block_id)

    # Close gap at old position
    UPDATE blocks SET "order" = "order" - 1
        WHERE page_id = ? AND parent_id IS old_parent_id AND "order" > old_order

    # Open gap at new position
    UPDATE blocks SET "order" = "order" + 1
        WHERE page_id = ? AND parent_id IS new_parent_id AND "order" >= new_order

    # Move the block
    new_indent = compute_indent(conn, new_parent_id)
    UPDATE blocks SET parent_id = ?, "order" = ?, indent = ?
        WHERE id = block_id

    # Recursively update children's indent
    update_children_indent(conn, block_id, new_indent + 1)

    rebuild_page_content(conn, page_id)

function delete_block(conn, block_id):
    """Delete a block and its children (CASCADE). Close sibling gap."""
    parent_id, order, page_id = get_block_position(conn, block_id)

    DELETE FROM blocks WHERE id = ?  -- CASCADE deletes children + their links

    # Close gap
    UPDATE blocks SET "order" = "order" - 1
        WHERE page_id = ? AND parent_id IS parent_id AND "order" > order

    rebuild_page_content(conn, page_id)
```

### 7.2 Rebuild Page Content

```
function rebuild_page_content(conn, page_id):
    """Reconstruct pages.content from the block tree. Updates FTS via trigger."""
    blocks = get_block_tree(conn, page_id)  -- fetch full tree ordered (public function)
    content = render_blocks_to_markdown(blocks)  -- "- text\n    - child\n..."
    UPDATE pages SET content = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?
    -- FTS trigger fires automatically
```

### 7.3 Recent Pages

```
function record_page_view(conn, page_id):
    UPDATE pages SET last_viewed_at = CURRENT_TIMESTAMP WHERE id = ?

function get_recent_pages(conn, limit=20) -> list[Page]:
    SELECT id, title, updated_at, last_viewed_at
    FROM pages WHERE last_viewed_at IS NOT NULL
    ORDER BY last_viewed_at DESC LIMIT ?
```

### 7.4 Browse Query

```
function get_browse_list(conn, query=None) -> list[BrowseItem]:
    """All pages + hashtags with reference counts and last reference date."""
    -- Pages with backlink counts
    SELECT p.title, COUNT(DISTINCT l.id) as ref_count,
           MAX(src_p.updated_at) as last_ref_date, 'page' as item_type
    FROM pages p
    LEFT JOIN links l ON l.target_title = p.title
    LEFT JOIN blocks b ON l.source_block_id = b.id
    LEFT JOIN pages src_p ON b.page_id = src_p.id
    WHERE (? IS NULL OR p.title LIKE '%' || ? || '%')
    GROUP BY p.id

    UNION ALL

    -- Tags with reference counts
    SELECT t.tag as title, COUNT(DISTINCT t.page_id) as ref_count,
           MAX(p.updated_at) as last_ref_date, 'tag' as item_type
    FROM tags t
    JOIN pages p ON t.page_id = p.id
    WHERE (? IS NULL OR t.tag LIKE '%' || ? || '%')
    GROUP BY t.tag

    ORDER BY ref_count DESC
```

### 7.5 Autocomplete

```
function autocomplete_pages(conn, prefix, limit=10) -> list[str]:
    SELECT title FROM pages WHERE title LIKE ? || '%'
    ORDER BY title LIMIT ?
```

### 7.6 Daily Notes Pagination

```
function get_daily_notes(conn, before=None, limit=10) -> list[Page]:
    """Paginated daily notes, newest first. Filters by daily note title pattern."""
    -- Daily notes have titles matching "Month Dth, YYYY"
    -- Use application-side filtering since regex in SQL is limited
    SELECT * FROM pages ORDER BY created_at DESC

    -- Filter in Python using is_daily_note(title)
    -- Apply before/limit pagination
```

---

## 8. Phase 2: API Layer (`src/api/`)

### 8.1 Project Structure (Phase 2+)

```
src/
├── api/
│   ├── __init__.py
│   ├── app.py              # FastAPI app, CORS, lifespan
│   ├── deps.py             # dependency injection (db connection)
│   ├── models.py           # Pydantic request/response models
│   ├── routes_pages.py     # page + bookmark endpoints
│   ├── routes_blocks.py    # block CRUD endpoints
│   └── routes_query.py     # search, browse, daily notes, recent, autocomplete
```

### 8.2 Pydantic Models

```python
# Request models
class CreatePageRequest(BaseModel):
    title: str
    content: str = ""

class CreateBlockRequest(BaseModel):
    content: str = ""
    parent_id: int | None = None
    order: int = 0

class UpdateBlockRequest(BaseModel):
    content: str

class MoveBlockRequest(BaseModel):
    parent_id: int | None = None
    order: int

# Response models
class BlockResponse(BaseModel):
    id: int
    content: str
    indent: int
    order: int
    children: list["BlockResponse"] = []

class PageResponse(BaseModel):
    id: int
    title: str
    content: str
    bookmarked: bool
    blocks: list[BlockResponse]
    metadata: dict[str, str]
    created_at: str
    updated_at: str

class BacklinkResponse(BaseModel):
    source_page: str
    block_content: str
    children: list[BlockResponse]

class PageWithBacklinksResponse(BaseModel):
    page: PageResponse
    backlinks: list[BacklinkResponse]

class SearchResultResponse(BaseModel):
    id: int
    title: str
    snippet: str

class BrowseItemResponse(BaseModel):
    title: str
    ref_count: int
    last_ref_date: str | None
    item_type: str  # "page" or "tag"

class DailyNoteResponse(BaseModel):
    page: PageResponse
    is_today: bool
```

### 8.3 API Endpoints

```
# Pages
GET    /api/pages/{title}          → PageWithBacklinksResponse
POST   /api/pages                  → PageResponse
DELETE /api/pages/{page_id}        → 204

# Blocks (auto-save)
POST   /api/pages/{page_id}/blocks → BlockResponse
PUT    /api/blocks/{block_id}      → BlockResponse
PUT    /api/blocks/{block_id}/move → BlockResponse
DELETE /api/blocks/{block_id}      → 204

# Daily Notes
GET    /api/daily-notes?before=&limit=  → list[DailyNoteResponse]
POST   /api/daily-notes                 → PageResponse

# Search & Browse
GET    /api/search?q=              → list[SearchResultResponse]
GET    /api/browse?q=              → list[BrowseItemResponse]

# Bookmarks & Recent
PUT    /api/pages/{page_id}/bookmark → PageResponse
GET    /api/bookmarks              → list[PageResponse]
GET    /api/recent                 → list[PageResponse]

# Autocomplete
GET    /api/autocomplete?q=        → list[str]
```

### 8.4 Database Connection Lifecycle

```python
# FastAPI lifespan
@asynccontextmanager
async def lifespan(app: FastAPI):
    conn = init_db(DB_PATH)
    backup_on_startup(DB_PATH, BACKUP_DIR)
    app.state.db = conn
    yield
    conn.close()

# Dependency injection
def get_db(request: Request) -> sqlite3.Connection:
    return request.app.state.db
```

---

## 9. Phase 2: Test Plan (additions)

### 9.1 `tests/test_database.py` (new tests)

| Test | Operation | Assertion |
|------|-----------|-----------|
| `test_create_block` | create single block | block in DB with correct content/order |
| `test_create_block_shifts_siblings` | create block at order 1 with 3 existing | orders 1,2,3 become 2,3,4 |
| `test_update_block_content` | change block text | content updated, old links gone, new links present |
| `test_move_block_indent` | move block under new parent | parent_id and indent updated |
| `test_move_block_reorder` | move block to different order | sibling orders adjusted |
| `test_delete_block_cascades_children` | delete parent block | children and their links gone |
| `test_delete_block_closes_gap` | delete block at order 1 | siblings re-ordered |
| `test_rebuild_page_content` | modify blocks, rebuild | pages.content matches block tree |
| `test_record_page_view` | record view | last_viewed_at updated |
| `test_get_recent_pages` | view 3 pages | returned in most-recent-first order |
| `test_browse_list_pages` | create pages with links | ref counts correct |
| `test_browse_list_tags` | create pages with tags | tags appear with counts |
| `test_browse_list_filter` | filter by query | only matching items returned |
| `test_autocomplete_prefix` | prefix search | matching titles returned |
| `test_get_daily_notes_paginated` | create daily notes | returned newest first, respects limit |

### 9.2 `tests/test_api.py`

| Test | Endpoint | Assertion |
|------|----------|-----------|
| `test_create_page_api` | POST /api/pages | 201, page in response |
| `test_get_page_api` | GET /api/pages/{title} | page + backlinks returned |
| `test_delete_page_api` | DELETE /api/pages/{id} | 204, page gone |
| `test_create_block_api` | POST /api/pages/{id}/blocks | 201, block created |
| `test_update_block_api` | PUT /api/blocks/{id} | content updated |
| `test_move_block_api` | PUT /api/blocks/{id}/move | parent/order changed |
| `test_delete_block_api` | DELETE /api/blocks/{id} | 204, block gone |
| `test_search_api` | GET /api/search?q=python | results returned |
| `test_browse_api` | GET /api/browse | pages + tags with counts |
| `test_daily_notes_api` | GET /api/daily-notes | paginated daily notes |
| `test_create_daily_note_api` | POST /api/daily-notes | today's note created |
| `test_bookmark_toggle_api` | PUT /api/pages/{id}/bookmark | bookmark flipped |
| `test_recent_api` | GET /api/recent | recently viewed pages |
| `test_autocomplete_api` | GET /api/autocomplete?q=Py | matching titles |

### 9.3 `tests/test_api_integration.py`

| Test | Workflow | Assertion |
|------|----------|-----------|
| `test_create_page_then_edit_blocks` | create page → add block → edit block → verify page content rebuilt | content matches |
| `test_block_edit_updates_backlinks` | create 2 pages → edit block to add [[link]] → verify backlink appears | backlink present |
| `test_daily_notes_feed` | create 3 daily notes → paginate → verify order and limits | correct pagination |
| `test_auto_save_flow` | create block → update content → move → verify all persisted | state consistent |

---

## 10. Phase 2: Dependencies

```toml
[project]
requires-python = ">=3.11"
dependencies = ["fastapi", "uvicorn[standard]"]

[project.optional-dependencies]
dev = ["pytest", "ruff", "httpx"]  # httpx for FastAPI TestClient
```

---

## 11. Phase 2: Makefile Targets (additions)

```makefile
serve:          uvicorn src.api.app:app --reload --port 8000
test:           pytest tests/ -v
check:          lint + test
```
