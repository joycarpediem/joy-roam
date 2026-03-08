"""FastAPI app with CORS, lifespan, and route mounting."""

import sqlite3
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routes_blocks import router as blocks_router
from src.api.routes_pages import router as pages_router
from src.api.routes_query import router as query_router
from src.backup import backup_on_startup
from src.config import BACKUP_DIR, DB_PATH
from src.database import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize DB and backup on startup, close on shutdown."""
    # init_db ensures schema exists, runs integrity check
    setup_conn = init_db(DB_PATH)
    setup_conn.close()
    # Reopen with check_same_thread=False: FastAPI runs sync endpoints in a
    # thread pool, so the connection is accessed from worker threads.
    # Safe for single-user local app with WAL mode.
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    backup_on_startup(DB_PATH, BACKUP_DIR)
    app.state.db = conn
    yield
    conn.close()


app = FastAPI(title="Joy-Roam", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(pages_router)
app.include_router(blocks_router)
app.include_router(query_router)


@app.get("/api/health")
def health_check():
    return {"status": "ok"}
