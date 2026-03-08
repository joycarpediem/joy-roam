"""High-level page service combining parser + database.

This is the ONLY module that imports both parser and database.
"""

import sqlite3

from src.database import (
    delete_page as db_delete_page,
    get_backlinks,
    get_page,
    insert_blocks,
    insert_metadata,
    insert_page,
    insert_tags,
    update_page as db_update_page,
)
from src.parser import parse_page


def create_page(conn: sqlite3.Connection, title: str, content: str) -> int:
    """Create a page: insert page, parse content, store blocks/links/tags/metadata.

    All operations happen in one transaction.
    """
    page_id = insert_page(conn, title, content)
    parsed = parse_page(title, content)
    insert_blocks(conn, page_id, parsed.blocks)
    insert_tags(conn, page_id, parsed.tags)
    insert_metadata(conn, page_id, parsed.metadata)
    return page_id


def update_page(conn: sqlite3.Connection, page_id: int, new_content: str) -> None:
    """Update a page: save revision, delete old parsed data, re-parse and re-insert.

    All operations happen in one transaction.
    """
    # Save revision and update content
    db_update_page(conn, page_id, new_content)

    # Delete old blocks (cascade deletes links), tags, metadata
    conn.execute("DELETE FROM blocks WHERE page_id = ?", (page_id,))
    conn.execute("DELETE FROM tags WHERE page_id = ?", (page_id,))
    conn.execute("DELETE FROM metadata WHERE page_id = ?", (page_id,))

    # Re-parse and re-insert
    title = conn.execute(
        "SELECT title FROM pages WHERE id = ?", (page_id,)
    ).fetchone()["title"]
    parsed = parse_page(title, new_content)
    insert_blocks(conn, page_id, parsed.blocks)
    insert_tags(conn, page_id, parsed.tags)
    insert_metadata(conn, page_id, parsed.metadata)


def delete_page(conn: sqlite3.Connection, page_id: int) -> None:
    """Delete a page. CASCADE handles blocks, links, tags, metadata. FTS trigger handles cleanup."""
    db_delete_page(conn, page_id)


def get_page_with_backlinks(conn: sqlite3.Connection, title: str) -> dict:
    """Get a page and all blocks that link to it."""
    page = get_page(conn, title)
    backlinks = get_backlinks(conn, title)
    return {"page": page, "backlinks": backlinks}
