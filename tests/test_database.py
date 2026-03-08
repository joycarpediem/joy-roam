"""Tests for src/database.py — schema, page CRUD, blocks, links, backlinks."""

import sqlite3

import pytest

from src.database import (
    delete_page,
    get_backlinks,
    get_bookmarked_pages,
    get_metadata,
    get_page,
    get_pages_by_tag,
    init_db,
    insert_blocks,
    insert_metadata,
    insert_page,
    insert_tags,
    search,
    toggle_bookmark,
    update_page,
)
from src.parser import parse_blocks


@pytest.fixture
def db():
    """In-memory SQLite database for testing."""
    conn = init_db(":memory:")
    yield conn
    conn.close()


class TestInitDb:
    def test_tables_exist(self, db):
        """All expected tables are created."""
        cursor = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
        tables = {row[0] for row in cursor.fetchall()}
        assert "pages" in tables
        assert "blocks" in tables
        assert "links" in tables
        assert "tags" in tables
        assert "metadata" in tables
        assert "page_revisions" in tables
        assert "pages_fts" in tables

    def test_wal_mode(self):
        """WAL mode is enabled (skip for :memory: — test with file)."""
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            conn = init_db(db_path)
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
            conn.close()
            assert mode == "wal"

    def test_foreign_keys_enabled(self, db):
        fk = db.execute("PRAGMA foreign_keys").fetchone()[0]
        assert fk == 1

    def test_integrity_check(self, db):
        """Integrity check passes on fresh DB."""
        result = db.execute("PRAGMA integrity_check").fetchone()[0]
        assert result == "ok"


class TestPageCrud:
    def test_insert_and_get(self, db):
        page_id = insert_page(db, "Python", "- Notes about Python")
        assert page_id > 0
        page = get_page(db, "Python")
        assert page is not None
        assert page["title"] == "Python"
        assert page["content"] == "- Notes about Python"

    def test_insert_duplicate_title_raises(self, db):
        insert_page(db, "Python", "content")
        with pytest.raises(sqlite3.IntegrityError):
            insert_page(db, "Python", "different content")

    def test_get_page_not_found(self, db):
        assert get_page(db, "NonExistent") is None

    def test_update_page_creates_revision(self, db):
        page_id = insert_page(db, "Python", "old content")
        update_page(db, page_id, "new content")

        # Check revision saved
        rev = db.execute(
            "SELECT content FROM page_revisions WHERE page_id = ?", (page_id,)
        ).fetchone()
        assert rev is not None
        assert rev[0] == "old content"

        # Check page updated
        page = get_page(db, "Python")
        assert page["content"] == "new content"

    def test_update_page_multiple_revisions(self, db):
        page_id = insert_page(db, "Python", "v1")
        update_page(db, page_id, "v2")
        update_page(db, page_id, "v3")

        revs = db.execute(
            "SELECT content FROM page_revisions WHERE page_id = ? ORDER BY created_at",
            (page_id,),
        ).fetchall()
        assert len(revs) == 2
        assert revs[0][0] == "v1"
        assert revs[1][0] == "v2"

    def test_delete_page(self, db):
        page_id = insert_page(db, "Python", "content")
        delete_page(db, page_id)
        assert get_page(db, "Python") is None

    def test_toggle_bookmark(self, db):
        page_id = insert_page(db, "Python", "content")
        page = get_page(db, "Python")
        assert page["bookmarked"] == 0

        toggle_bookmark(db, page_id)
        page = get_page(db, "Python")
        assert page["bookmarked"] == 1

        toggle_bookmark(db, page_id)
        page = get_page(db, "Python")
        assert page["bookmarked"] == 0

    def test_get_bookmarked_pages(self, db):
        insert_page(db, "Python", "content")
        id2 = insert_page(db, "SQLite", "content")
        insert_page(db, "Rust", "content")
        toggle_bookmark(db, id2)

        bookmarked = get_bookmarked_pages(db)
        assert len(bookmarked) == 1
        assert bookmarked[0]["title"] == "SQLite"


