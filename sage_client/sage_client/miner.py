"""Miner: upload local files to Sage's archive and enqueue mining jobs.

Used by the `sage mine` CLI command. Reads a file or directory, uploads
each eligible markdown file to the server archive, and enqueues a mine job
per file so the server's worker can process them asynchronously.
"""
from __future__ import annotations

import base64
from pathlib import Path


def shelf_for_path(rel: str) -> str:
    rel = rel.replace("\\", "/")
    if "People" in rel or "/People" in rel:
        return "People"
    if "LetiAfa" in rel or "VR Centre" in rel or "CeaserTech" in rel:
        return "Work"
    if "Kaah" in rel or "Amoah" in rel:
        return "Work"
    if "Emotional" in rel or "Faith" in rel:
        return "Emotional"
    if "Health" in rel:
        return "Health"
    if "Money" in rel or "Financ" in rel:
        return "Money"
    if "Learning" in rel or "ADHD" in rel or "Cert" in rel or "School" in rel or "Game Dev" in rel:
        return "Learning"
    if "Anime" in rel or "Music" in rel or "Creative" in rel or "Media" in rel:
        return "Creative"
    if "Research" in rel or "Projection" in rel or "Drone" in rel or "AI" in rel or "Tech" in rel:
        return "TechVentures"
    if "Artifact" in rel or "Game" in rel or "ShatterHold" in rel or "Karmzah" in rel:
        return "Artifacts"
    return "Work"


def _eligible_files(root: Path, max_bytes: int) -> list[Path]:
    if root.is_symlink() or not root.exists():
        raise ValueError(f"Missing or symlinked input: {root}")
    if root.is_file():
        candidates = [root]
    elif root.is_dir():
        candidates = sorted(root.rglob("*.md"))
    else:
        raise ValueError(f"Unsupported input: {root}")
    files = []
    for path in candidates:
        rel = path.relative_to(root) if root.is_dir() else Path(path.name)
        # Do not discover hidden files, or follow symbolic links to documents
        # the operator did not select. Explicit single input still must be Markdown.
        if any(part.startswith(".") for part in rel.parts) or path.is_symlink() or not path.is_file():
            continue
        if root.is_dir() and any(parent.is_symlink() for parent in path.parents if parent != root and root in parent.parents):
            continue
        if path.suffix.lower() != ".md" or path.stat().st_size > max_bytes:
            continue
        if root.is_dir() and path.stat().st_size < 200:
            continue
        files.append(path)
    return files


def mine_path(path: str, dry_run: bool = False, max_bytes: int = 20_000) -> int:
    from sage_client.transport import Transport
    from sage_client.config import load_config

    root = Path(path)
    if not 1 <= max_bytes <= 200_000:
        raise ValueError("max_bytes must be between 1 and 200000")
    files = _eligible_files(root, max_bytes)
    if not files:
        raise ValueError("No eligible Markdown files; check file size and directory selection")
    print(f"{'Previewing' if dry_run else 'Mining'} {len(files)} files from {path} ...")

    def relative(file):
        return str(file.relative_to(root)) if root.is_dir() else file.name

    # A true local preview never reads API credentials, opens a transport,
    # reads manuscript contents, or schedules remote jobs.
    if dry_run:
        for file in files:
            rel = relative(file)
            print(f"  [dry] {rel[:60]:60s} -> {shelf_for_path(rel)}")
        return len(files)

    config = load_config()
    count = 0
    with Transport(config, timeout=60) as transport:
        for file in files:
            rel = relative(file)
            try:
                # Recheck the byte limit immediately before upload; do not
                # silently truncate or replace invalid UTF-8 document content.
                data = file.read_bytes()
                if len(data) > max_bytes:
                    raise ValueError("File grew beyond configured limit")
                data.decode("utf-8-sig")
                encoded = base64.b64encode(data).decode("ascii")
                uploaded = transport.post("/v1/library/raw/upload", {
                    "filename": rel.replace("\\", "__").replace("/", "__"),
                    "content_b64": encoded, "source": f"mine-cli:{rel}",
                })
                if not isinstance(uploaded, dict) or not uploaded.get("uploaded") or not uploaded.get("path"):
                    raise RuntimeError("Upload response did not confirm success")
            except Exception:
                print(f"  [FAIL] {rel[:60]:60s} upload failed")
                continue
            try:
                job = transport.post("/v1/worker/enqueue", {"type": "mine", "payload": {
                    "raw_path": uploaded["path"], "target_shelf": shelf_for_path(rel), "bank_id": config.bank_id}})
                if not isinstance(job, dict) or not job.get("job_id"):
                    raise RuntimeError("Queue response did not identify a job")
            except Exception:
                print(f"  [FAIL] {rel[:60]:60s} uploaded, but enqueue was not confirmed; review archive before retry")
                continue
            print(f"  [ok]   {rel[:60]:60s} -> {shelf_for_path(rel)} job={job['job_id']}")
            count += 1
    if count != len(files):
        raise RuntimeError(f"Only {count} of {len(files)} files were queued; check reported failures")
    return count
