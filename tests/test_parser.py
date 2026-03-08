"""Tests for src/parser.py — link, tag, metadata extraction, daily note detection,
and block tree parsing."""


from src.parser import (
    ParsedPage,
    extract_links,
    extract_metadata,
    extract_references,
    extract_tags,
    is_daily_note,
    parse_blocks,
    parse_page,
)


class TestExtractLinks:
    def test_single_link(self):
        assert extract_links("talked to [[Alice]]") == ["Alice"]

    def test_multiple_links(self):
        assert extract_links("talked to [[Alice]] about [[Bob]]") == ["Alice", "Bob"]

    def test_no_links(self):
        assert extract_links("no links here") == []

    def test_filters_empty_links(self):
        """Empty [[]] in real data must be silently dropped."""
        assert extract_links("see [[]] and [[Python]]") == ["Python"]

    def test_todo_done_not_extracted(self):
        """{{[[DONE]]}} and {{[[TODO]]}} are task markers, not page links."""
        result = extract_links("{{[[DONE]]}} See if resources can be diverted")
        assert "DONE" not in result
        assert "TODO" not in extract_links("{{[[TODO]]}} finish this")

    def test_todo_done_preserves_real_links(self):
        """DONE/TODO filtered but other links in same line kept."""
        result = extract_links("{{[[DONE]]}} talked to [[Alice]]")
        assert result == ["Alice"]

    def test_deduplicates_links(self):
        """Duplicate links return first occurrence only."""
        result = extract_links("[[Python]] is great, [[Python]] rocks")
        assert result == ["Python"]

    def test_link_with_spaces(self):
        assert extract_links("read [[Poor Economics]]") == ["Poor Economics"]

    def test_link_in_metadata_line(self):
        assert extract_links("- Author:: [[Abhijit Banerjee]]") == [
            "Abhijit Banerjee"
        ]


class TestExtractTags:
    def test_single_tag(self):
        assert extract_tags("#books") == ["books"]

    def test_multiple_tags(self):
        result = extract_tags("#books and #MyThesis")
        assert result == ["books", "MyThesis"]

    def test_no_tags(self):
        assert extract_tags("no tags here") == []

    def test_ignores_header_hashes(self):
        """### is a markdown header, not a tag."""
        result = extract_tags("### Highlights first synced by #Readwise")
        assert "##" not in result
        assert "#" not in result
        assert "Readwise" in result

    def test_ignores_url_fragments(self):
        """#fragment in URLs should not be extracted as tags."""
        result = extract_tags("https://example.com/page#section")
        assert result == []

    def test_deduplicates_tags(self):
        result = extract_tags("#books are great #books")
        assert result == ["books"]

    def test_tag_at_start_of_line(self):
        assert extract_tags("#projects. When we collect data") == ["projects"]


class TestExtractMetadata:
    def test_simple_metadata(self):
        lines = ["- Author:: Abhijit Banerjee"]
        assert extract_metadata(lines) == {"Author": "Abhijit Banerjee"}

    def test_metadata_with_link(self):
        lines = ["- Author:: [[Abhijit Banerjee, Esther Duflo]]"]
        assert extract_metadata(lines) == {
            "Author": "[[Abhijit Banerjee, Esther Duflo]]"
        }

    def test_multiple_metadata(self):
        lines = [
            "- Author:: [[Someone]]",
            "- Category:: #books",
            "- URL:: https://example.com",
        ]
        result = extract_metadata(lines)
        assert result == {
            "Author": "[[Someone]]",
            "Category": "#books",
            "URL": "https://example.com",
        }

    def test_single_colon_not_metadata(self):
        """Single colon is NOT metadata — only :: matches."""
        lines = ["- Note: this is not metadata"]
        assert extract_metadata(lines) == {}

    def test_no_metadata(self):
        lines = ["- just a regular bullet"]
        assert extract_metadata(lines) == {}

    def test_duplicate_key_overwrites(self):
        """Duplicate keys overwrite — last one wins (Readwise artifact)."""
        lines = ["- Author:: First", "- Author:: Second"]
        assert extract_metadata(lines) == {"Author": "Second"}

    def test_metadata_with_spaces_in_key(self):
        lines = ["- Full Title:: Poor Economics"]
        assert extract_metadata(lines) == {"Full Title": "Poor Economics"}


class TestIsDailyNote:
    def test_valid_daily_notes(self):
        assert is_daily_note("November 1st, 2021") is True
        assert is_daily_note("April 28th, 2024") is True
        assert is_daily_note("January 2nd, 2023") is True
        assert is_daily_note("March 3rd, 2022") is True
        assert is_daily_note("May 11th, 2022") is True

    def test_not_daily_notes(self):
        assert is_daily_note("agriculture") is False
        assert is_daily_note("Python") is False
        assert is_daily_note("Poor Economics") is False
        assert is_daily_note("") is False

    def test_partial_date_not_daily_note(self):
        """Incomplete dates should not match."""
        assert is_daily_note("November 2021") is False
        assert is_daily_note("1st, 2021") is False


