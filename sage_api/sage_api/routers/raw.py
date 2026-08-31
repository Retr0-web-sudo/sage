"""Raw material upload endpoint.
POST /v1/library/raw/upload with multipart or base64 content
writes the file into /opt/sage-data/library/archive/raw/."""
import os
import uuid
import base64
from pathlib import Path
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sage_api.auth import require_sage_key
from sage_api.config import settings

router = APIRouter(prefix="/v1/library/raw", tags=["raw"], dependencies=[Depends(require_sage_key)])

RAW_DIR = Path(settings.library_path) / "archive" / "raw"
META_DIR = Path(settings.library_path) / "archive" / "metadata"


class UploadRequest(BaseModel):
    filename: str
    content_b64: str  # base64-encoded file content
    source: str | None = None


@router.post("/upload")
def upload_raw(req: UploadRequest):
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    META_DIR.mkdir(parents=True, exist_ok=True)
    # Sanitize filename
    safe = "".join(c for c in req.filename if c.isalnum() or c in "._- ")
    if not safe:
        raise HTTPException(status_code=400, detail="invalid filename")
    # Avoid overwrites
    out_path = RAW_DIR / safe
    if out_path.exists():
        stem = out_path.stem
        suffix = out_path.suffix
        out_path = RAW_DIR / f"{stem}-{uuid.uuid4().hex[:8]}{suffix}"
    # Decode and write
    try:
        data = base64.b64decode(req.content_b64)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"base64 decode failed: {e}")
    out_path.write_bytes(data)
    # Write metadata
    meta = {
        "filename": out_path.name,
        "size": len(data),
        "uploaded_at": datetime.now().isoformat(),
        "source": req.source or "unknown",
        "mined": False,
    }
    (META_DIR / f"{out_path.name}.json").write_text(__import__("json").dumps(meta, indent=2), encoding="utf-8")
    return {"uploaded": True, "path": str(out_path), "size": len(data)}


@router.get("/list")
def list_raw():
    if not RAW_DIR.exists():
        return {"files": []}
    return {"files": sorted([f.name for f in RAW_DIR.iterdir() if f.is_file()])}