class TestFtsTriggers:
    def test_fts_populated_on_insert(self, db):
        """FTS trigger fires on page insert."""
        insert_page(db, "Python", "Learn about snakes")
        results = db.execute(
            "SELECT title FROM pages_fts WHERE pages_fts MATCH 'snakes'"
        ).fetchall()
        assert len(results) == 1
        assert results[0][0] == "Python"

    def test_fts_updated_on_page_update(self, db):
        """FTS trigger fires on page update."""
        page_id = insert_page(db, "Python", "old content")
        update_page(db, page_id, "new searchable content")

        # Old content not found
        old = db.execute(
            "SELECT title FROM pages_fts WHERE pages_fts MATCH 'old'"
        ).fetchall()
        assert len(old) == 0

        # New content found
        new = db.execute(
            "SELECT title FROM pages_fts WHERE pages_fts MATCH 'searchable'"
        ).fetchall()
        assert len(new) == 1

    def test_fts_cleaned_on_delete(self, db):
        """FTS trigger fires on page delete."""
        page_id = insert_page(db, "Python", "content here")
        delete_page(db, page_id)
        results = db.execute(
            "SELECT title FROM pages_fts WHERE pages_fts MATCH 'content'"
        ).fetchall()
        assert len(results) == 0


class TestBlocksAndLinks:
    def test_insert_blocks(self, db):
        """Blocks stored with correct parent-child relationships."""
        page_id = insert_page(db, "Python", "- Parent\n    - Child")
        blocks = parse_blocks(["- Parent", "    - Child"])
        insert_blocks(db, page_id, blocks)

        rows = db.execute(
            "SELECT content, parent_id, indent FROM blocks WHERE page_id = ? "
            'ORDER BY "order"',
            (page_id,),
        ).fetchall()
        assert len(rows) == 2
        assert rows[0]["content"] == "Parent"
        assert rows[0]["parent_id"] is None
        assert rows[0]["indent"] == 0
        assert rows[1]["content"] == "Child"
        assert rows[1]["parent_id"] is not None
        assert rows[1]["indent"] == 1

    def test_insert_blocks_with_links(self, db):
        """Links table populated from block content."""
        page_id = insert_page(db, "Daily", "- Talked about [[Python]] and [[SQLite]]")
        blocks = parse_blocks(["- Talked about [[Python]] and [[SQLite]]"])
        insert_blocks(db, page_id, blocks)

        links = db.execute(
            "SELECT target_title FROM links WHERE source_page_id = ? ORDER BY target_title",
            (page_id,),
        ).fetchall()
        assert len(links) == 2
        assert links[0]["target_title"] == "Python"
        assert links[1]["target_title"] == "SQLite"

    def test_delete_page_cascades_blocks_links(self, db):
        """Deleting a page cascades to blocks and links."""
        page_id = insert_page(db, "Daily", "- About [[Python]]")
        blocks = parse_blocks(["- About [[Python]]"])
        insert_blocks(db, page_id, blocks)

        delete_page(db, page_id)

        blocks_left = db.execute("SELECT * FROM blocks").fetchall()
        links_left = db.execute("SELECT * FROM links").fetchall()
        assert len(blocks_left) == 0
        assert len(links_left) == 0


