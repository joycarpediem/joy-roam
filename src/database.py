"""SQLite schema, CRUD operations, and queries. No parser logic."""

import sqlite3
from pathlib import Path

from src.parser import extract_references, is_daily_note

_SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           TEXT UNIQUE NOT NULL,
    content         TEXT NOT NULL DEFAULT '',
    bookmarked      BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_viewed_at  TIMESTAMP
);

CREATE TABLE IF NOT EXISTS blocks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id     INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    parent_id   INTEGER REFERENCES blocks(id) ON DELETE CASCADE,
    content     TEXT NOT NULL DEFAULT '',
    "order"     INTEGER NOT NULL,
    indent      INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_blocks_page ON blocks(page_id);
CREATE INDEX IF NOT EXISTS idx_blocks_parent ON blocks(parent_id);

CREATE TABLE IF NOT EXISTS links (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source_block_id INTEGER NOT NULL REFERENCES blocks(id) ON DELETE CASCADE,
    source_page_id  INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    target_title    TEXT NOT NULL,
    UNIQUE(source_block_id, target_title)
);

CREATE INDEX IF NOT EXISTS idx_links_target ON links(target_title);
CREATE INDEX IF NOT EXISTS idx_links_source_page ON links(source_page_id);
CREATE INDEX IF NOT EXISTS idx_links_source_block ON links(source_block_id);

CREATE TABLE IF NOT EXISTS tags (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    tag     TEXT NOT NULL,
    UNIQUE(page_id, tag)
);

CREATE INDEX IF NOT EXISTS idx_tags_tag ON tags(tag);

CREATE TABLE IF NOT EXISTS metadata (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    key     TEXT NOT NULL,
    value   TEXT NOT NULL,
    UNIQUE(page_id, key, value)
);

CREATE INDEX IF NOT EXISTS idx_metadata_key ON metadata(key);

CREATE TABLE IF NOT EXISTS page_revisions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id    INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    content    TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_revisions_page ON page_revisions(page_id);
"""

_FTS_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(
    title, content, tokenize='porter unicode61'
);
"""

_FTS_TRIGGERS = """
CREATE TRIGGER IF NOT EXISTS pages_fts_insert AFTER INSERT ON pages BEGIN
    INSERT INTO pages_fts (rowid, title, content) VALUES (new.id, new.title, new.content);
END;

CREATE TRIGGER IF NOT EXISTS pages_fts_update AFTER UPDATE ON pages BEGIN
    DELETE FROM pages_fts WHERE rowid = old.id;
    INSERT INTO pages_fts (rowid, title, content) VALUES (new.id, new.title, new.content);
END;

CREATE TRIGGER IF NOT EXISTS pages_fts_delete AFTER DELETE ON pages BEGIN
    DELETE FROM pages_fts WHERE rowid = old.id;
END;
"""


def init_db(db_path: str | Path) -> sqlite3.Connection:
    """Initialize database: create tables, enable WAL, run integrity check."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if str(db_path) != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA integrity_check")
    conn.executescript(_SCHEMA)
    conn.executescript(_FTS_SCHEMA)
    conn.executescript(_FTS_TRIGGERS)
    _migrate(conn)
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    """Apply schema migrations for existing databases."""
    # Add last_viewed_at column if missing (Phase 2 migration)
    columns = {
        row[1]
        for row in conn.execute("PRAGMA table_info(pages)").fetchall()
    }
    if "last_viewed_at" not in columns:
        conn.execute("ALTER TABLE pages ADD COLUMN last_viewed_at TIMESTAMP")
        conn.commit()


# --- Page CRUD ---


def insert_page(
    conn: sqlite3.Connection,
    title: str,
    content: str,
    bookmarked: bool = False,
) -> int:
    """Insert a new page. Returns page id."""
    cursor = conn.execute(
        "INSERT INTO pages (title, content, bookmarked) VALUES (?, ?, ?)",
        (title, content, bookmarked),
    )
    conn.commit()
    return cursor.lastrowid


def get_page(conn: sqlite3.Connection, title: str) -> sqlite3.Row | None:
    """Get a page by title. Returns None if not found."""
    return conn.execute(
        "SELECT * FROM pages WHERE title = ?", (title,)
    ).fetchone()


def update_page(conn: sqlite3.Connection, page_id: int, new_content: str) -> None:
    """Update page content. Saves old content as revision first."""
    conn.execute(
        "INSERT INTO page_revisions (page_id, content) "
        "SELECT id, content FROM pages WHERE id = ?",
        (page_id,),
    )
    conn.execute(
        "UPDATE pages SET content = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (new_content, page_id),
    )
    conn.commit()


def delete_page(conn: sqlite3.Connection, page_id: int) -> None:
    """Delete a page. CASCADE handles child rows."""
    conn.execute("DELETE FROM pages WHERE id = ?", (page_id,))
    conn.commit()


def toggle_bookmark(conn: sqlite3.Connection, page_id: int) -> None:
    """Toggle the bookmarked flag on a page."""
    conn.execute(
        "UPDATE pages SET bookmarked = NOT bookmarked WHERE id = ?", (page_id,)
    )
    conn.commit()


def get_bookmarked_pages(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Get all bookmarked pages, ordered by title."""
    return conn.execute(
        "SELECT * FROM pages WHERE bookmarked = 1 ORDER BY title"
    ).fetchall()


