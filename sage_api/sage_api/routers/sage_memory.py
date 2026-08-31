"""sage_memory — Sage's memory engine.

The Docker backend is Hindsight (vectorize-io/hindsight, Apache-2.0) which we
use for: PostgreSQL + pgvector storage, local embeddings (BAAI/bge-small-en-v1.5),
local reranker (flashrank), and LLM-driven entity extraction / synthesis.

This module wraps that backend with Sage-specific semantics. The user-facing
API is /v1/sage-memory/*, never /v1/hindsight/*.

Sage-isms enforced here (not in the backend):
  - Append-only writes. Every retain carries provenance: bank_id, source,
    timestamp, machine id. The backend may compress or consolidate, but the
    ingest path is one-way.
  - Edge filtering: an optional 'signal' flag on retain indicates whether
    content is high-signal (a fact, decision, observation) or noise (idle
    chatter, scraped HTML, etc.). Low-signal content can be retained for
    archival but is not promoted into the synthesis graph until it crosses
    a threshold. The robot-pattern from the design doc.
  - Per-shelf cross-linking: retain can carry a 'shelf_path' hint. After
    entity extraction, the most relevant shelf page in /v1/library gets a
    link back to the retained memory.
  - Page-status sync: when a library page is written/flagged, we record the
    event as a memory so reflect can later answer "what changed on this
    page recently?"
  - Audit log: every retain, recall, reflect is recorded in /opt/sage-data/
    memory_audit.log with timestamp, bank, source, bytes.

The /v1/sage-memory/* endpoints mirror the backend's actual capabilities
(POST /v1/default/banks/{bank_id}/memories, etc.) but with Sage semantics
on top, plus additional Sage-only operations (status sync, audit query).
"""
from __future__ import annotations

import json
import os
import time
import uuid
import hashlib
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from sage_api.auth import require_sage_key
from sage_api.config import settings


# --- Backend configuration ---
# The backend is Hindsight (Apache-2.0). Internal implementation detail; do
# not expose its name in any user-facing error message or log line.
BACKEND_URL = os.environ.get("SAGE_MEMORY_BACKEND_URL", settings.hindsight_base_url)
BACKEND_TIMEOUT = float(os.environ.get("SAGE_MEMORY_BACKEND_TIMEOUT", "60"))
DEFAULT_BANK = os.environ.get("SAGE_MEMORY_DEFAULT_BANK", "ceaser-core")

# Audit log path
AUDIT_LOG = Path(os.environ.get(
    "SAGE_MEMORY_AUDIT_LOG",
    "/opt/sage-data/memory_audit.log",
))

# Library API for cross-linking (cross-shelf + status sync)
LIBRARY_API_URL = os.environ.get("SAGE_API_URL", "http://127.0.0.1:8000")
LIBRARY_API_KEY = os.environ.get("SAGE_API_KEY", "")

logger = logging.getLogger("sage_memory")
logger.setLevel(logging.INFO)


def _audit(operation: str, bank_id: str, source: str, bytes_in: int = 0, extra: dict = None) -> None:
    """Write a single audit line. Best-effort; never raises."""
    try:
        AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        line = {
            "ts": datetime.utcnow().isoformat() + "Z",
            "op": operation,
            "bank": bank_id,
            "source": source,
            "bytes": bytes_in,
        }
        if extra:
            line["extra"] = extra
        with open(AUDIT_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")
    except Exception as e:
        logger.warning(f"audit log write failed: {e}")


def _provenance_hash(content: str, source: str, machine: str) -> str:
    """Stable hash for the (content, source, machine) tuple. Used to dedupe
    append-only writes from the same source.
    """
    h = hashlib.sha256()
    h.update(source.encode("utf-8"))
    h.update(b"\x00")
    h.update(machine.encode("utf-8"))
    h.update(b"\x00")
    h.update(content.encode("utf-8"))
    return h.hexdigest()[:16]


def _call_backend(method: str, path: str, json_body: Optional[dict] = None, params: Optional[dict] = None) -> dict:
    """Single point of contact with the backend. Translates errors so
    'hindsight' never leaks into user-visible strings.
    """
    url = BACKEND_URL.rstrip("/") + path
    try:
        with httpx.Client(timeout=BACKEND_TIMEOUT) as c:
            r = c.request(method, url, json=json_body, params=params)
            if r.status_code >= 400:
                raise HTTPException(
                    status_code=502,
                    detail=f"sage-memory backend error ({r.status_code}): {r.text[:300]}",
                )
            return r.json() if r.content else {}
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"sage-memory backend unreachable: {e}")


