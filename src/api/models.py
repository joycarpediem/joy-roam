"""Pydantic request/response models for the API."""

from __future__ import annotations

from pydantic import BaseModel


# --- Request models ---


class CreatePageRequest(BaseModel):
    title: str
    content: str = ""


class CreateBlockRequest(BaseModel):
    content: str = ""
    parent_id: int | None = None
    order: int = 0


class UpdateBlockRequest(BaseModel):
    content: str


class MoveBlockRequest(BaseModel):
    parent_id: int | None = None
    order: int


# --- Response models ---


class BlockResponse(BaseModel):
    id: int
    content: str
    indent: int
    order: int
    children: list[BlockResponse] = []


class PageResponse(BaseModel):
    id: int
    title: str
    content: str
    bookmarked: bool
    created_at: str
    updated_at: str


class PageDetailResponse(BaseModel):
    id: int
    title: str
    content: str
    bookmarked: bool
    blocks: list[BlockResponse]
    metadata: dict[str, str]
    created_at: str
    updated_at: str


class BacklinkResponse(BaseModel):
    source_page: str
    block_content: str
    children: list[BlockResponse]


class PageWithBacklinksResponse(BaseModel):
    page: PageDetailResponse
    backlinks: list[BacklinkResponse]


class SearchResultResponse(BaseModel):
    id: int
    title: str
    snippet: str


class BrowseItemResponse(BaseModel):
    title: str
    ref_count: int
    last_ref_date: str | None
    item_type: str


class DailyNoteResponse(BaseModel):
    page: PageResponse
    is_today: bool
