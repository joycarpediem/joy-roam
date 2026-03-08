"""Database backup and cleanup. Never deletes the current database."""

import shutil
from datetime import datetime
from pathlib import Path


def backup_db(db_path: Path, backup_dir: Path) -> Path:
    """Create a timestamped backup of the database. Returns backup path."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = backup_dir / f"joyroam_backup_{timestamp}.db"
    shutil.copy2(str(db_path), str(dest))
    return dest


def cleanup_old_backups(backup_dir: Path, keep: int = 10) -> None:
    """Remove old backups, keeping the most recent `keep` files."""
    backups = sorted(backup_dir.glob("joyroam_backup_*.db"))
    for old in backups[:-keep]:
        old.unlink()


def backup_on_startup(db_path: Path, backup_dir: Path) -> None:
    """Create a backup and clean up old ones. Called on app startup."""
    backup_db(db_path, backup_dir)
    cleanup_old_backups(backup_dir, keep=10)