class TestBacklinks:
    def _setup_pages(self, db):
        """Create test pages with cross-references."""
        # Page 1: daily note mentioning Python and Iran
        p1 = insert_page(db, "Nov 1st, 2021", "- About [[Python]]\n- About [[Iran]]")
        blocks1 = parse_blocks(["- About [[Python]]", "- About [[Iran]]"])
        insert_blocks(db, p1, blocks1)

        # Page 2: another daily note mentioning Python
        p2 = insert_page(db, "Nov 2nd, 2021", "- More [[Python]] work")
        blocks2 = parse_blocks(["- More [[Python]] work"])
        insert_blocks(db, p2, blocks2)

        # Page 3: mentions Python with children
        p3 = insert_page(
            db,
            "Nov 3rd, 2021",
            "- [[Python]] project\n    - Refactored parser\n    - Fixed bugs",
        )
        blocks3 = parse_blocks(
            ["- [[Python]] project", "    - Refactored parser", "    - Fixed bugs"]
        )
        insert_blocks(db, p3, blocks3)

        return p1, p2, p3

    def test_backlinks_returns_correct_blocks(self, db):
        """Querying Python returns blocks that reference it."""
        self._setup_pages(db)
        backlinks = get_backlinks(db, "Python")
        assert len(backlinks) == 3  # 3 blocks reference Python

    def test_backlinks_includes_children(self, db):
        """Backlink blocks include their child subtrees."""
        self._setup_pages(db)
        backlinks = get_backlinks(db, "Python")

        # Find the one from page 3 that has children
        with_children = [bl for bl in backlinks if bl["children"]]
        assert len(with_children) == 1
        assert len(with_children[0]["children"]) == 2

    def test_backlinks_multiple_sources(self, db):
        """Multiple pages linking to same target all returned."""
        self._setup_pages(db)
        backlinks = get_backlinks(db, "Python")
        source_pages = {bl["source_page_title"] for bl in backlinks}
        assert "Nov 1st, 2021" in source_pages
        assert "Nov 2nd, 2021" in source_pages
        assert "Nov 3rd, 2021" in source_pages

    def test_backlinks_excludes_unrelated(self, db):
        """Querying Python doesn't return Iran block."""
        self._setup_pages(db)
        backlinks = get_backlinks(db, "Python")
        contents = [bl["block_content"] for bl in backlinks]
        assert all("Iran" not in c for c in contents)

    def test_backlinks_nonexistent_target(self, db):
        """Querying a page that nobody links to returns empty."""
        self._setup_pages(db)
        assert get_backlinks(db, "Rust") == []


class TestTags:
    def test_insert_tags(self, db):
        page_id = insert_page(db, "Python", "content")
        insert_tags(db, page_id, ["books", "MyThesis"])
        rows = db.execute(
            "SELECT tag FROM tags WHERE page_id = ? ORDER BY tag", (page_id,)
        ).fetchall()
        assert [r["tag"] for r in rows] == ["MyThesis", "books"]

    def test_get_pages_by_tag(self, db):
        p1 = insert_page(db, "Python", "content")
        p2 = insert_page(db, "SQLite", "content")
        insert_page(db, "Rust", "content")
        insert_tags(db, p1, ["books"])
        insert_tags(db, p2, ["books"])

        pages = get_pages_by_tag(db, "books")
        titles = {p["title"] for p in pages}
        assert titles == {"Python", "SQLite"}

    def test_duplicate_tag_ignored(self, db):
        page_id = insert_page(db, "Python", "content")
        insert_tags(db, page_id, ["books"])
        insert_tags(db, page_id, ["books"])  # no error
        rows = db.execute(
            "SELECT tag FROM tags WHERE page_id = ?", (page_id,)
        ).fetchall()
        assert len(rows) == 1


class TestMetadata:
    def test_insert_metadata(self, db):
        page_id = insert_page(db, "Highlights", "content")
        insert_metadata(db, page_id, {"Author": "Someone", "Category": "#books"})
        result = get_metadata(db, page_id)
        assert result == {"Author": "Someone", "Category": "#books"}

    def test_get_metadata_empty(self, db):
        page_id = insert_page(db, "Python", "content")
        assert get_metadata(db, page_id) == {}


class TestSearch:
    def test_fts_search_by_content(self, db):
        insert_page(db, "Python", "Learn about snake programming")
        insert_page(db, "SQLite", "Database engine")
        results = search(db, "snake")
        assert len(results) == 1
        assert results[0]["title"] == "Python"

    def test_fts_search_by_title(self, db):
        insert_page(db, "Python", "some content")
        results = search(db, "Python")
        assert len(results) == 1

    def test_fts_no_results(self, db):
        insert_page(db, "Python", "content")
        assert search(db, "xyzzyfoobar") == []

    def test_fts_sync_on_update(self, db):
        """Updated content is searchable (trigger fires automatically)."""
        page_id = insert_page(db, "Python", "old stuff")
        update_page(db, page_id, "new searchable stuff")
        assert len(search(db, "searchable")) == 1
        assert len(search(db, "old")) == 0
