"""Tests for src/backup.py — backup creation and cleanup."""

import tempfile
from pathlib import Path

from src.backup import backup_db, backup_on_startup, cleanup_old_backups
from src.database import init_db, insert_page


class TestBackup:
    def test_backup_creates_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            backup_dir = Path(tmp) / "backups"
            backup_dir.mkdir()

            conn = init_db(db_path)
            insert_page(conn, "Python", "content")
            conn.close()

            dest = backup_db(db_path, backup_dir)
            assert dest.exists()
            assert "joyroam_backup_" in dest.name

    def test_backup_is_valid_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            backup_dir = Path(tmp) / "backups"
            backup_dir.mkdir()

            conn = init_db(db_path)
            insert_page(conn, "Python", "content")
            conn.close()

            dest = backup_db(db_path, backup_dir)

            # Open backup and verify it's queryable
            backup_conn = init_db(dest)
            page = backup_conn.execute(
                "SELECT title FROM pages WHERE title = 'Python'"
            ).fetchone()
            assert page is not None
            backup_conn.close()

    def test_cleanup_keeps_n(self):
        with tempfile.TemporaryDirectory() as tmp:
            backup_dir = Path(tmp) / "backups"
            backup_dir.mkdir()

            # Create 15 fake backup files
            for i in range(15):
                (backup_dir / f"joyroam_backup_20260308_{i:06d}.db").touch()

            cleanup_old_backups(backup_dir, keep=10)

            remaining = list(backup_dir.glob("joyroam_backup_*.db"))
            assert len(remaining) == 10

    def test_backup_on_startup(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            backup_dir = Path(tmp) / "backups"
            backup_dir.mkdir()

            conn = init_db(db_path)
            conn.close()

            backup_on_startup(db_path, backup_dir)

            backups = list(backup_dir.glob("joyroam_backup_*.db"))
            assert len(backups) == 1
