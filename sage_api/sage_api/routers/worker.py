"""Worker queue bridge — enqueue jobs from the API into the worker's SQLite queue.

sage-api runs as the 'sage' user, same as sage-worker, so it can write directly
to /opt/sage-worker/queue.db. This is the interface the miner (and future
callers) use to queue work without blocking on LLM latency.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from sage_api.auth import require_sage_key


QUEUE_DB = Path(os.environ.get("SAGE_WORKER_QUEUE_DB", "/opt/sage-worker/queue.db"))

router = APIRouter(prefix="/v1/worker", tags=["worker"], dependencies=[Depends(require_sage_key)])


class EnqueueRequest(BaseModel):
    type: str = Field(..., description="Job type: mine, consolidate, validate, opendesign_sync")
    payload: dict = Field(default_factory=dict)


class EnqueueResult(BaseModel):
    enqueued: bool
    job_id: int
    type: str


@router.post("/enqueue")
def enqueue(req: EnqueueRequest) -> EnqueueResult:
    """Add a job to the worker queue. Returns immediately — the worker
    picks it up on its next poll cycle."""
    if not QUEUE_DB.exists():
        raise HTTPException(status_code=500, detail=f"worker queue not found at {QUEUE_DB}")
    try:
        conn = sqlite3.connect(str(QUEUE_DB), timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        cur = conn.execute(
            "INSERT INTO jobs (type, payload, status, created_at) VALUES (?, ?, 'pending', ?)",
            (req.type, json.dumps(req.payload), time.time()),
        )
        conn.commit()
        conn.close()
        return EnqueueResult(enqueued=True, job_id=cur.lastrowid, type=req.type)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"enqueue failed: {e}")


class QueueStats(BaseModel):
    pending: int = 0
    claimed: int = 0
    done: int = 0
    failed: int = 0


@router.get("/queue")
def queue_stats() -> QueueStats:
    """Current worker queue state."""
    if not QUEUE_DB.exists():
        return QueueStats()
    try:
        conn = sqlite3.connect(str(QUEUE_DB), timeout=10)
        conn.row_factory = sqlite3.Row
        stats = {r["status"]: r["n"] for r in conn.execute(
            "SELECT status, COUNT(*) AS n FROM jobs GROUP BY status"
        ).fetchall()}
        conn.close()
        return QueueStats(
            pending=stats.get("pending", 0),
            claimed=stats.get("claimed", 0),
            done=stats.get("done", 0),
            failed=stats.get("failed", 0),
        )
    except Exception:
        return QueueStats()
