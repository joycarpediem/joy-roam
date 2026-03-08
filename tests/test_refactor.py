"""Tests for refactoring — shared utilities and fixture consolidation.

- get_block_tree() in database.py (replaces 3 duplicate implementations)
- delete_page_parsed_data() in database.py (replaces raw SQL in pages.py)
- conftest.py db fixture uses init_db(":memory:")
"""

import sqlite3

from src.database import (
    create_block,
    insert_blocks,
    insert_page,
    insert_tags,
    insert_metadata,
)
from src.parser import parse_blocks


class TestGetBlockTree:
    """Test get_block_tree() — a new public function in database.py.

    Should return the full block tree for a page with id, content, indent,
    order, and children fields. This replaces:
    1. _get_blocks_tree() in database.py (no id/order)
    2. _get_page_blocks() in routes_pages.py (returns BlockResponse)
    3. _get_block_response() in routes_blocks.py (single block + children)
    """

    def test_get_block_tree_exists(self):
        """get_block_tree is importable from database module."""
        from src.database import get_block_tree  # noqa: F401

    def test_get_block_tree_returns_roots(self, db):
        """Returns top-level blocks for a page."""
        from src.database import get_block_tree

        page_id = insert_page(db, "Python", "")
        create_block(db, page_id, "Block A", parent_id=None, order=0)
        create_block(db, page_id, "Block B", parent_id=None, order=1)

        tree = get_block_tree(db, page_id)
        assert len(tree) == 2
        assert tree[0]["content"] == "Block A"
        assert tree[1]["content"] == "Block B"

    def test_get_block_tree_has_id_field(self, db):
        """Each node in the tree includes the block id."""
        from src.database import get_block_tree

        page_id = insert_page(db, "Python", "")
        block_id = create_block(db, page_id, "Block A", parent_id=None, order=0)

        tree = get_block_tree(db, page_id)
        assert tree[0]["id"] == block_id

    def test_get_block_tree_has_order_field(self, db):
        """Each node in the tree includes the order field."""
        from src.database import get_block_tree

        page_id = insert_page(db, "Python", "")
        create_block(db, page_id, "First", parent_id=None, order=0)
        create_block(db, page_id, "Second", parent_id=None, order=1)

        tree = get_block_tree(db, page_id)
        assert tree[0]["order"] == 0
        assert tree[1]["order"] == 1

    def test_get_block_tree_nested_children(self, db):
        """Children are nested recursively with all fields."""
        from src.database import get_block_tree

        page_id = insert_page(db, "Python", "")
        parent_id = create_block(db, page_id, "Parent", parent_id=None, order=0)
        child_id = create_block(db, page_id, "Child", parent_id=parent_id, order=0)
        grandchild_id = create_block(db, page_id, "Grandchild", parent_id=child_id, order=0)

        tree = get_block_tree(db, page_id)
        assert len(tree) == 1
        parent = tree[0]
        assert parent["id"] == parent_id
        assert len(parent["children"]) == 1

        child = parent["children"][0]
        assert child["id"] == child_id
        assert child["content"] == "Child"
        assert child["indent"] == 1
        assert len(child["children"]) == 1

        grandchild = child["children"][0]
        assert grandchild["id"] == grandchild_id
        assert grandchild["indent"] == 2

    def test_get_block_tree_empty_page(self, db):
        """Empty page returns empty list."""
        from src.database import get_block_tree

        page_id = insert_page(db, "Empty", "")
        tree = get_block_tree(db, page_id)
        assert tree == []

    def test_get_block_tree_preserves_sibling_order(self, db):
        """Siblings are returned in order field sequence."""
        from src.database import get_block_tree

        page_id = insert_page(db, "Python", "")
        create_block(db, page_id, "C", parent_id=None, order=2)
        create_block(db, page_id, "A", parent_id=None, order=0)
        create_block(db, page_id, "B", parent_id=None, order=1)

        tree = get_block_tree(db, page_id)
        contents = [b["content"] for b in tree]
        assert contents == ["A", "B", "C"]


