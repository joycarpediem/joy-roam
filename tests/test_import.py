"""Tests for scripts/import_roam.py — one-time Roam import."""

import sqlite3
import tempfile
from pathlib import Path

import pytest

from scripts.import_roam import import_roam
from src.database import init_db


@pytest.fixture
def tmp_env():
    """Create temp directory with mds/ and a fresh DB."""
    with tempfile.TemporaryDirectory() as tmp:
        mds_dir = Path(tmp) / "mds"
        mds_dir.mkdir()
        db_path = Path(tmp) / "test.db"
        yield mds_dir, db_path


def _write_md(mds_dir, name, content):
    (mds_dir / name).write_text(content, encoding="utf-8")


class TestImport:
    def test_import_content_files(self, tmp_env):
        mds_dir, db_path = tmp_env
        _write_md(mds_dir, "Python.md", "- Notes about [[Python]]")
        _write_md(mds_dir, "SQLite.md", "- Database stuff")
        _write_md(mds_dir, "Rust.md", "- Systems programming")

        conn = init_db(db_path)
        stats = import_roam(conn, mds_dir)
        conn.close()

        conn = init_db(db_path)
        count = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
        assert count == 3
        assert stats["pages"] == 3
        conn.close()

    def test_import_skips_empty(self, tmp_env):
        mds_dir, db_path = tmp_env
        _write_md(mds_dir, "Python.md", "- Has content")
        _write_md(mds_dir, "Empty.md", "")
        _write_md(mds_dir, "Whitespace.md", "   \n  \n")

        conn = init_db(db_path)
        stats = import_roam(conn, mds_dir)
        conn.close()

        conn = init_db(db_path)
        count = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
        assert count == 1
        assert stats["skipped"] == 2
        conn.close()

    def test_import_link_integrity(self, tmp_env):
        mds_dir, db_path = tmp_env
        _write_md(mds_dir, "Daily.md", "- Worked on [[Python]] and [[SQLite]]")
        _write_md(mds_dir, "Python.md", "- The language")
        _write_md(mds_dir, "SQLite.md", "- The database")

        conn = init_db(db_path)
        import_roam(conn, mds_dir)

        links = conn.execute(
            "SELECT target_title FROM links ORDER BY target_title"
        ).fetchall()
        targets = [lnk["target_title"] for lnk in links]
        assert "Python" in targets
        assert "SQLite" in targets
        conn.close()

    def test_import_stats(self, tmp_env):
        mds_dir, db_path = tmp_env
        _write_md(mds_dir, "Python.md", "- About [[Python]] #books")
        _write_md(mds_dir, "Empty.md", "")

        conn = init_db(db_path)
        stats = import_roam(conn, mds_dir)
        conn.close()

        assert stats["pages"] == 1
        assert stats["skipped"] == 1
        assert stats["links"] > 0
        assert stats["tags"] > 0

    def test_import_special_characters(self, tmp_env):
        mds_dir, db_path = tmp_env
        _write_md(
            mds_dir,
            "A Free Man (highlights).md",
            "- Author:: [[Someone]]\n- Great book",
        )
        _write_md(
            mds_dir, "Poor Economics.md", "- About [[Abhijit Banerjee, Esther Duflo]]"
        )

        conn = init_db(db_path)
        stats = import_roam(conn, mds_dir)
        conn.close()

        conn = init_db(db_path)
        page = conn.execute(
            "SELECT title FROM pages WHERE title = ?", ("A Free Man (highlights)",)
        ).fetchone()
        assert page is not None
        assert stats["pages"] == 2
        conn.close()

    def test_import_idempotent(self, tmp_env):
        """Running import twice raises on duplicates (unique title constraint)."""
        mds_dir, db_path = tmp_env
        _write_md(mds_dir, "Python.md", "- Content")

        conn = init_db(db_path)
        import_roam(conn, mds_dir)

        with pytest.raises(sqlite3.IntegrityError):
            import_roam(conn, mds_dir)
        conn.close()