def delete_page_parsed_data(conn: sqlite3.Connection, page_id: int) -> None:
    """Delete all parsed data for a page: blocks (cascades links), tags, metadata.

    Does NOT delete the page itself.
    """
    conn.execute("DELETE FROM blocks WHERE page_id = ?", (page_id,))
    conn.execute("DELETE FROM tags WHERE page_id = ?", (page_id,))
    conn.execute("DELETE FROM metadata WHERE page_id = ?", (page_id,))
    conn.commit()


# --- Block operations ---


def insert_blocks(
    conn: sqlite3.Connection,
    page_id: int,
    blocks: list,
    parent_id: int | None = None,
) -> None:
    """Insert blocks and their links into the database. Recurses for children."""
    for block in blocks:
        cursor = conn.execute(
            'INSERT INTO blocks (page_id, parent_id, content, "order", indent) '
            "VALUES (?, ?, ?, ?, ?)",
            (page_id, parent_id, block.content, block.order, block.indent),
        )
        block_id = cursor.lastrowid

        for link_target in block.links:
            conn.execute(
                "INSERT OR IGNORE INTO links (source_block_id, source_page_id, target_title) "
                "VALUES (?, ?, ?)",
                (block_id, page_id, link_target),
            )

        if block.children:
            insert_blocks(conn, page_id, block.children, parent_id=block_id)

    if parent_id is None:
        conn.commit()


# --- Backlink queries ---


def _get_block_children(conn: sqlite3.Connection, block_id: int) -> list[dict]:
    """Recursively fetch all children of a block."""
    children = conn.execute(
        'SELECT id, content, indent, "order" FROM blocks WHERE parent_id = ? ORDER BY "order"',
        (block_id,),
    ).fetchall()
    result = []
    for child in children:
        result.append(
            {
                "id": child["id"],
                "content": child["content"],
                "indent": child["indent"],
                "order": child["order"],
                "children": _get_block_children(conn, child["id"]),
            }
        )
    return result


def get_backlinks(conn: sqlite3.Connection, target_title: str) -> list[dict]:
    """Get all blocks that link to target_title, with their child subtrees.

    Returns list of dicts with: source_page_title, block_content, children.
    """
    rows = conn.execute(
        "SELECT b.id, b.content, p.title as source_page_title "
        "FROM links l "
        "JOIN blocks b ON l.source_block_id = b.id "
        "JOIN pages p ON b.page_id = p.id "
        "WHERE l.target_title = ?",
        (target_title,),
    ).fetchall()

    results = []
    for row in rows:
        results.append(
            {
                "source_page_title": row["source_page_title"],
                "block_content": row["content"],
                "children": _get_block_children(conn, row["id"]),
            }
        )
    return results


# --- Tags ---


def insert_tags(conn: sqlite3.Connection, page_id: int, tags: list[str]) -> None:
    """Insert tags for a page. Duplicates are silently ignored."""
    for tag in tags:
        conn.execute(
            "INSERT OR IGNORE INTO tags (page_id, tag) VALUES (?, ?)",
            (page_id, tag),
        )
    conn.commit()


def get_pages_by_tag(conn: sqlite3.Connection, tag: str) -> list[sqlite3.Row]:
    """Get all pages with a given tag."""
    return conn.execute(
        "SELECT p.* FROM pages p "
        "JOIN tags t ON p.id = t.page_id "
        "WHERE t.tag = ? ORDER BY p.title",
        (tag,),
    ).fetchall()


# --- Metadata ---


def insert_metadata(
    conn: sqlite3.Connection, page_id: int, metadata: dict[str, str]
) -> None:
    """Insert metadata key-value pairs for a page."""
    for key, value in metadata.items():
        conn.execute(
            "INSERT OR IGNORE INTO metadata (page_id, key, value) VALUES (?, ?, ?)",
            (page_id, key, value),
        )
    conn.commit()


