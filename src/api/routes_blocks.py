"""Block CRUD API endpoints."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from src.api.deps import get_db
from src.api.models import (
    BlockResponse,
    CreateBlockRequest,
    MoveBlockRequest,
    UpdateBlockRequest,
)
from src.api.routes_pages import _block_tree_to_response
from src.database import (
    _get_block_children,
    create_block,
    delete_block,
    move_block,
    update_block_content,
)

router = APIRouter(prefix="/api")


def _get_block_response(conn: sqlite3.Connection, block_id: int) -> BlockResponse:
    """Fetch a block and its children as a BlockResponse."""
    row = conn.execute(
        'SELECT id, content, indent, "order" FROM blocks WHERE id = ?',
        (block_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Block not found")

    children = _get_block_children(conn, block_id)

    return BlockResponse(
        id=row["id"],
        content=row["content"],
        indent=row["indent"],
        order=row["order"],
        children=_block_tree_to_response(children),
    )


@router.post("/pages/{page_id}/blocks", status_code=201)
def create_block_endpoint(
    page_id: int,
    req: CreateBlockRequest,
    conn: sqlite3.Connection = Depends(get_db),
) -> BlockResponse:
    block_id = create_block(
        conn, page_id, req.content, parent_id=req.parent_id, order=req.order
    )
    return _get_block_response(conn, block_id)


@router.put("/blocks/{block_id}")
def update_block_endpoint(
    block_id: int,
    req: UpdateBlockRequest,
    conn: sqlite3.Connection = Depends(get_db),
) -> BlockResponse:
    update_block_content(conn, block_id, req.content)
    return _get_block_response(conn, block_id)


@router.put("/blocks/{block_id}/move")
def move_block_endpoint(
    block_id: int,
    req: MoveBlockRequest,
    conn: sqlite3.Connection = Depends(get_db),
) -> BlockResponse:
    move_block(conn, block_id, new_parent_id=req.parent_id, new_order=req.order)
    return _get_block_response(conn, block_id)


@router.delete("/blocks/{block_id}", status_code=204)
def delete_block_endpoint(
    block_id: int, conn: sqlite3.Connection = Depends(get_db)
) -> None:
    delete_block(conn, block_id)
