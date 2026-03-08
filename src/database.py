"""SQLite schema, CRUD operations, and queries. No parser logic."""

import sqlite3
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT UNIQUE NOT NULL,
    content     TEXT NOT NULL DEFAULT '',
    bookmarked  BOOLEAN DEFAULT FALSE,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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
    return conn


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
        'SELECT id, content, indent FROM blocks WHERE parent_id = ? ORDER BY "order"',
        (block_id,),
    ).fetchall()
    result = []
    for child in children:
        result.append(
            {
                "content": child["content"],
                "indent": child["indent"],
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
