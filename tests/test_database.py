"""Tests for src/database.py — schema, page CRUD, blocks, links, backlinks."""

import sqlite3

import pytest

from src.database import (
    autocomplete_pages,
    create_block,
    delete_block,
    delete_page,
    get_backlinks,
    get_bookmarked_pages,
    get_browse_list,
    get_daily_notes,
    get_metadata,
    get_page,
    get_pages_by_tag,
    get_recent_pages,
    init_db,
    insert_blocks,
    insert_metadata,
    insert_page,
    insert_tags,
    move_block,
    record_page_view,
    search,
    toggle_bookmark,
    update_block_content,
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


class TestBlockCrud:
    """Phase 2: block-level CRUD operations."""

    def test_create_block(self, db):
        """Single block created with correct content and order."""
        page_id = insert_page(db, "Python", "")
        block_id = create_block(db, page_id, "First block", parent_id=None, order=0)
        assert block_id > 0

        row = db.execute(
            'SELECT content, "order", indent, parent_id FROM blocks WHERE id = ?',
            (block_id,),
        ).fetchone()
        assert row["content"] == "First block"
        assert row["order"] == 0
        assert row["indent"] == 0
        assert row["parent_id"] is None

    def test_create_block_shifts_siblings(self, db):
        """Inserting at order 1 shifts existing siblings at order >= 1."""
        page_id = insert_page(db, "Python", "")
        id0 = create_block(db, page_id, "Block 0", parent_id=None, order=0)
        id1 = create_block(db, page_id, "Block 1", parent_id=None, order=1)
        id2 = create_block(db, page_id, "Block 2", parent_id=None, order=2)

        # Insert new block at order 1 — should shift blocks 1 and 2
        new_id = create_block(db, page_id, "Inserted", parent_id=None, order=1)

        rows = db.execute(
            'SELECT id, "order" FROM blocks WHERE page_id = ? AND parent_id IS NULL '
            'ORDER BY "order"',
            (page_id,),
        ).fetchall()
        order_map = {r["id"]: r["order"] for r in rows}
        assert order_map[id0] == 0
        assert order_map[new_id] == 1
        assert order_map[id1] == 2
        assert order_map[id2] == 3

    def test_create_block_extracts_links(self, db):
        """Block creation extracts links from content."""
        page_id = insert_page(db, "Daily", "")
        block_id = create_block(
            db, page_id, "Learned about [[Python]] and #books", parent_id=None, order=0
        )

        links = db.execute(
            "SELECT target_title FROM links WHERE source_block_id = ? ORDER BY target_title",
            (block_id,),
        ).fetchall()
        targets = [row["target_title"] for row in links]
        assert "Python" in targets
        assert "books" in targets

    def test_create_block_with_parent(self, db):
        """Child block has correct parent_id and indent."""
        page_id = insert_page(db, "Python", "")
        parent_id = create_block(db, page_id, "Parent", parent_id=None, order=0)
        child_id = create_block(db, page_id, "Child", parent_id=parent_id, order=0)

        row = db.execute(
            'SELECT parent_id, indent FROM blocks WHERE id = ?', (child_id,)
        ).fetchone()
        assert row["parent_id"] == parent_id
        assert row["indent"] == 1

    def test_update_block_content(self, db):
        """Content updated, old links removed, new links inserted."""
        page_id = insert_page(db, "Daily", "")
        block_id = create_block(
            db, page_id, "About [[Python]]", parent_id=None, order=0
        )

        # Verify initial link
        links = db.execute(
            "SELECT target_title FROM links WHERE source_block_id = ?", (block_id,)
        ).fetchall()
        assert len(links) == 1
        assert links[0]["target_title"] == "Python"

        # Update content — remove Python link, add SQLite link
        update_block_content(db, block_id, "About [[SQLite]] now")

        row = db.execute(
            "SELECT content FROM blocks WHERE id = ?", (block_id,)
        ).fetchone()
        assert row["content"] == "About [[SQLite]] now"

        links = db.execute(
            "SELECT target_title FROM links WHERE source_block_id = ?", (block_id,)
        ).fetchall()
        assert len(links) == 1
        assert links[0]["target_title"] == "SQLite"

    def test_move_block_indent(self, db):
        """Block moved under new parent, indent updated."""
        page_id = insert_page(db, "Python", "")
        b1 = create_block(db, page_id, "Block 1", parent_id=None, order=0)
        b2 = create_block(db, page_id, "Block 2", parent_id=None, order=1)

        # Move b2 under b1 at order 0
        move_block(db, b2, new_parent_id=b1, new_order=0)

        row = db.execute(
            'SELECT parent_id, indent, "order" FROM blocks WHERE id = ?', (b2,)
        ).fetchone()
        assert row["parent_id"] == b1
        assert row["indent"] == 1
        assert row["order"] == 0

    def test_move_block_reorder(self, db):
        """Block moved to different order, sibling orders adjusted."""
        page_id = insert_page(db, "Python", "")
        b0 = create_block(db, page_id, "Block 0", parent_id=None, order=0)
        b1 = create_block(db, page_id, "Block 1", parent_id=None, order=1)
        b2 = create_block(db, page_id, "Block 2", parent_id=None, order=2)

        # Move b2 to order 0 (same parent: None)
        move_block(db, b2, new_parent_id=None, new_order=0)

        rows = db.execute(
            'SELECT id, "order" FROM blocks WHERE page_id = ? AND parent_id IS NULL '
            'ORDER BY "order"',
            (page_id,),
        ).fetchall()
        order_map = {r["id"]: r["order"] for r in rows}
        assert order_map[b2] == 0
        assert order_map[b0] == 1
        assert order_map[b1] == 2

    def test_delete_block_cascades_children(self, db):
        """Deleting parent removes children and their links."""
        page_id = insert_page(db, "Python", "")
        parent_id = create_block(db, page_id, "Parent", parent_id=None, order=0)
        create_block(
            db, page_id, "Child with [[Link]]", parent_id=parent_id, order=0
        )

        delete_block(db, parent_id)

        # Both blocks gone
        blocks = db.execute(
            "SELECT id FROM blocks WHERE page_id = ?", (page_id,)
        ).fetchall()
        assert len(blocks) == 0

        # Links gone too
        links = db.execute("SELECT id FROM links").fetchall()
        assert len(links) == 0

    def test_delete_block_closes_gap(self, db):
        """Sibling orders re-packed after deletion."""
        page_id = insert_page(db, "Python", "")
        b0 = create_block(db, page_id, "Block 0", parent_id=None, order=0)
        b1 = create_block(db, page_id, "Block 1", parent_id=None, order=1)
        b2 = create_block(db, page_id, "Block 2", parent_id=None, order=2)

        delete_block(db, b1)

        rows = db.execute(
            'SELECT id, "order" FROM blocks WHERE page_id = ? AND parent_id IS NULL '
            'ORDER BY "order"',
            (page_id,),
        ).fetchall()
        order_map = {r["id"]: r["order"] for r in rows}
        assert order_map[b0] == 0
        assert order_map[b2] == 1

    def test_rebuild_page_content(self, db):
        """pages.content reconstructed from block tree."""
        page_id = insert_page(db, "Python", "")
        parent_id = create_block(db, page_id, "Parent block", parent_id=None, order=0)
        create_block(db, page_id, "Child block", parent_id=parent_id, order=0)
        create_block(db, page_id, "Second top", parent_id=None, order=1)

        page = get_page(db, "Python")
        content = page["content"]
        assert "- Parent block" in content
        assert "    - Child block" in content
        assert "- Second top" in content

    def test_rebuild_page_content_updates_fts(self, db):
        """FTS searchable after rebuild."""
        page_id = insert_page(db, "Python", "")
        create_block(db, page_id, "quantum computing rocks", parent_id=None, order=0)

        results = search(db, "quantum")
        assert len(results) == 1
        assert results[0]["title"] == "Python"


class TestRecentPages:
    """P2-4: last_viewed_at, record_page_view, get_recent_pages."""

    def test_last_viewed_at_column_exists(self, db):
        """Schema has the last_viewed_at column."""
        insert_page(db, "Python", "content")
        page = get_page(db, "Python")
        assert page["last_viewed_at"] is None

    def test_record_page_view(self, db):
        """last_viewed_at is updated after recording a view."""
        page_id = insert_page(db, "Python", "content")
        record_page_view(db, page_id)
        page = get_page(db, "Python")
        assert page["last_viewed_at"] is not None

    def test_get_recent_pages(self, db):
        """Returns pages in most-recent-viewed-first order."""
        p1 = insert_page(db, "Python", "content")
        p2 = insert_page(db, "SQLite", "content")
        p3 = insert_page(db, "Rust", "content")

        # Use explicit timestamps to ensure ordering
        db.execute(
            "UPDATE pages SET last_viewed_at = '2024-01-01 10:00:00' WHERE id = ?",
            (p1,),
        )
        db.execute(
            "UPDATE pages SET last_viewed_at = '2024-01-01 11:00:00' WHERE id = ?",
            (p3,),
        )
        db.execute(
            "UPDATE pages SET last_viewed_at = '2024-01-01 12:00:00' WHERE id = ?",
            (p2,),
        )
        db.commit()

        recent = get_recent_pages(db, limit=10)
        titles = [r["title"] for r in recent]
        assert titles == ["SQLite", "Rust", "Python"]

    def test_get_recent_pages_excludes_unviewed(self, db):
        """Pages with NULL last_viewed_at are excluded."""
        p1 = insert_page(db, "Python", "content")
        insert_page(db, "SQLite", "content")  # never viewed

        record_page_view(db, p1)

        recent = get_recent_pages(db, limit=10)
        assert len(recent) == 1
        assert recent[0]["title"] == "Python"


class TestBrowseQuery:
    """P2-5: get_browse_list — pages + tags with reference counts."""

    def test_browse_list_pages_with_counts(self, db):
        """Pages returned with correct backlink counts."""
        p1 = insert_page(db, "Python", "- About Python")
        blocks1 = parse_blocks(["- About [[Python]]"])
        insert_blocks(db, p1, blocks1)

        p2 = insert_page(db, "Daily", "- More [[Python]]")
        blocks2 = parse_blocks(["- More [[Python]]"])
        insert_blocks(db, p2, blocks2)

        # Python page itself exists
        insert_page(db, "Target", "")

        browse = get_browse_list(db)
        # Find Python in results
        python_items = [b for b in browse if b["title"] == "Python"]
        assert len(python_items) >= 1
        python_item = python_items[0]
        assert python_item["ref_count"] == 2  # 2 blocks link to Python

    def test_browse_list_tags_with_counts(self, db):
        """Tags returned with correct page counts."""
        p1 = insert_page(db, "Page1", "content")
        p2 = insert_page(db, "Page2", "content")
        insert_tags(db, p1, ["books"])
        insert_tags(db, p2, ["books"])

        browse = get_browse_list(db)
        tag_items = [b for b in browse if b["item_type"] == "tag" and b["title"] == "books"]
        assert len(tag_items) == 1
        assert tag_items[0]["ref_count"] == 2

    def test_browse_list_filter(self, db):
        """Text filter narrows results."""
        insert_page(db, "Python", "content")
        insert_page(db, "SQLite", "content")

        browse = get_browse_list(db, query="Pyth")
        titles = [b["title"] for b in browse]
        assert "Python" in titles
        assert "SQLite" not in titles

    def test_browse_list_combined(self, db):
        """Pages and tags in one result set."""
        p1 = insert_page(db, "Python", "content")
        insert_tags(db, p1, ["programming"])

        browse = get_browse_list(db)
        types = {b["item_type"] for b in browse}
        assert "page" in types
        assert "tag" in types


class TestAutocomplete:
    """P2-6: autocomplete_pages."""

    def test_autocomplete_prefix_match(self, db):
        """Returns matching titles."""
        insert_page(db, "Python", "content")
        insert_page(db, "PyTorch", "content")
        insert_page(db, "SQLite", "content")

        results = autocomplete_pages(db, "Py")
        assert "Python" in results
        assert "PyTorch" in results
        assert "SQLite" not in results

    def test_autocomplete_no_match(self, db):
        """Returns empty list for no matches."""
        insert_page(db, "Python", "content")
        assert autocomplete_pages(db, "Xyz") == []

    def test_autocomplete_limit(self, db):
        """Respects limit parameter."""
        for i in range(20):
            insert_page(db, f"Page{i:02d}", "content")
        results = autocomplete_pages(db, "Page", limit=5)
        assert len(results) == 5


class TestDailyNotes:
    """P2-6: get_daily_notes — paginated daily notes."""

    def test_get_daily_notes_order(self, db):
        """Newest daily notes first."""
        insert_page(db, "November 1st, 2021", "- Day 1")
        insert_page(db, "November 3rd, 2021", "- Day 3")
        insert_page(db, "November 2nd, 2021", "- Day 2")

        notes = get_daily_notes(db, limit=10)
        titles = [n["title"] for n in notes]
        # Should be sorted by date descending
        assert titles[0] == "November 3rd, 2021"
        assert titles[-1] == "November 1st, 2021"

    def test_get_daily_notes_pagination(self, db):
        """before parameter filters correctly."""
        insert_page(db, "November 1st, 2021", "- Day 1")
        insert_page(db, "November 2nd, 2021", "- Day 2")
        insert_page(db, "November 3rd, 2021", "- Day 3")

        # Get first page
        notes = get_daily_notes(db, limit=2)
        assert len(notes) == 2

        # Get next page using last title as cursor
        last_title = notes[-1]["title"]
        more = get_daily_notes(db, before=last_title, limit=2)
        assert len(more) >= 1
        # Should not overlap
        first_titles = {n["title"] for n in notes}
        for note in more:
            assert note["title"] not in first_titles

    def test_get_daily_notes_excludes_non_daily(self, db):
        """Topic pages not included."""
        insert_page(db, "Python", "- Notes")
        insert_page(db, "November 1st, 2021", "- Day 1")

        notes = get_daily_notes(db, limit=10)
        titles = [n["title"] for n in notes]
        assert "Python" not in titles
        assert "November 1st, 2021" in titles
