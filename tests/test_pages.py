"""Tests for src/pages.py — high-level page service combining parser + database."""

import pytest

from src.database import init_db
from src.pages import create_page, delete_page, get_page_with_backlinks, update_page


@pytest.fixture
def db():
    conn = init_db(":memory:")
    yield conn
    conn.close()


class TestCreatePage:
    def test_stores_content(self, db):
        page_id = create_page(db, "Python", "- Notes about [[Python]]")
        page = db.execute("SELECT * FROM pages WHERE id = ?", (page_id,)).fetchone()
        assert page["title"] == "Python"
        assert page["content"] == "- Notes about [[Python]]"

    def test_extracts_links(self, db):
        create_page(db, "Daily", "- Talked about [[Python]] and [[SQLite]]")
        links = db.execute(
            "SELECT target_title FROM links ORDER BY target_title"
        ).fetchall()
        assert [lnk["target_title"] for lnk in links] == ["Python", "SQLite"]

    def test_extracts_tags(self, db):
        create_page(db, "Daily", "- Reading #books about #MyThesis")
        tags = db.execute("SELECT tag FROM tags ORDER BY tag").fetchall()
        assert [t["tag"] for t in tags] == ["MyThesis", "books"]

    def test_extracts_metadata(self, db):
        create_page(db, "Highlights", "- Author:: [[Someone]]\n- Category:: #books")
        meta = db.execute("SELECT key, value FROM metadata ORDER BY key").fetchall()
        assert {m["key"]: m["value"] for m in meta} == {
            "Author": "[[Someone]]",
            "Category": "#books",
        }

    def test_searchable(self, db):
        create_page(db, "Python", "- Learn about snake programming")
        results = db.execute(
            "SELECT title FROM pages_fts WHERE pages_fts MATCH 'snake'"
        ).fetchall()
        assert len(results) == 1

    def test_creates_blocks(self, db):
        create_page(db, "Daily", "- Parent\n    - Child")
        blocks = db.execute(
            'SELECT content, indent FROM blocks ORDER BY "order"'
        ).fetchall()
        assert len(blocks) == 2
        assert blocks[0]["content"] == "Parent"
        assert blocks[1]["content"] == "Child"


class TestUpdatePage:
    def test_saves_revision(self, db):
        page_id = create_page(db, "Python", "old content")
        update_page(db, page_id, "new content")
        rev = db.execute(
            "SELECT content FROM page_revisions WHERE page_id = ?", (page_id,)
        ).fetchone()
        assert rev["content"] == "old content"

    def test_reparses_links(self, db):
        page_id = create_page(db, "Daily", "- About [[Python]]")

        # Verify initial link
        links = db.execute("SELECT target_title FROM links").fetchall()
        assert [lnk["target_title"] for lnk in links] == ["Python"]

        # Update to different link
        update_page(db, page_id, "- About [[SQLite]]")

        links = db.execute("SELECT target_title FROM links").fetchall()
        assert [lnk["target_title"] for lnk in links] == ["SQLite"]

    def test_reparses_tags(self, db):
        page_id = create_page(db, "Daily", "- #books")
        update_page(db, page_id, "- #articles")

        tags = db.execute("SELECT tag FROM tags").fetchall()
        assert [t["tag"] for t in tags] == ["articles"]


class TestDeletePage:
    def test_full_cleanup(self, db):
        page_id = create_page(
            db, "Highlights", "- Author:: [[Someone]]\n- #books\n- About [[Python]]"
        )
        delete_page(db, page_id)

        assert db.execute("SELECT * FROM pages").fetchone() is None
        assert db.execute("SELECT * FROM blocks").fetchone() is None
        assert db.execute("SELECT * FROM links").fetchone() is None
        assert db.execute("SELECT * FROM tags").fetchone() is None
        assert db.execute("SELECT * FROM metadata").fetchone() is None
        assert (
            db.execute(
                "SELECT * FROM pages_fts WHERE pages_fts MATCH 'Someone'"
            ).fetchone()
            is None
        )


class TestGetPageWithBacklinks:
    def test_returns_page_and_backlinks(self, db):
        create_page(db, "Python", "- The Python language")
        create_page(db, "Daily", "- Worked on [[Python]] today")

        result = get_page_with_backlinks(db, "Python")
        assert result["page"]["title"] == "Python"
        assert len(result["backlinks"]) == 1
        assert result["backlinks"][0]["source_page_title"] == "Daily"

    def test_nonexistent_page(self, db):
        result = get_page_with_backlinks(db, "NonExistent")
        assert result["page"] is None
        assert result["backlinks"] == []
