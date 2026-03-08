"""Roam markdown parser — pure functions, no database access."""

import re
from dataclasses import dataclass, field

# --- Link extraction ---

# Matches [[...]] but not nested brackets
_LINK_PATTERN = re.compile(r"\[\[([^\[\]]+)\]\]")

# Task markers — these are NOT page links
_TASK_MARKERS = frozenset({"DONE", "TODO"})


def extract_links(text: str) -> list[str]:
    """Extract [[wiki-links]] from text.

    - Filters out empty strings (from [[]] in real data)
    - Filters out DONE/TODO from {{[[DONE]]}}/{{[[TODO]]}}
    - Returns deduplicated titles in order of first appearance
    """
    matches = _LINK_PATTERN.findall(text)
    seen: set[str] = set()
    result: list[str] = []
    for m in matches:
        title = m.strip()
        if not title:
            continue
        if title in _TASK_MARKERS:
            continue
        if title not in seen:
            seen.add(title)
            result.append(title)
    return result


# --- Tag extraction ---

# Matches #word but not ### headers or inside URLs
# Negative lookbehind: not preceded by word char, &, or /
_TAG_PATTERN = re.compile(r"(?<![/\w&])#(\w+)")


def extract_tags(text: str) -> list[str]:
    """Extract #hashtags from text.

    - Skips ### markdown headers (handled by pattern)
    - Skips URL fragments like page#section
    - Returns deduplicated tags in order of first appearance
    """
    matches = _TAG_PATTERN.findall(text)
    seen: set[str] = set()
    result: list[str] = []
    for tag in matches:
        if tag not in seen:
            seen.add(tag)
            result.append(tag)
    return result


# --- Combined references (links + tags treated as the same thing) ---


def extract_references(text: str) -> list[str]:
    """Extract all page references from text: [[wiki-links]] and #tags.

    Tags are treated as links (e.g., #Akvo → link to "Akvo").
    Returns deduplicated titles in order of first appearance.
    """
    seen: set[str] = set()
    result: list[str] = []

    # First, extract [[links]]
    for title in extract_links(text):
        if title not in seen:
            seen.add(title)
            result.append(title)

    # Then, extract #tags as links
    for tag in extract_tags(text):
        if tag not in seen:
            seen.add(tag)
            result.append(tag)

    return result


# --- Metadata extraction ---

# Matches "- Key:: value" (double colon only, not single)
_METADATA_PATTERN = re.compile(r"^-\s*([\w][\w\s]*)::(.+)$")


def extract_metadata(lines: list[str]) -> dict[str, str]:
    """Extract Key:: value metadata pairs from lines.

    - Matches :: only, never single :
    - Duplicate keys overwrite (last wins)
    """
    result: dict[str, str] = {}
    for line in lines:
        stripped = line.strip()
        match = _METADATA_PATTERN.match(stripped)
        if match:
            key = match.group(1).strip()
            value = match.group(2).strip()
            result[key] = value
    return result


# --- Daily note detection ---

_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
_DAILY_NOTE_PATTERN = re.compile(
    rf"^({'|'.join(_MONTHS)})\s+\d{{1,2}}(st|nd|rd|th),\s+\d{{4}}$"
)


def is_daily_note(title: str) -> bool:
    """Check if a page title matches the Roam daily note pattern.

    Pattern: "Month Dth, YYYY" (e.g., "November 1st, 2021")
    """
    return _DAILY_NOTE_PATTERN.match(title) is not None


# --- Data structures ---


@dataclass
class Block:
    content: str
    indent: int = 0
    children: list["Block"] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    order: int = 0


@dataclass
class ParsedPage:
    title: str
    raw_content: str
    blocks: list[Block] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)


# --- Block tree parsing ---

_BULLET_PREFIX = re.compile(r"^(\s*)-\s?(.*)")


def parse_blocks(lines: list[str]) -> list[Block]:
    """Parse lines into a tree of Block objects.

    Uses relative indent detection (not fixed 4-space division).
    Non-bullet lines are concatenated with the previous block.
    """
    root_children: list[Block] = []
    # Stack entries: (block_or_none, raw_space_count)
    # None represents the virtual root
    stack: list[tuple[Block | None, int]] = [(None, -1)]
    prev_block: Block | None = None

    for line in lines:
        if not line.strip():
            continue

        match = _BULLET_PREFIX.match(line)
        if match:
            spaces = len(match.group(1))
            text = match.group(2)

            # Determine indent depth by comparing to stack
            # Pop stack until we find a parent with fewer spaces
            while len(stack) > 1 and stack[-1][1] >= spaces:
                stack.pop()

            parent_block, _ = stack[-1]
            indent = len(stack) - 1  # depth = stack size minus root

            # Count siblings for order
            if parent_block is None:
                order = len(root_children)
            else:
                order = len(parent_block.children)

            block = Block(
                content=text,
                indent=indent,
                links=extract_references(text),
                order=order,
            )

            if parent_block is None:
                root_children.append(block)
            else:
                parent_block.children.append(block)

            stack.append((block, spaces))
            prev_block = block
        elif prev_block is not None:
            # Non-bullet line: concatenate with previous block
            prev_block.content += "\n" + line.strip()
            prev_block.links = extract_references(prev_block.content)

    return root_children


def parse_page(title: str, content: str) -> ParsedPage:
    """Parse a full page into a ParsedPage structure.

    Combines block parsing, tag extraction, and metadata extraction.
    """
    lines = content.splitlines() if content else []
    return ParsedPage(
        title=title,
        raw_content=content,
        blocks=parse_blocks(lines),
        tags=extract_tags(content),
        metadata=extract_metadata(lines),
    )