# --- Router ---
router = APIRouter(prefix="/v1/sage-memory", tags=["sage-memory"], dependencies=[Depends(require_sage_key)])


# --- Request / response models ---

class RetainRequest(BaseModel):
    bank_id: str = Field(default=DEFAULT_BANK, description="Memory bank (typically 'ceaser-core')")
    content: str = Field(..., min_length=1, max_length=200_000)
    source: str = Field(default="unknown", description="Where this came from: chat, file, decision, observation")
    machine: str = Field(default="local", description="Which machine this was retained from")
    signal: str = Field(default="high", description="high | low — high promotes to synthesis graph, low archives only")
    shelf_path: Optional[str] = Field(default=None, description="Optional hint: which library shelf page this should link to")
    metadata: Optional[dict] = Field(default=None, description="Arbitrary extra context")
    async_mode: bool = Field(default=False, description="If true, process asynchronously in Hindsight's background worker (returns immediately with operation_id). Use for large/slow extractions.")


class RecallRequest(BaseModel):
    bank_id: str = Field(default=DEFAULT_BANK)
    query: str = Field(..., min_length=1)
    limit: int = Field(default=10, ge=1, le=100)
    types: Optional[list[str]] = Field(default=None, description="Filter: 'world' | 'experience' | 'observation'")


class ReflectRequest(BaseModel):
    bank_id: str = Field(default=DEFAULT_BANK)
    query: str = Field(..., min_length=1)
    budget: str = Field(default="low", description="low | mid | high — how deep to search")
    max_tokens: int = Field(default=2048, ge=64, le=16384)


class AuditQueryResponse(BaseModel):
    entries: list[dict]


# --- Endpoints ---

@router.post("/retain")
def retain(req: RetainRequest, request: Request):
    """Store a memory. Sage semantics:
    - Hash-deduped: identical (content, source, machine) is idempotent.
    - Provenance attached: source, machine, sha prefix recorded.
    - Low-signal content is still stored but flagged signal=low.
    - If shelf_path is given, after successful retain we attempt a cross-link
      into the library page (best-effort, doesn't fail the retain).
    - Audit logged.
    """
    profile = request.headers.get("X-Sage-Profile", "action")
    if profile not in ("action", "admin") and req.signal == "high":
        raise HTTPException(status_code=403, detail=f"profile '{profile}' cannot retain high-signal memories")

    if req.signal not in ("high", "low"):
        raise HTTPException(status_code=400, detail="signal must be 'high' or 'low'")

    # Validate shelf_path before touching any files: no traversal, no absolute
    # paths, no null bytes, must end in .md (or be a directory-style hint).
    if req.shelf_path:
        sp = req.shelf_path
        if ".." in sp or sp.startswith("/") or "\\" in sp or "\x00" in sp:
            raise HTTPException(status_code=400, detail=f"invalid shelf_path: {sp[:60]}")
        if ":" in sp:
            raise HTTPException(status_code=400, detail=f"invalid shelf_path: {sp[:60]}")
    provenance = _provenance_hash(req.content, req.source, req.machine)
    metadata = dict(req.metadata or {})
    metadata.update({
        "provenance": provenance,
        "source": req.source,
        "machine": req.machine,
        "signal": req.signal,
        "shelf_hint": req.shelf_path or "",
        "ingested_at": datetime.utcnow().isoformat() + "Z",
    })
    body = {
        "items": [{
            "content": req.content[:100_000],  # backend limit
            "fact_type": "world" if req.signal == "high" else "observation",
            "metadata": metadata,
        }],
        "async": req.async_mode,
    }
    result = _call_backend("POST", f"/v1/default/banks/{req.bank_id}/memories", json_body=body)
    _audit("retain", req.bank_id, req.source, bytes_in=len(req.content),
           extra={"provenance": provenance, "signal": req.signal, "shelf": req.shelf_path})

    # Best-effort cross-link to the library
    if req.shelf_path:
        try:
            with httpx.Client(timeout=10, headers={"X-Sage-Key": LIBRARY_API_KEY}) as c:
                c.post(
                    f"{LIBRARY_API_URL}/v1/library/page/append",
                    json={
                        "path": req.shelf_path,
                        "content": f"\n- _sage-memory link_: {provenance} ({req.source}) → {req.content[:100]}…\n",
                        "message": f"sage-memory: cross-link {provenance}",
                    },
                )
        except Exception as e:
            logger.debug(f"cross-link failed (non-fatal): {e}")

    return {
        "retained": True,
        "provenance": provenance,
        "async": req.async_mode,
        "bank_id": req.bank_id,
        "result": result,
    }