def get_metadata(conn: sqlite3.Connection, page_id: int) -> dict[str, str]:
    """Get metadata for a page as a dict."""
    rows = conn.execute(
        "SELECT key, value FROM metadata WHERE page_id = ?", (page_id,)
    ).fetchall()
    return {row["key"]: row["value"] for row in rows}


# --- Full-text search ---


def search(conn: sqlite3.Connection, query: str) -> list[sqlite3.Row]:
    """Search pages by content or title using FTS5."""
    return conn.execute(
        "SELECT p.id, p.title, snippet(pages_fts, 1, '<b>', '</b>', '...', 30) as snippet "
        "FROM pages_fts "
        "JOIN pages p ON pages_fts.rowid = p.id "
        "WHERE pages_fts MATCH ? "
        "ORDER BY rank",
        (query,),
    ).fetchall()


# --- Block-level CRUD (Phase 2) ---


def _compute_indent(conn: sqlite3.Connection, parent_id: int | None) -> int:
    """Compute indent level based on parent. Root blocks have indent 0."""
    if parent_id is None:
        return 0
    row = conn.execute("SELECT indent FROM blocks WHERE id = ?", (parent_id,)).fetchone()
    if row is None:
        return 0
    return row["indent"] + 1


def _get_block_position(
    conn: sqlite3.Connection, block_id: int
) -> tuple[int | None, int, int]:
    """Return (parent_id, order, page_id) for a block."""
    row = conn.execute(
        'SELECT parent_id, "order", page_id FROM blocks WHERE id = ?', (block_id,)
    ).fetchone()
    return row["parent_id"], row["order"], row["page_id"]


def create_block(
    conn: sqlite3.Connection,
    page_id: int,
    content: str,
    parent_id: int | None = None,
    order: int = 0,
) -> int:
    """Create a single block. Shifts siblings, extracts links, rebuilds page content."""
    indent = _compute_indent(conn, parent_id)

    # Shift siblings at >= this order position
    if parent_id is None:
        conn.execute(
            'UPDATE blocks SET "order" = "order" + 1 '
            'WHERE page_id = ? AND parent_id IS NULL AND "order" >= ?',
            (page_id, order),
        )
    else:
        conn.execute(
            'UPDATE blocks SET "order" = "order" + 1 '
            'WHERE page_id = ? AND parent_id = ? AND "order" >= ?',
            (page_id, parent_id, order),
        )

    cursor = conn.execute(
        'INSERT INTO blocks (page_id, parent_id, content, "order", indent) '
        "VALUES (?, ?, ?, ?, ?)",
        (page_id, parent_id, content, order, indent),
    )
    block_id = cursor.lastrowid

    # Extract and insert links
    refs = extract_references(content)
    for ref in refs:
        conn.execute(
            "INSERT OR IGNORE INTO links (source_block_id, source_page_id, target_title) "
            "VALUES (?, ?, ?)",
            (block_id, page_id, ref),
        )

    conn.commit()
    rebuild_page_content(conn, page_id)
    return block_id


def update_block_content(
    conn: sqlite3.Connection, block_id: int, new_content: str
) -> None:
    """Update a block's text. Re-extract links."""
    conn.execute("UPDATE blocks SET content = ? WHERE id = ?", (new_content, block_id))

    # Re-extract links: delete old, insert new
    conn.execute("DELETE FROM links WHERE source_block_id = ?", (block_id,))

    page_id = conn.execute(
        "SELECT page_id FROM blocks WHERE id = ?", (block_id,)
    ).fetchone()["page_id"]

    refs = extract_references(new_content)
    for ref in refs:
        conn.execute(
            "INSERT OR IGNORE INTO links (source_block_id, source_page_id, target_title) "
            "VALUES (?, ?, ?)",
            (block_id, page_id, ref),
        )

    conn.commit()
    rebuild_page_content(conn, page_id)


