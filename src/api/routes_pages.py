"""Page + bookmark API endpoints."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from src.api.deps import get_db
from src.api.models import (
    BacklinkResponse,
    BlockResponse,
    CreatePageRequest,
    PageDetailResponse,
    PageResponse,
    PageWithBacklinksResponse,
)
from src.database import (
    delete_page,
    get_backlinks,
    get_block_tree,
    get_bookmarked_pages,
    get_metadata,
    get_page,
    insert_page,
    record_page_view,
    toggle_bookmark,
)
from src.pages import create_page

router = APIRouter(prefix="/api")


def _page_response(row: sqlite3.Row) -> PageResponse:
    """Convert a DB row to a PageResponse."""
    return PageResponse(
        id=row["id"],
        title=row["title"],
        content=row["content"],
        bookmarked=bool(row["bookmarked"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _block_tree_to_response(nodes: list[dict]) -> list[BlockResponse]:
    """Convert get_block_tree() dicts to BlockResponse list."""
    return [
        BlockResponse(
            id=node["id"],
            content=node["content"],
            indent=node["indent"],
            order=node["order"],
            children=_block_tree_to_response(node.get("children", [])),
        )
        for node in nodes
    ]


@router.post("/pages", status_code=201)
def create_page_endpoint(
    req: CreatePageRequest, conn: sqlite3.Connection = Depends(get_db)
) -> PageResponse:
    page_id = create_page(conn, req.title, req.content)
    page = conn.execute("SELECT * FROM pages WHERE id = ?", (page_id,)).fetchone()
    return _page_response(page)


@router.get("/pages/{title}")
def get_page_endpoint(
    title: str, conn: sqlite3.Connection = Depends(get_db)
) -> PageWithBacklinksResponse:
    page = get_page(conn, title)
    if page is None:
        # Auto-create empty page if it has backlinks (implicit page from [[link]] references)
        backlinks_check = get_backlinks(conn, title)
        if backlinks_check:
            page_id = insert_page(conn, title, "")
            page = conn.execute("SELECT * FROM pages WHERE id = ?", (page_id,)).fetchone()
        else:
            raise HTTPException(status_code=404, detail="Page not found")

    record_page_view(conn, page["id"])

    block_tree = get_block_tree(conn, page["id"])
    blocks = _block_tree_to_response(block_tree)
    metadata = get_metadata(conn, page["id"])
    backlinks_raw = get_backlinks(conn, title)

    backlinks = [
        BacklinkResponse(
            source_page=bl["source_page_title"],
            block_content=bl["block_content"],
            children=_block_tree_to_response(bl.get("children", [])),
        )
        for bl in backlinks_raw
    ]

    page_detail = PageDetailResponse(
        id=page["id"],
        title=page["title"],
        content=page["content"],
        bookmarked=bool(page["bookmarked"]),
        blocks=blocks,
        metadata=metadata,
        created_at=str(page["created_at"]),
        updated_at=str(page["updated_at"]),
    )

    return PageWithBacklinksResponse(page=page_detail, backlinks=backlinks)


@router.delete("/pages/{page_id}", status_code=204)
def delete_page_endpoint(
    page_id: int, conn: sqlite3.Connection = Depends(get_db)
) -> None:
    delete_page(conn, page_id)


@router.put("/pages/{page_id}/bookmark")
def toggle_bookmark_endpoint(
    page_id: int, conn: sqlite3.Connection = Depends(get_db)
) -> PageResponse:
    toggle_bookmark(conn, page_id)
    page = conn.execute("SELECT * FROM pages WHERE id = ?", (page_id,)).fetchone()
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found")
    return _page_response(page)


@router.get("/bookmarks")
def get_bookmarks_endpoint(
    conn: sqlite3.Connection = Depends(get_db),
) -> list[PageResponse]:
    pages = get_bookmarked_pages(conn)
    return [_page_response(p) for p in pages]
