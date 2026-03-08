"""API integration tests — multi-step workflow tests (Phase 2)."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from src.database import _FTS_SCHEMA, _FTS_TRIGGERS, _SCHEMA
from tests.test_api import _create_test_app


@pytest.fixture
def client():
    """Test client with in-memory database."""
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA integrity_check")
    conn.executescript(_SCHEMA)
    conn.executescript(_FTS_SCHEMA)
    conn.executescript(_FTS_TRIGGERS)

    test_app = _create_test_app(conn)
    with TestClient(test_app) as c:
        yield c
    conn.close()


class TestApiIntegration:
    def test_create_page_then_edit_blocks(self, client):
        """Create page → add block → edit → verify content rebuilt."""
        # Create empty page
        page = client.post("/api/pages", json={"title": "Test", "content": ""}).json()
        page_id = page["id"]

        # Add a block
        block = client.post(
            f"/api/pages/{page_id}/blocks",
            json={"content": "First bullet", "order": 0},
        ).json()

        # Edit the block
        client.put(
            f"/api/blocks/{block['id']}",
            json={"content": "Edited bullet"},
        )

        # Verify page content was rebuilt
        resp = client.get("/api/pages/Test")
        page_data = resp.json()["page"]
        assert "Edited bullet" in page_data["content"]
        assert "First bullet" not in page_data["content"]

    def test_block_edit_updates_backlinks(self, client):
        """Edit block to add [[link]] → verify backlink appears."""
        # Create target page
        client.post("/api/pages", json={"title": "Target", "content": ""})

        # Create source page with a block
        source = client.post(
            "/api/pages", json={"title": "Source", "content": ""}
        ).json()
        block = client.post(
            f"/api/pages/{source['id']}/blocks",
            json={"content": "No links here", "order": 0},
        ).json()

        # Edit block to add a link
        client.put(
            f"/api/blocks/{block['id']}",
            json={"content": "Now links to [[Target]]"},
        )

        # Verify backlink appears on Target page
        resp = client.get("/api/pages/Target")
        backlinks = resp.json()["backlinks"]
        assert len(backlinks) == 1
        assert backlinks[0]["source_page"] == "Source"
        assert "[[Target]]" in backlinks[0]["block_content"]

    def test_daily_notes_feed(self, client):
        """Create 3 daily notes → paginate → verify order."""
        client.post(
            "/api/pages",
            json={"title": "November 1st, 2021", "content": "- Day 1"},
        )
        client.post(
            "/api/pages",
            json={"title": "November 2nd, 2021", "content": "- Day 2"},
        )
        client.post(
            "/api/pages",
            json={"title": "November 3rd, 2021", "content": "- Day 3"},
        )

        # Get first page (limit 2)
        resp = client.get("/api/daily-notes?limit=2")
        data = resp.json()
        assert len(data) == 2
        assert data[0]["page"]["title"] == "November 3rd, 2021"
        assert data[1]["page"]["title"] == "November 2nd, 2021"

        # Get next page
        resp = client.get(
            f"/api/daily-notes?before={data[1]['page']['title']}&limit=2"
        )
        data2 = resp.json()
        assert len(data2) == 1
        assert data2[0]["page"]["title"] == "November 1st, 2021"

    def test_auto_save_flow(self, client):
        """Create → update → move → verify all persisted."""
        page = client.post(
            "/api/pages", json={"title": "AutoSave", "content": ""}
        ).json()
        pid = page["id"]

        # Create blocks
        b0 = client.post(
            f"/api/pages/{pid}/blocks",
            json={"content": "Block A", "order": 0},
        ).json()
        b1 = client.post(
            f"/api/pages/{pid}/blocks",
            json={"content": "Block B", "order": 1},
        ).json()

        # Update b0
        client.put(f"/api/blocks/{b0['id']}", json={"content": "Block A updated"})

        # Move b1 under b0
        client.put(
            f"/api/blocks/{b1['id']}/move",
            json={"parent_id": b0["id"], "order": 0},
        )

        # Verify final state
        resp = client.get("/api/pages/AutoSave")
        page_data = resp.json()["page"]
        assert "Block A updated" in page_data["content"]
        assert "Block B" in page_data["content"]
        # B should be indented under A
        blocks = page_data["blocks"]
        assert len(blocks) == 1  # Only A at top level
        assert blocks[0]["content"] == "Block A updated"
        assert len(blocks[0]["children"]) == 1
        assert blocks[0]["children"][0]["content"] == "Block B"

    def test_browse_reflects_block_edits(self, client):
        """Edit block to add link → browse shows updated counts."""
        # Create two pages
        client.post(
            "/api/pages", json={"title": "Target", "content": ""}
        )
        source = client.post(
            "/api/pages", json={"title": "Source", "content": ""}
        ).json()

        # Add block with link to Target
        client.post(
            f"/api/pages/{source['id']}/blocks",
            json={"content": "About [[Target]]", "order": 0},
        )

        # Check browse
        resp = client.get("/api/browse")
        data = resp.json()
        target_items = [
            d for d in data if d["title"] == "Target" and d["item_type"] == "page"
        ]
        assert len(target_items) == 1
        assert target_items[0]["ref_count"] == 1