def move_block(
    conn: sqlite3.Connection,
    block_id: int,
    new_parent_id: int | None,
    new_order: int,
) -> None:
    """Move a block to a new parent and/or order. Update indent."""
    old_parent_id, old_order, page_id = _get_block_position(conn, block_id)

    # Close gap at old position
    if old_parent_id is None:
        conn.execute(
            'UPDATE blocks SET "order" = "order" - 1 '
            'WHERE page_id = ? AND parent_id IS NULL AND "order" > ?',
            (page_id, old_order),
        )
    else:
        conn.execute(
            'UPDATE blocks SET "order" = "order" - 1 '
            'WHERE page_id = ? AND parent_id = ? AND "order" > ?',
            (page_id, old_parent_id, old_order),
        )

    # Open gap at new position
    if new_parent_id is None:
        conn.execute(
            'UPDATE blocks SET "order" = "order" + 1 '
            'WHERE page_id = ? AND parent_id IS NULL AND "order" >= ?',
            (page_id, new_order),
        )
    else:
        conn.execute(
            'UPDATE blocks SET "order" = "order" + 1 '
            'WHERE page_id = ? AND parent_id = ? AND "order" >= ?',
            (page_id, new_parent_id, new_order),
        )

    # Move the block
    new_indent = _compute_indent(conn, new_parent_id)
    conn.execute(
        'UPDATE blocks SET parent_id = ?, "order" = ?, indent = ? WHERE id = ?',
        (new_parent_id, new_order, new_indent, block_id),
    )

    # Recursively update children's indent
    _update_children_indent(conn, block_id, new_indent + 1)

    conn.commit()
    rebuild_page_content(conn, page_id)


def _update_children_indent(
    conn: sqlite3.Connection, parent_id: int, indent: int
) -> None:
    """Recursively update indent for all children of a block."""
    children = conn.execute(
        "SELECT id FROM blocks WHERE parent_id = ?", (parent_id,)
    ).fetchall()
    for child in children:
        conn.execute(
            "UPDATE blocks SET indent = ? WHERE id = ?", (indent, child["id"])
        )
        _update_children_indent(conn, child["id"], indent + 1)


def delete_block(conn: sqlite3.Connection, block_id: int) -> None:
    """Delete a block and its children (CASCADE). Close sibling gap."""
    parent_id, order, page_id = _get_block_position(conn, block_id)

    conn.execute("DELETE FROM blocks WHERE id = ?", (block_id,))

    # Close gap
    if parent_id is None:
        conn.execute(
            'UPDATE blocks SET "order" = "order" - 1 '
            'WHERE page_id = ? AND parent_id IS NULL AND "order" > ?',
            (page_id, order),
        )
    else:
        conn.execute(
            'UPDATE blocks SET "order" = "order" - 1 '
            'WHERE page_id = ? AND parent_id = ? AND "order" > ?',
            (page_id, parent_id, order),
        )

    conn.commit()
    rebuild_page_content(conn, page_id)


def rebuild_page_content(conn: sqlite3.Connection, page_id: int) -> None:
    """Reconstruct pages.content from the block tree. Updates FTS via trigger."""
    blocks = get_block_tree(conn, page_id)
    content = _render_blocks_to_markdown(blocks)
    conn.execute(
        "UPDATE pages SET content = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (content, page_id),
    )
    conn.commit()


def get_block_tree(conn: sqlite3.Connection, page_id: int) -> list[dict]:
    """Fetch the full block tree for a page, ordered.

    Each node has: id, content, indent, order, children.
    Used by rebuild_page_content and API routes.
    """
    roots = conn.execute(
        'SELECT id, content, indent, "order" FROM blocks '
        'WHERE page_id = ? AND parent_id IS NULL ORDER BY "order"',
        (page_id,),
    ).fetchall()
    result = []
    for root in roots:
        result.append(
            {
                "id": root["id"],
                "content": root["content"],
                "indent": root["indent"],
                "order": root["order"],
                "children": _get_block_children(conn, root["id"]),
            }
        )
    return result


def _render_blocks_to_markdown(blocks: list[dict], indent: int = 0) -> str:
    """Render a block tree to markdown string."""
    lines = []
    for block in blocks:
        prefix = "    " * indent
        lines.append(f"{prefix}- {block['content']}")
        if block.get("children"):
            child_md = _render_blocks_to_markdown(block["children"], indent + 1)
            lines.append(child_md)
    return "\n".join(lines)


# --- Recent pages (Phase 2) ---


def record_page_view(conn: sqlite3.Connection, page_id: int) -> None:
    """Update last_viewed_at for a page."""
    conn.execute(
        "UPDATE pages SET last_viewed_at = CURRENT_TIMESTAMP WHERE id = ?",
        (page_id,),
    )
    conn.commit()


def get_recent_pages(
    conn: sqlite3.Connection, limit: int = 20
) -> list[sqlite3.Row]:
    """Get recently viewed pages, most recent first."""
    return conn.execute(
        "SELECT id, title, updated_at, last_viewed_at "
        "FROM pages WHERE last_viewed_at IS NOT NULL "
        "ORDER BY last_viewed_at DESC LIMIT ?",
        (limit,),
    ).fetchall()