class TestDeletePageParsedData:
    """Test delete_page_parsed_data() — a new function in database.py.

    Replaces raw SQL in pages.py lines 43-45:
        conn.execute("DELETE FROM blocks WHERE page_id = ?", (page_id,))
        conn.execute("DELETE FROM tags WHERE page_id = ?", (page_id,))
        conn.execute("DELETE FROM metadata WHERE page_id = ?", (page_id,))
    """

    def test_delete_page_parsed_data_exists(self):
        """delete_page_parsed_data is importable from database module."""
        from src.database import delete_page_parsed_data  # noqa: F401

    def test_deletes_blocks(self, db):
        """All blocks for the page are deleted."""
        from src.database import delete_page_parsed_data

        page_id = insert_page(db, "Python", "- Block content")
        blocks = parse_blocks(["- Block content"])
        insert_blocks(db, page_id, blocks)

        # Verify blocks exist
        count = db.execute(
            "SELECT COUNT(*) FROM blocks WHERE page_id = ?", (page_id,)
        ).fetchone()[0]
        assert count > 0

        delete_page_parsed_data(db, page_id)

        count = db.execute(
            "SELECT COUNT(*) FROM blocks WHERE page_id = ?", (page_id,)
        ).fetchone()[0]
        assert count == 0

    def test_deletes_tags(self, db):
        """All tags for the page are deleted."""
        from src.database import delete_page_parsed_data

        page_id = insert_page(db, "Python", "content")
        insert_tags(db, page_id, ["books", "programming"])

        delete_page_parsed_data(db, page_id)

        count = db.execute(
            "SELECT COUNT(*) FROM tags WHERE page_id = ?", (page_id,)
        ).fetchone()[0]
        assert count == 0

    def test_deletes_metadata(self, db):
        """All metadata for the page are deleted."""
        from src.database import delete_page_parsed_data

        page_id = insert_page(db, "Python", "content")
        insert_metadata(db, page_id, {"Author": "Someone", "Category": "#books"})

        delete_page_parsed_data(db, page_id)

        count = db.execute(
            "SELECT COUNT(*) FROM metadata WHERE page_id = ?", (page_id,)
        ).fetchone()[0]
        assert count == 0

    def test_deletes_links_via_block_cascade(self, db):
        """Links are deleted when blocks are deleted (via CASCADE)."""
        from src.database import delete_page_parsed_data

        page_id = insert_page(db, "Daily", "- About [[Python]]")
        blocks = parse_blocks(["- About [[Python]]"])
        insert_blocks(db, page_id, blocks)

        # Verify links exist
        count = db.execute(
            "SELECT COUNT(*) FROM links WHERE source_page_id = ?", (page_id,)
        ).fetchone()[0]
        assert count > 0

        delete_page_parsed_data(db, page_id)

        count = db.execute(
            "SELECT COUNT(*) FROM links WHERE source_page_id = ?", (page_id,)
        ).fetchone()[0]
        assert count == 0

    def test_does_not_delete_the_page_itself(self, db):
        """The page row is NOT deleted — only parsed data."""
        from src.database import delete_page_parsed_data

        page_id = insert_page(db, "Python", "content")
        insert_tags(db, page_id, ["books"])

        delete_page_parsed_data(db, page_id)

        page = db.execute(
            "SELECT * FROM pages WHERE id = ?", (page_id,)
        ).fetchone()
        assert page is not None
        assert page["title"] == "Python"


class TestConfTestFixture:
    """Verify that the shared conftest.py db fixture uses init_db."""

    def test_conftest_db_fixture_creates_tables(self, db):
        """The conftest db fixture should create all tables via init_db."""
        tables = {
            row[0]
            for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ).fetchall()
        }
        # These tables prove init_db was used (not a stub)
        assert "pages" in tables
        assert "blocks" in tables
        assert "links" in tables
        assert "tags" in tables
        assert "metadata" in tables
        assert "pages_fts" in tables
        assert "page_revisions" in tables

    def test_conftest_db_has_row_factory(self, db):
        """The conftest db fixture should have row_factory = sqlite3.Row."""
        assert db.row_factory == sqlite3.Row

    def test_conftest_db_has_foreign_keys(self, db):
        """The conftest db fixture should have foreign keys enabled."""
        fk = db.execute("PRAGMA foreign_keys").fetchone()[0]
        assert fk == 1
