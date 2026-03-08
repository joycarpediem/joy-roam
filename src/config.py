from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
DB_PATH = PROJECT_ROOT / "data" / "joyroam.db"
BACKUP_DIR = PROJECT_ROOT / "backups"
MDS_DIR = PROJECT_ROOT / "mds"

# Ensure directories exist
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
BACKUP_DIR.mkdir(parents=True, exist_ok=True)
