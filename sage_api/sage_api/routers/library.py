import os, re, subprocess
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from sage_api.auth import require_sage_key
from sage_api.config import settings

router = APIRouter(prefix="/v1/library", tags=["library"], dependencies=[Depends(require_sage_key)])

LIB = Path(settings.library_path)

# Map a path string like "shelves/Work/X.md" -> absolute path under LIB
def resolve(path: str) -> Path:
    # Strip leading /, reject path traversal
    p = (LIB / path).resolve()
    if LIB.resolve() not in p.parents and p != LIB.resolve():
        raise HTTPException(status_code=400, detail="path escapes library root")
    return p

def safe_filename(path: str) -> str:
    # Allow alphanumerics, hyphens, underscores, dots, slashes
    if not re.match(r"^[a-zA-Z0-9._/-]+$", path):
        raise HTTPException(status_code=400, detail=f"invalid path: {path!r}")
    if ".." in path.split("/"):
        raise HTTPException(status_code=400, detail="path traversal not allowed")
    return path

def git_commit(path: str, message: str) -> Optional[str]:
    """Auto-commit a write to the library. Returns commit hash or None on failure."""
    try:
        subprocess.run(
            ["git", "-C", str(LIB), "add", path],
            check=True, capture_output=True, timeout=10,
        )
        result = subprocess.run(
            ["git", "-C", str(LIB), "commit", "-m", message],
            capture_output=True, timeout=10,
        )
        if result.returncode != 0:
            return None
        h = subprocess.run(
            ["git", "-C", str(LIB), "rev-parse", "HEAD"],
            capture_output=True, timeout=10, text=True,
        )
        return h.stdout.strip() if h.returncode == 0 else None
    except Exception:
        return None

class WritePageRequest(BaseModel):
    path: str
    content: str
    message: Optional[str] = None

class AppendRequest(BaseModel):
    path: str
    content: str
    message: Optional[str] = None

class StatusRequest(BaseModel):
    path: str
    status: str

class FlagRequest(BaseModel):
    path: str
    flag: str  # "consolidation" or "split"

@router.get("/catalog")
def get_catalog():
    p = LIB / "catalog.md"
    if not p.exists():
        raise HTTPException(status_code=404, detail="catalog not found")
    return {"content": p.read_text(encoding="utf-8")}

@router.get("/desk")
def list_desk():
    p = LIB / "desk"
    if not p.exists():
        return {"pages": []}
    pages = sorted([f.name for f in p.iterdir() if f.is_file() and f.suffix == ".md"])
    return {"pages": pages}

@router.get("/page")
def get_page(path: str = Query(...)):
    safe_filename(path)
    p = resolve(path)
    if not p.exists() or not p.is_file():
        raise HTTPException(status_code=404, detail=f"page not found: {path}")
    return {"path": path, "content": p.read_text(encoding="utf-8")}

@router.post("/page")
def write_page(req: WritePageRequest):
    safe_filename(req.path)
    p = resolve(req.path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(req.content, encoding="utf-8")
    msg = req.message or f"write: {req.path}"
    h = git_commit(req.path, msg)
    return {"written": True, "path": req.path, "commit": h}

@router.post("/page/append")
def append_page(req: AppendRequest):
    safe_filename(req.path)
    p = resolve(req.path)
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("", encoding="utf-8")
    with open(p, "a", encoding="utf-8") as f:
        f.write(req.content if req.content.startswith("\n") else "\n" + req.content)
    msg = req.message or f"append: {req.path}"
    h = git_commit(req.path, msg)
    return {"appended": True, "path": req.path, "commit": h}

@router.post("/page/status")
def update_status(req: StatusRequest):
    safe_filename(req.path)
    p = resolve(req.path)
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"page not found: {req.path}")
    text = p.read_text(encoding="utf-8")
    # Replace or insert the Status: line
    new_line = f"Status: {req.status}"
    if re.search(r"^Status:\s*.*$", text, re.M):
        text = re.sub(r"^Status:\s*.*$", new_line, text, count=1, flags=re.M)
    else:
        # Insert at end with a blank line
        if not text.endswith("\n"):
            text += "\n"
        text += f"\n{new_line}\n"
    p.write_text(text, encoding="utf-8")
    h = git_commit(req.path, f"status: {req.path} -> {req.status}")
    return {"updated": True, "path": req.path, "status": req.status, "commit": h}

@router.post("/page/flag")
def flag_page(req: FlagRequest):
    """Flag a page for consolidation or split. Adds a flag line to the front matter."""
    safe_filename(req.path)
    p = resolve(req.path)
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"page not found: {req.path}")
    text = p.read_text(encoding="utf-8")
    flag_line = f"Flag: {req.flag}"
    if flag_line in text:
        return {"flagged": False, "reason": "already flagged", "path": req.path}
    if not text.endswith("\n"):
        text += "\n"
    text += f"\n{flag_line}\n"
    p.write_text(text, encoding="utf-8")
    h = git_commit(req.path, f"flag: {req.flag} on {req.path}")
    return {"flagged": True, "path": req.path, "flag": req.flag, "commit": h}

@router.get("/shelf/{name}")
def list_shelf(name: str):
    if not re.match(r"^[a-zA-Z0-9_-]+$", name):
        raise HTTPException(status_code=400, detail="invalid shelf name")
    p = LIB / "shelves" / name
    if not p.exists() or not p.is_dir():
        raise HTTPException(status_code=404, detail=f"shelf not found: {name}")
    pages = sorted([f.name for f in p.iterdir() if f.is_file() and f.suffix == ".md"])
    return {"shelf": name, "pages": pages}

@router.get("/shelves")
def list_shelves():
    p = LIB / "shelves"
    if not p.exists():
        return {"shelves": []}
    return {"shelves": sorted([d.name for d in p.iterdir() if d.is_dir()])}