class TestParseBlocks:
    def test_flat_bullets(self):
        """Three top-level bullets, no nesting."""
        lines = ["- First", "- Second", "- Third"]
        blocks = parse_blocks(lines)
        assert len(blocks) == 3
        assert blocks[0].content == "First"
        assert blocks[1].content == "Second"
        assert blocks[2].content == "Third"
        assert all(b.indent == 0 for b in blocks)
        assert all(b.children == [] for b in blocks)

    def test_nested_two_levels(self):
        """Parent with two children."""
        lines = ["- Parent", "    - Child 1", "    - Child 2"]
        blocks = parse_blocks(lines)
        assert len(blocks) == 1
        assert blocks[0].content == "Parent"
        assert len(blocks[0].children) == 2
        assert blocks[0].children[0].content == "Child 1"
        assert blocks[0].children[1].content == "Child 2"
        assert blocks[0].children[0].indent == 1

    def test_deep_nesting(self):
        """Four levels deep."""
        lines = [
            "- Level 0",
            "    - Level 1",
            "        - Level 2",
            "            - Level 3",
        ]
        blocks = parse_blocks(lines)
        assert len(blocks) == 1
        b = blocks[0]
        assert b.indent == 0
        assert len(b.children) == 1
        b = b.children[0]
        assert b.indent == 1
        assert len(b.children) == 1
        b = b.children[0]
        assert b.indent == 2
        assert len(b.children) == 1
        b = b.children[0]
        assert b.indent == 3
        assert b.content == "Level 3"

    def test_links_in_blocks(self):
        """Each block has its own links list."""
        lines = ["- Talk about [[Python]]", "    - Using [[SQLite]]"]
        blocks = parse_blocks(lines)
        assert blocks[0].links == ["Python"]
        assert blocks[0].children[0].links == ["SQLite"]

    def test_empty_content(self):
        """Empty input returns empty block list."""
        assert parse_blocks([]) == []
        assert parse_blocks([""]) == []
        assert parse_blocks(["", "  ", ""]) == []

    def test_non_bullet_continuation(self):
        """Non-bullet lines are concatenated to previous block."""
        lines = [
            "- This is a bullet",
            "    continuation text here",
            "- Next bullet",
        ]
        blocks = parse_blocks(lines)
        assert len(blocks) == 2
        assert "continuation text here" in blocks[0].content
        assert blocks[1].content == "Next bullet"

    def test_sibling_order(self):
        """Siblings have correct order values."""
        lines = ["- A", "- B", "- C"]
        blocks = parse_blocks(lines)
        assert blocks[0].order == 0
        assert blocks[1].order == 1
        assert blocks[2].order == 2

    def test_child_order(self):
        """Children have correct order values."""
        lines = ["- Parent", "    - Child A", "    - Child B"]
        blocks = parse_blocks(lines)
        assert blocks[0].children[0].order == 0
        assert blocks[0].children[1].order == 1

    def test_real_daily_note(self):
        """Parse content similar to a real daily note."""
        lines = [
            "- Read about [[Iran]] war escalation",
            "    - Sanctions impact on oil prices",
            "- Worked on [[Python]] project",
            "    - Refactored the parser module",
            "    - Fixed bug in [[SQLite]] queries",
        ]
        blocks = parse_blocks(lines)
        assert len(blocks) == 2
        assert blocks[0].links == ["Iran"]
        assert len(blocks[0].children) == 1
        assert blocks[1].links == ["Python"]
        assert len(blocks[1].children) == 2
        assert blocks[1].children[1].links == ["SQLite"]

    def test_empty_bullet(self):
        """Bullet with no text after '- ' (found in real data)."""
        lines = ["- ", "- Actual content"]
        blocks = parse_blocks(lines)
        assert len(blocks) == 2
        assert blocks[0].content == ""
        assert blocks[1].content == "Actual content"


class TestParsePage:
    def test_basic_parse(self):
        content = "- Talk about [[Python]]\n    - Using #SQLite\n"
        result = parse_page("My Page", content)
        assert isinstance(result, ParsedPage)
        assert result.title == "My Page"
        assert result.raw_content == content
        assert len(result.blocks) == 1
        assert result.tags == ["SQLite"]
        assert "Python" in result.blocks[0].links
        # #SQLite in child block is also a link now
        assert "SQLite" in result.blocks[0].children[0].links

    def test_empty_content(self):
        result = parse_page("Empty", "")
        assert result.title == "Empty"
        assert result.blocks == []
        assert result.tags == []
        assert result.metadata == {}

    def test_metadata_extraction(self):
        content = "- Author:: [[Someone]]\n- Category:: #books\n- Regular bullet\n"
        result = parse_page("Highlights", content)
        assert result.metadata == {"Author": "[[Someone]]", "Category": "#books"}

    def test_preserves_raw_content(self):
        content = "- Some content\n    - Nested\n"
        result = parse_page("Test", content)
        assert result.raw_content == content

    def test_tags_included_in_block_links(self):
        """#tags are treated as links in blocks (same as [[links]])."""
        content = "- Reading #books about [[Python]]\n"
        result = parse_page("Test", content)
        assert "books" in result.blocks[0].links
        assert "Python" in result.blocks[0].links

    def test_tag_only_block_has_links(self):
        """Block with only a #tag still gets a link."""
        content = "- #Akvo project update\n"
        result = parse_page("Test", content)
        assert "Akvo" in result.blocks[0].links


class TestExtractReferences:
    def test_combines_links_and_tags(self):
        """extract_references merges [[links]] and #tags."""
        result = extract_references("Talked to [[Alice]] about #books")
        assert "Alice" in result
        assert "books" in result

    def test_deduplicates_across_types(self):
        """If [[Python]] and #Python both appear, only one entry."""
        result = extract_references("[[Python]] and #Python")
        assert result.count("Python") == 1

    def test_empty_text(self):
        assert extract_references("") == []

    def test_tags_only(self):
        result = extract_references("#Akvo and #RTMIS")
        assert result == ["Akvo", "RTMIS"]

    def test_links_only(self):
        result = extract_references("about [[Iran]]")
        assert result == ["Iran"]