# --- Browse query (Phase 2) ---


def get_browse_list(
    conn: sqlite3.Connection, query: str | None = None
) -> list[dict]:
    """All pages + hashtags with reference counts and last reference date."""
    results = []

    # Pages with backlink counts
    if query:
        page_rows = conn.execute(
            "SELECT p.id, p.title, COUNT(DISTINCT l.id) as ref_count, "
            "MAX(src_p.updated_at) as last_ref_date "
            "FROM pages p "
            "LEFT JOIN links l ON l.target_title = p.title "
            "LEFT JOIN blocks b ON l.source_block_id = b.id "
            "LEFT JOIN pages src_p ON b.page_id = src_p.id "
            "WHERE p.title LIKE '%' || ? || '%' "
            "GROUP BY p.id "
            "ORDER BY ref_count DESC",
            (query,),
        ).fetchall()
    else:
        page_rows = conn.execute(
            "SELECT p.id, p.title, COUNT(DISTINCT l.id) as ref_count, "
            "MAX(src_p.updated_at) as last_ref_date "
            "FROM pages p "
            "LEFT JOIN links l ON l.target_title = p.title "
            "LEFT JOIN blocks b ON l.source_block_id = b.id "
            "LEFT JOIN pages src_p ON b.page_id = src_p.id "
            "GROUP BY p.id "
            "ORDER BY ref_count DESC",
        ).fetchall()

    for row in page_rows:
        results.append(
            {
                "title": row["title"],
                "ref_count": row["ref_count"],
                "last_ref_date": row["last_ref_date"],
                "item_type": "page",
            }
        )

    # Tags with reference counts
    if query:
        tag_rows = conn.execute(
            "SELECT t.tag as title, COUNT(DISTINCT t.page_id) as ref_count, "
            "MAX(p.updated_at) as last_ref_date "
            "FROM tags t "
            "JOIN pages p ON t.page_id = p.id "
            "WHERE t.tag LIKE '%' || ? || '%' "
            "GROUP BY t.tag "
            "ORDER BY ref_count DESC",
            (query,),
        ).fetchall()
    else:
        tag_rows = conn.execute(
            "SELECT t.tag as title, COUNT(DISTINCT t.page_id) as ref_count, "
            "MAX(p.updated_at) as last_ref_date "
            "FROM tags t "
            "JOIN pages p ON t.page_id = p.id "
            "GROUP BY t.tag "
            "ORDER BY ref_count DESC",
        ).fetchall()

    for row in tag_rows:
        results.append(
            {
                "title": row["title"],
                "ref_count": row["ref_count"],
                "last_ref_date": row["last_ref_date"],
                "item_type": "tag",
            }
        )

    return results


# --- Autocomplete (Phase 2) ---


def autocomplete_pages(
    conn: sqlite3.Connection, prefix: str, limit: int = 10
) -> list[str]:
    """Return page titles matching the given prefix."""
    rows = conn.execute(
        "SELECT title FROM pages WHERE title LIKE ? || '%' ORDER BY title LIMIT ?",
        (prefix, limit),
    ).fetchall()
    return [row["title"] for row in rows]


# --- Daily notes pagination (Phase 2) ---


def _parse_daily_note_date(title: str):
    """Parse a daily note title to a date for sorting. Returns None if not a daily note."""
    import re
    from datetime import datetime

    pattern = r"^(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})(st|nd|rd|th),\s+(\d{4})$"
    match = re.match(pattern, title)
    if not match:
        return None
    month_str, day_str, _, year_str = match.groups()
    try:
        return datetime.strptime(f"{month_str} {day_str} {year_str}", "%B %d %Y")
    except ValueError:
        return None


def get_daily_notes(
    conn: sqlite3.Connection,
    before: str | None = None,
    limit: int = 10,
) -> list[sqlite3.Row]:
    """Paginated daily notes, newest first. Filters by daily note title pattern."""
    rows = conn.execute("SELECT * FROM pages ORDER BY created_at DESC").fetchall()

    # Filter to daily notes only
    daily_notes = []
    for row in rows:
        if is_daily_note(row["title"]):
            daily_notes.append(row)

    # Sort by parsed date descending
    daily_notes.sort(key=lambda r: _parse_daily_note_date(r["title"]) or 0, reverse=True)

    # Apply before cursor
    if before is not None:
        before_date = _parse_daily_note_date(before)
        if before_date:
            daily_notes = [
                n for n in daily_notes
                if (_parse_daily_note_date(n["title"]) or 0) < before_date
            ]

    return daily_notes[:limit]
