"""Tests for API endpoints (Phase 2)."""

import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from src.api.routes_blocks import router as blocks_router
from src.api.routes_pages import router as pages_router
from src.api.routes_query import router as query_router
from src.database import _FTS_SCHEMA, _FTS_TRIGGERS, _SCHEMA


def _create_test_app(conn: sqlite3.Connection) -> FastAPI:
    """Create a test FastAPI app with no lifespan (uses provided connection)."""
    test_app = FastAPI()
    test_app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    test_app.include_router(pages_router)
    test_app.include_router(blocks_router)
    test_app.include_router(query_router)

    @test_app.get("/api/health")
    def health_check():
        return {"status": "ok"}

    test_app.state.db = conn
    return test_app


@pytest.fixture
def client():
    """Test client with in-memory database.

    Cannot use init_db() directly because :memory: DBs are tied to their
    connection, and FastAPI test client needs check_same_thread=False.
    """
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(_SCHEMA)
    conn.executescript(_FTS_SCHEMA)
    conn.executescript(_FTS_TRIGGERS)

    test_app = _create_test_app(conn)
    with TestClient(test_app) as c:
        yield c
    conn.close()


class TestAppSetup:
    def test_health_check(self, client):
        """GET /api/health returns 200."""
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    def test_cors_headers(self, client):
        """CORS headers present in response."""
        resp = client.options(
            "/api/health",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert "access-control-allow-origin" in resp.headers


class TestPageEndpoints:
    def test_create_page_api(self, client):
        """POST /api/pages returns 201 with page."""
        resp = client.post(
            "/api/pages",
            json={"title": "Python", "content": "- Notes about Python"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["title"] == "Python"
        assert data["id"] > 0

    def test_get_page_api(self, client):
        """GET /api/pages/{title} returns page with blocks + backlinks."""
        client.post(
            "/api/pages",
            json={"title": "Python", "content": "- Notes about [[SQLite]]"},
        )
        client.post(
            "/api/pages",
            json={"title": "SQLite", "content": "- Database engine"},
        )

        resp = client.get("/api/pages/Python")
        assert resp.status_code == 200
        data = resp.json()
        assert data["page"]["title"] == "Python"
        assert len(data["page"]["blocks"]) > 0

    def test_get_page_not_found_api(self, client):
        """404 for nonexistent page."""
        resp = client.get("/api/pages/NonExistent")
        assert resp.status_code == 404

    def test_delete_page_api(self, client):
        """DELETE /api/pages/{id} returns 204."""
        resp = client.post(
            "/api/pages", json={"title": "Python", "content": "content"}
        )
        page_id = resp.json()["id"]

        resp = client.delete(f"/api/pages/{page_id}")
        assert resp.status_code == 204

        resp = client.get("/api/pages/Python")
        assert resp.status_code == 404

    def test_toggle_bookmark_api(self, client):
        """PUT /api/pages/{id}/bookmark flips flag."""
        resp = client.post(
            "/api/pages", json={"title": "Python", "content": "content"}
        )
        page_id = resp.json()["id"]
        assert resp.json()["bookmarked"] is False

        resp = client.put(f"/api/pages/{page_id}/bookmark")
        assert resp.status_code == 200
        assert resp.json()["bookmarked"] is True

    def test_get_bookmarks_api(self, client):
        """GET /api/bookmarks returns bookmarked pages."""
        resp = client.post(
            "/api/pages", json={"title": "Python", "content": "content"}
        )
        page_id = resp.json()["id"]
        client.put(f"/api/pages/{page_id}/bookmark")

        resp = client.get("/api/bookmarks")
        assert resp.status_code == 200
        titles = [p["title"] for p in resp.json()]
        assert "Python" in titles


class TestBlockEndpoints:
    def test_create_block_api(self, client):
        """POST /api/pages/{id}/blocks returns 201 with block."""
        page = client.post(
            "/api/pages", json={"title": "Python", "content": ""}
        ).json()

        resp = client.post(
            f"/api/pages/{page['id']}/blocks",
            json={"content": "New block", "order": 0},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["content"] == "New block"
        assert data["id"] > 0

    def test_update_block_api(self, client):
        """PUT /api/blocks/{id} returns updated block."""
        page = client.post(
            "/api/pages", json={"title": "Python", "content": ""}
        ).json()
        block = client.post(
            f"/api/pages/{page['id']}/blocks",
            json={"content": "Original", "order": 0},
        ).json()

        resp = client.put(
            f"/api/blocks/{block['id']}", json={"content": "Updated"}
        )
        assert resp.status_code == 200
        assert resp.json()["content"] == "Updated"

    def test_move_block_api(self, client):
        """PUT /api/blocks/{id}/move returns moved block."""
        page = client.post(
            "/api/pages", json={"title": "Python", "content": ""}
        ).json()
        b0 = client.post(
            f"/api/pages/{page['id']}/blocks",
            json={"content": "Block 0", "order": 0},
        ).json()
        b1 = client.post(
            f"/api/pages/{page['id']}/blocks",
            json={"content": "Block 1", "order": 1},
        ).json()

        # Move b1 under b0
        resp = client.put(
            f"/api/blocks/{b1['id']}/move",
            json={"parent_id": b0["id"], "order": 0},
        )
        assert resp.status_code == 200
        assert resp.json()["indent"] == 1

    def test_delete_block_api(self, client):
        """DELETE /api/blocks/{id} returns 204."""
        page = client.post(
            "/api/pages", json={"title": "Python", "content": ""}
        ).json()
        block = client.post(
            f"/api/pages/{page['id']}/blocks",
            json={"content": "To delete", "order": 0},
        ).json()

        resp = client.delete(f"/api/blocks/{block['id']}")
        assert resp.status_code == 204

    def test_block_edit_rebuilds_content(self, client):
        """Page content updated after block edit."""
        page = client.post(
            "/api/pages", json={"title": "Python", "content": ""}
        ).json()
        block = client.post(
            f"/api/pages/{page['id']}/blocks",
            json={"content": "Original content", "order": 0},
        ).json()

        client.put(
            f"/api/blocks/{block['id']}", json={"content": "New content"}
        )

        resp = client.get("/api/pages/Python")
        assert "New content" in resp.json()["page"]["content"]


class TestQueryEndpoints:
    def test_daily_notes_api(self, client):
        """GET /api/daily-notes returns paginated daily notes."""
        client.post(
            "/api/pages",
            json={"title": "November 1st, 2021", "content": "- Day 1"},
        )
        client.post(
            "/api/pages",
            json={"title": "November 2nd, 2021", "content": "- Day 2"},
        )

        resp = client.get("/api/daily-notes?limit=10")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        # Newest first
        assert data[0]["page"]["title"] == "November 2nd, 2021"

    def test_create_daily_note_api(self, client):
        """POST /api/daily-notes creates today's note."""
        resp = client.post("/api/daily-notes")
        assert resp.status_code == 201
        data = resp.json()
        assert data["title"] != ""

    def test_search_api(self, client):
        """GET /api/search?q= returns results."""
        client.post(
            "/api/pages",
            json={"title": "Python", "content": "- Snake programming"},
        )

        resp = client.get("/api/search?q=snake")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1
        assert data[0]["title"] == "Python"

    def test_browse_api(self, client):
        """GET /api/browse returns pages + tags with counts."""
        client.post(
            "/api/pages",
            json={"title": "Python", "content": "- Notes"},
        )

        resp = client.get("/api/browse")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1

    def test_recent_api(self, client):
        """GET /api/recent returns recently viewed."""
        client.post(
            "/api/pages",
            json={"title": "Python", "content": "- Notes"},
        )
        # Viewing the page records it as recent
        client.get("/api/pages/Python")

        resp = client.get("/api/recent")
        assert resp.status_code == 200
        titles = [p["title"] for p in resp.json()]
        assert "Python" in titles

    def test_autocomplete_api(self, client):
        """GET /api/autocomplete?q= returns matching titles."""
        client.post(
            "/api/pages",
            json={"title": "Python", "content": "content"},
        )
        client.post(
            "/api/pages",
            json={"title": "PyTorch", "content": "content"},
        )

        resp = client.get("/api/autocomplete?q=Py")
        assert resp.status_code == 200
        data = resp.json()
        assert "Python" in data
        assert "PyTorch" in data