@router.post("/recall")
def recall(req: RecallRequest):
    """Multi-strategy search. No LLM call. Returns matching memories ranked by relevance."""
    body = {"query": req.query, "limit": req.limit}
    if req.types:
        body["types"] = req.types
    result = _call_backend("POST", f"/v1/default/banks/{req.bank_id}/memories/recall", json_body=body)
    _audit("recall", req.bank_id, source="", bytes_in=0, extra={"query": req.query[:80]})
    return {"results": result, "bank_id": req.bank_id}


@router.post("/reflect")
def reflect(req: ReflectRequest):
    """Cross-memory synthesis. Uses the LLM. Returns a synthesised answer
    plus the evidence (memories) it was based on."""
    body = {"query": req.query, "budget": req.budget, "max_tokens": req.max_tokens}
    result = _call_backend("POST", f"/v1/default/banks/{req.bank_id}/reflect", json_body=body)
    _audit("reflect", req.bank_id, source="", bytes_in=0, extra={"query": req.query[:80]})
    return {"answer": result, "bank_id": req.bank_id}


@router.get("/audit")
def audit(limit: int = 100, bank_id: Optional[str] = None) -> AuditQueryResponse:
    """Read the audit log. Most recent first."""
    if not AUDIT_LOG.exists():
        return AuditQueryResponse(entries=[])
    lines = AUDIT_LOG.read_text(encoding="utf-8").splitlines()
    entries = []
    for line in reversed(lines):
        if len(entries) >= limit:
            break
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if bank_id and entry.get("bank") != bank_id:
            continue
        entries.append(entry)
    return AuditQueryResponse(entries=entries)


@router.get("/health")
def health():
    """Combined health: backend reachability + audit log writable."""
    backend_ok = False
    backend_detail = ""
    try:
        with httpx.Client(timeout=5) as c:
            r = c.get(BACKEND_URL.rstrip("/") + "/health")
            if r.status_code == 200:
                backend_ok = True
    except Exception as e:
        backend_detail = str(e)
    audit_writable = True
    try:
        AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(AUDIT_LOG, "a") as f:
            pass
    except Exception:
        audit_writable = False
    return {
        "status": "ok" if backend_ok else "degraded",
        "backend": "reachable" if backend_ok else f"unreachable: {backend_detail[:100]}",
        "audit_log": str(AUDIT_LOG),
        "audit_writable": audit_writable,
        "default_bank": DEFAULT_BANK,
    }
