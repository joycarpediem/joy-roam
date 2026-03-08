"""Task 2.5: Real data exploration script (throwaway, not production).

Runs extraction functions against all mds/ files and reports patterns.
"""

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.parser import extract_links, extract_metadata, extract_tags, is_daily_note

MDS_DIR = Path(__file__).parent.parent / "mds"


def main():
    md_files = sorted(MDS_DIR.glob("*.md"))
    print(f"Total .md files: {len(md_files)}")
    print()

    # Counters
    empty_files = []
    content_files = []
    daily_notes = []
    files_with_done = []
    files_with_todo = []
    files_with_metadata = []
    files_with_non_bullet_lines = []
    files_with_empty_links = []
    files_with_embeds = []
    files_with_images = []
    files_with_readwise = []
    indent_counter = Counter()  # space count -> frequency
    all_tags = Counter()
    all_metadata_keys = Counter()
    anomalies = []
    tab_indent_files = []
    no_bullet_files = []  # has content but no "- " bullets

    # Duplicate title check
    titles = Counter()
    for f in md_files:
        titles[f.stem] += 1
    # Case-insensitive check
    titles_lower = Counter()
    for f in md_files:
        titles_lower[f.stem.lower()] += 1

    for f in md_files:
        content = f.read_text(encoding="utf-8", errors="replace")
        title = f.stem

        if content.strip() == "":
            empty_files.append(title)
            continue

        content_files.append(title)
        lines = content.splitlines()

        if is_daily_note(title):
            daily_notes.append(title)

        # Pattern census
        if "{{[[DONE]]}}" in content:
            files_with_done.append(title)
        if "{{[[TODO]]}}" in content:
            files_with_todo.append(title)
        if "[[]]" in content:
            files_with_empty_links.append(title)
        if "{{pdf:" in content or "{{iframe:" in content or "{{embed:" in content:
            files_with_embeds.append(title)
        if "![" in content:
            files_with_images.append(title)
        if "#Readwise" in content or "readwise.io" in content:
            files_with_readwise.append(title)

        # Metadata check
        metadata = extract_metadata(lines)
        if metadata:
            files_with_metadata.append(title)
            for k in metadata:
                all_metadata_keys[k] += 1

        # Tag census
        for tag in extract_tags(content):
            all_tags[tag] += 1

        # Line-by-line analysis
        has_bullets = False
        has_non_bullet = False
        for line in lines:
            if not line.strip():
                continue

            # Indentation census
            stripped = line.lstrip()
            spaces = len(line) - len(stripped)
            if spaces > 0:
                indent_counter[spaces] += 1

            # Tab detection
            if "\t" in line:
                if title not in tab_indent_files:
                    tab_indent_files.append(title)

            # Bullet vs non-bullet
            if stripped.startswith("- "):
                has_bullets = True
            else:
                has_non_bullet = True

        if has_non_bullet:
            files_with_non_bullet_lines.append(title)
        if not has_bullets and content.strip():
            no_bullet_files.append(title)

    # === REPORT ===
    print("=" * 60)
    print("PATTERN CENSUS")
    print("=" * 60)
    print(f"Empty files (no content):        {len(empty_files)}")
    print(f"Files with content:              {len(content_files)}")
    print(f"Daily notes:                     {len(daily_notes)}")
    print(f"Files with {{{{[[DONE]]}}}}:         {len(files_with_done)}")
    print(f"Files with {{{{[[TODO]]}}}}:         {len(files_with_todo)}")
    print(f"Files with metadata (::):        {len(files_with_metadata)}")
    print(f"Files with non-bullet lines:     {len(files_with_non_bullet_lines)}")
    print(f"Files with empty [[]]:           {len(files_with_empty_links)}")
    print(f"Files with embeds:               {len(files_with_embeds)}")
    print(f"Files with images:               {len(files_with_images)}")
    print(f"Files with Readwise markers:     {len(files_with_readwise)}")
    print()

    print("=" * 60)
    print("INDENTATION CENSUS (space count -> line frequency)")
    print("=" * 60)
    for spaces, count in sorted(indent_counter.items()):
        print(f"  {spaces:3d} spaces: {count:6d} lines")
    print()

    print("=" * 60)
    print("TOP 20 TAGS")
    print("=" * 60)
    for tag, count in all_tags.most_common(20):
        print(f"  #{tag}: {count}")
    print()

    print("=" * 60)
    print("ALL METADATA KEYS")
    print("=" * 60)
    for key, count in all_metadata_keys.most_common():
        print(f"  {key}:: ({count} files)")
    print()

    print("=" * 60)
    print("ANOMALIES")
    print("=" * 60)

    if tab_indent_files:
        print(f"\nFiles with TAB indentation ({len(tab_indent_files)}):")
        for t in tab_indent_files[:10]:
            print(f"  - {t}")

    if no_bullet_files:
        print(f"\nFiles with content but NO bullets ({len(no_bullet_files)}):")
        for t in no_bullet_files[:10]:
            print(f"  - {t}")

    if files_with_empty_links:
        print(f"\nFiles with empty [[]] ({len(files_with_empty_links)}):")
        for t in files_with_empty_links[:10]:
            print(f"  - {t}")

    # Odd indent widths (not multiples of 4)
    odd_indents = {s: c for s, c in indent_counter.items() if s % 4 != 0}
    if odd_indents:
        print(f"\nNon-multiple-of-4 indentation ({len(odd_indents)} distinct widths):")
        for s, c in sorted(odd_indents.items()):
            print(f"  {s} spaces: {c} lines")

    print()
    print("=" * 60)
    print("DUPLICATE TITLE CHECK")
    print("=" * 60)
    exact_dupes = {t: c for t, c in titles.items() if c > 1}
    if exact_dupes:
        print(f"\nExact duplicates ({len(exact_dupes)}):")
        for t, c in exact_dupes.items():
            print(f"  - '{t}' appears {c} times")
    else:
        print("No exact duplicate titles.")

    case_dupes = {t: c for t, c in titles_lower.items() if c > 1}
    if case_dupes:
        print(f"\nCase-insensitive collisions ({len(case_dupes)}):")
        for t, c in case_dupes.items():
            # Find the actual filenames
            actual = [f.stem for f in md_files if f.stem.lower() == t]
            print(f"  - {actual}")
    else:
        print("No case-insensitive collisions.")

    # Single-colon lines that look like metadata but aren't
    print()
    print("=" * 60)
    print("SINGLE-COLON LINES (potential missed metadata)")
    print("=" * 60)
    single_colon_keys = Counter()
    for f in md_files:
        content = f.read_text(encoding="utf-8", errors="replace")
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("- ") and "::" not in stripped:
                import re

                m = re.match(r"^-\s*(\w[\w\s]*):\s+\S", stripped)
                if m:
                    key = m.group(1).strip()
                    # Skip common non-metadata patterns
                    if key.lower() not in ("http", "https", "note"):
                        single_colon_keys[key] += 1

    if single_colon_keys:
        print("Keys that use single : (not ::):")
        for key, count in single_colon_keys.most_common(15):
            print(f"  {key}: ({count} occurrences)")
    else:
        print("None found.")

    print()
    print("=" * 60)
    print("FILES WITH NON-BULLET LINES (samples)")
    print("=" * 60)
    shown = 0
    for f in md_files:
        if shown >= 5:
            break
        content = f.read_text(encoding="utf-8", errors="replace")
        lines = content.splitlines()
        non_bullets = [
            (i, l)
            for i, l in enumerate(lines, 1)
            if l.strip() and not l.strip().startswith("- ")
        ]
        if non_bullets:
            print(f"\n  {f.stem}:")
            for lineno, line in non_bullets[:3]:
                print(f"    L{lineno}: {line[:100]}")
            shown += 1


if __name__ == "__main__":
    main()
