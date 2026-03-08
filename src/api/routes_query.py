"""Search, browse, daily notes, recent, and autocomplete endpoints."""

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Query

from src.api.deps import get_db
from src.api.models import (
    BrowseItemResponse,
    DailyNoteResponse,
    PageResponse,
    SearchResultResponse,
)
from src.database import (
    autocomplete_pages,
    get_browse_list,
    get_daily_notes,
    get_page,
    get_recent_pages,
    insert_page,
    search,
)
router = APIRouter(prefix="/api")


def _page_response(row: sqlite3.Row) -> PageResponse:
    return PageResponse(
        id=row["id"],
        title=row["title"],
        content=row["content"],
        bookmarked=bool(row["bookmarked"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _today_title() -> str:
    """Generate today's daily note title in Roam format."""
    today = date.today()
    day = today.day
    if 11 <= day <= 13:
        suffix = "th"
    elif day % 10 == 1:
        suffix = "st"
    elif day % 10 == 2:
        suffix = "nd"
    elif day % 10 == 3:
        suffix = "rd"
    else:
        suffix = "th"
    return today.strftime(f"%B {day}{suffix}, %Y")


@router.get("/daily-notes")
def get_daily_notes_endpoint(
    before: str | None = None,
    limit: int = 10,
    conn: sqlite3.Connection = Depends(get_db),
) -> list[DailyNoteResponse]:
    notes = get_daily_notes(conn, before=before, limit=limit)
    today_title = _today_title()
    return [
        DailyNoteResponse(
            page=_page_response(n),
            is_today=(n["title"] == today_title),
        )
        for n in notes
    ]


@router.post("/daily-notes", status_code=201)
def create_daily_note_endpoint(
    conn: sqlite3.Connection = Depends(get_db),
) -> PageResponse:
    title = _today_title()
    existing = get_page(conn, title)
    if existing:
        return _page_response(existing)
    page_id = insert_page(conn, title, "")
    page = conn.execute("SELECT * FROM pages WHERE id = ?", (page_id,)).fetchone()
    return _page_response(page)


@router.get("/search")
def search_endpoint(
    q: str = Query(default=""),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[SearchResultResponse]:
    if not q.strip():
        return []
    results = search(conn, q)
    return [
        SearchResultResponse(
            id=r["id"],
            title=r["title"],
            snippet=r["snippet"],
        )
        for r in results
    ]


@router.get("/browse")
def browse_endpoint(
    q: str | None = None,
    conn: sqlite3.Connection = Depends(get_db),
) -> list[BrowseItemResponse]:
    items = get_browse_list(conn, query=q)
    return [
        BrowseItemResponse(
            title=item["title"],
            ref_count=item["ref_count"],
            last_ref_date=item["last_ref_date"],
            item_type=item["item_type"],
        )
        for item in items
    ]


@router.get("/recent")
def recent_endpoint(
    limit: int = 20,
    conn: sqlite3.Connection = Depends(get_db),
) -> list[PageResponse]:
    pages = get_recent_pages(conn, limit=limit)
    return [
        PageResponse(
            id=p["id"],
            title=p["title"],
            content="",
            bookmarked=False,
            created_at="",
            updated_at=str(p["updated_at"]),
        )
        for p in pages
    ]


@router.get("/autocomplete")
def autocomplete_endpoint(
    q: str = Query(default=""),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[str]:
    if not q.strip():
        return []
    return autocomplete_pages(conn, q)
