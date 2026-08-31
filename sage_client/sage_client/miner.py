"""Miner: upload local files to Sage's archive and enqueue mining jobs.

Used by the `sage mine` CLI command. Reads a file or directory, uploads
each eligible markdown file to the server archive, and enqueues a mine job
per file so the server's worker can process them asynchronously.
"""
from __future__ import annotations

import os
import json
import base64
import urllib.request
import urllib.error
from pathlib import Path


def _post(t: "Transport", path: str, body: dict, timeout: int = 60):
    req = urllib.request.Request(
        f"{t.base_url}{path}",
        headers={"X-Sage-Key": t.api_key, "Content-Type": "application/json"},
        data=json.dumps(body).encode(),
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {}
    except Exception as e:
        return 0, {"error": f"{type(e).__name__}: {e}"}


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


def mine_path(path: str, dry_run: bool = False, max_bytes: int = 20_000) -> int:
    from sage_client.transport import Transport
    from sage_client.config import load_config

    config = load_config()
    t = Transport(config)
    root = Path(path)
    if not root.exists():
        print(f"path not found: {path}")
        return 0

    # Collect files
    files = []
    if root.is_file():
        files = [root]
    else:
        for p in sorted(root.rglob("*.md")):
            if p.stat().st_size > max_bytes:
                continue
            if p.stat().st_size < 200:
                continue
            files.append(p)

    print(f"Mining {len(files)} files from {path} ...")
    ok = 0
    for p in files:
        rel = str(p.relative_to(root)) if root.is_dir() else p.name
        content = p.read_text(encoding="utf-8", errors="replace")
        shelf = shelf_for_path(rel)
        if dry_run:
            print(f"  [dry] {rel[:60]:60s} -> {shelf}")
            ok += 1
            continue
        s, body = _post(t, "/v1/library/raw/upload", {
            "filename": rel.replace("/", "__"),
            "content_b64": base64.b64encode(content.encode()).decode(),
            "source": f"mine-cli:{rel}",
        })
        if s != 200:
            print(f"  [FAIL] {rel[:60]:60s} upload {s}")
            continue
        s2, b2 = _post(t, "/v1/worker/enqueue", {
            "type": "mine",
            "payload": {"raw_path": body["path"], "target_shelf": shelf, "bank_id": config.bank_id},
        }, timeout=30)
        if s2 == 200:
            print(f"  [ok]   {rel[:60]:60s} -> {shelf} job={b2.get('job_id')}")
            ok += 1
        else:
            print(f"  [FAIL] {rel[:60]:60s} enqueue {s2}")
    t.close()
    return ok
