"""One-time Roam markdown import into SQLite.

Usage: python scripts/import_roam.py --source mds/
"""

import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database import init_db, insert_blocks, insert_metadata, insert_page, insert_tags
from src.parser import parse_page


def import_roam(conn: sqlite3.Connection, source_dir: Path) -> dict:
    """Import all .md files from source_dir into the database.

    Skips empty files. Returns stats dict.
    """
    md_files = sorted(source_dir.glob("*.md"))
    stats = {"pages": 0, "skipped": 0, "links": 0, "tags": 0}

    for f in md_files:
        content = f.read_text(encoding="utf-8")
        title = f.stem

        if not content.strip():
            stats["skipped"] += 1
            continue

        parsed = parse_page(title, content)
        page_id = insert_page(conn, title, content)
        insert_blocks(conn, page_id, parsed.blocks)
        insert_tags(conn, page_id, parsed.tags)
        insert_metadata(conn, page_id, parsed.metadata)

        stats["pages"] += 1
        # Count links across all blocks
        link_count = sum(
            len(b.links) for b in _flatten_blocks(parsed.blocks)
        )
        stats["links"] += link_count
        stats["tags"] += len(parsed.tags)

    return stats


def _flatten_blocks(blocks):
    """Yield all blocks in a tree (depth-first)."""
    for block in blocks:
        yield block
        yield from _flatten_blocks(block.children)


def main():
    parser = argparse.ArgumentParser(description="Import Roam markdown into SQLite")
    parser.add_argument("--source", required=True, help="Path to mds/ directory")
    parser.add_argument("--db", default=None, help="Database path (default: data/joyroam.db)")
    args = parser.parse_args()

    source_dir = Path(args.source)
    if not source_dir.is_dir():
        print(f"Error: {source_dir} is not a directory")
        sys.exit(1)

    if args.db:
        db_path = Path(args.db)
    else:
        from src.config import DB_PATH
        db_path = DB_PATH

    print(f"Importing from {source_dir} into {db_path}")
    conn = init_db(db_path)

    stats = import_roam(conn, source_dir)
    conn.close()

    print(f"\nImport complete:")
    print(f"  Pages imported: {stats['pages']}")
    print(f"  Pages skipped (empty): {stats['skipped']}")
    print(f"  Links extracted: {stats['links']}")
    print(f"  Tags extracted: {stats['tags']}")


if __name__ == "__main__":
    main()
