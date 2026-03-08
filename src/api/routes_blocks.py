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
from src.database import (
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

    children = conn.execute(
        'SELECT id, content, indent, "order" FROM blocks '
        'WHERE parent_id = ? ORDER BY "order"',
        (block_id,),
    ).fetchall()

    return BlockResponse(
        id=row["id"],
        content=row["content"],
        indent=row["indent"],
        order=row["order"],
        children=[_get_block_response(conn, c["id"]) for c in children],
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
