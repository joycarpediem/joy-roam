"""Integration tests — cross-module workflow tests."""

import pytest

from src.database import (
    get_backlinks,
    get_page,
    init_db,
    search,
    toggle_bookmark,
    get_bookmarked_pages,
)
from src.pages import create_page, delete_page, get_page_with_backlinks, update_page


@pytest.fixture
def db():
    conn = init_db(":memory:")
    yield conn
    conn.close()


class TestIntegration:
    def test_create_update_query_workflow(self, db):
        """Create page → update → verify revision, links, FTS all correct."""
        page_id = create_page(db, "Python", "- About [[Python]] language")

        # Update content
        update_page(db, page_id, "- Now about [[SQLite]] database")

        # Verify revision exists with old content
        rev = db.execute(
            "SELECT content FROM page_revisions WHERE page_id = ?", (page_id,)
        ).fetchone()
        assert "[[Python]]" in rev["content"]

        # Verify new links replaced old
        links = db.execute("SELECT target_title FROM links").fetchall()
        targets = [lnk["target_title"] for lnk in links]
        assert "SQLite" in targets
        assert "Python" not in targets

        # Verify FTS updated
        assert len(search(db, "SQLite")) == 1
        # "Python" still found because it's the page TITLE (FTS indexes title + content)
        # But the old content keyword should be gone
        assert len(search(db, "language")) == 0  # old content gone from FTS
        assert len(search(db, "database")) == 1  # new content searchable

    def test_delete_preserves_other_backlinks(self, db):
        """Import 3 pages, delete one, verify backlinks from remaining work."""
        create_page(db, "Python", "- The language")
        create_page(db, "Daily1", "- Used [[Python]] today")
        create_page(db, "Daily2", "- More [[Python]] work")

        # Delete Daily1
        page = get_page(db, "Daily1")
        delete_page(db, page["id"])

        # Backlinks for Python should still work (from Daily2)
        backlinks = get_backlinks(db, "Python")
        assert len(backlinks) == 1
        assert backlinks[0]["source_page_title"] == "Daily2"

    def test_update_removes_link_from_backlinks(self, db):
        """Update page to remove a [[link]] → link gone from backlinks."""
        create_page(db, "Python", "- The language")
        page_id = create_page(db, "Daily", "- About [[Python]] and [[SQLite]]")

        # Both links exist
        assert len(get_backlinks(db, "Python")) == 1
        assert len(get_backlinks(db, "SQLite")) == 1

        # Remove Python link
        update_page(db, page_id, "- About [[SQLite]] only")

        assert len(get_backlinks(db, "Python")) == 0
        assert len(get_backlinks(db, "SQLite")) == 1

    def test_link_to_nonexistent_page(self, db):
        """Link to [[NonExistent]] doesn't crash, link stored."""
        create_page(db, "Daily", "- Thinking about [[NonExistent]]")
        links = db.execute("SELECT target_title FROM links").fetchall()
        assert links[0]["target_title"] == "NonExistent"

        # Backlink query also works
        backlinks = get_backlinks(db, "NonExistent")
        assert len(backlinks) == 1

    def test_bookmark_workflow(self, db):
        p1 = create_page(db, "Python", "- content")
        p2 = create_page(db, "SQLite", "- content")
        create_page(db, "Rust", "- content")

        toggle_bookmark(db, p1)
        toggle_bookmark(db, p2)

        bookmarked = get_bookmarked_pages(db)
        assert len(bookmarked) == 2
        titles = {b["title"] for b in bookmarked}
        assert titles == {"Python", "SQLite"}

    def test_full_page_view(self, db):
        """get_page_with_backlinks returns complete view."""
        create_page(
            db,
            "Python",
            "- Author:: [[Guido]]\n- #programming\n- The language",
        )
        create_page(db, "Daily", "- Used [[Python]] for parsing")

        view = get_page_with_backlinks(db, "Python")
        assert view["page"]["title"] == "Python"
        assert len(view["backlinks"]) == 1

        # Verify metadata and tags were stored
        meta = db.execute(
            "SELECT key, value FROM metadata WHERE page_id = ?",
            (view["page"]["id"],),
        ).fetchall()
        assert {m["key"]: m["value"] for m in meta} == {"Author": "[[Guido]]"}

        tags = db.execute(
            "SELECT tag FROM tags WHERE page_id = ?", (view["page"]["id"],)
        ).fetchall()
        assert [t["tag"] for t in tags] == ["programming"]
