"""Bulk mining: upload learning-layer material to the server, queue mining jobs.

Reads the real knowledge vault at D:\learning-layer\, uploads each meaningful
file to the sage-api archive endpoint, and enqueues a mining job per file.
The server's worker picks them up, retains them into sage-memory (with LLM
extraction via OpenRouter), and cross-links them into the library shelves.

Usage:
  python scripts/mine_library.py                    # mine everything
  python scripts/mine_library.py --limit 10         # test on 10 files
  python scripts/mine_library.py --only-bb         # only 00-Brain/ files
"""
import os
import sys
import json
import base64
import argparse
import urllib.request
import urllib.error
from pathlib import Path


# These match the sage-api env on the VPS
API_URL = os.environ.get("SAGE_BASE_URL", "http://161.97.97.88")
API_KEY = os.environ.get("SAGE_API_KEY", "")


def http_post(path: str, body: dict, timeout: int = 60) -> tuple[int, dict]:
    req = urllib.request.Request(
        f"{API_URL}{path}",
        headers={"X-Sage-Key": API_KEY, "Content-Type": "application/json"},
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
            return e.code, {"raw": "<unreadable>"}


def http_get(path: str, timeout: int = 30) -> tuple[int, object]:
    req = urllib.request.Request(f"{API_URL}{path}", headers={"X-Sage-Key": API_KEY})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode()
            try: return r.status, json.loads(raw)
            except: return r.status, raw
    except urllib.error.HTTPError as e:
        return e.code, {}


def shelf_for_path(rel: str) -> str | None:
    """Heuristic shelf routing based on the path under learning-layer/."""
    rel = rel.replace("\\", "/")
    if rel.startswith("00-Brain/People/"):
        return "People"
    if rel.startswith("00-Brain/") and "LetiAfa" in rel:
        return "Work"
    if rel.startswith("00-Brain/") and "CeaserTech" in rel:
        return "Work"
    if rel.startswith("00-Brain/") and ("Kaah" in rel or "Kilo" in rel):
        return "Work"
    if rel.startswith("10-People/") or "/People —" in rel:
        return "People"
    if rel.startswith("00-Brain/Emotional") or "Emotional" in rel or "Emotional" in rel or "Faith" in rel or "Spiritual" in rel or "Religion" in rel:
        return "Emotional"
    if rel.startswith("00-Brain/Health") or "Health" in rel:
        return "Health"
    if rel.startswith("00-Brain/Money") or "Money" in rel:
        return "Money"
    if "Learning" in rel or "ADHD" in rel or "Certif" in rel or "Cert" in rel or "Game Dev" in rel:
        return "Learning"
    if "Anime" in rel or "Music" in rel or "Creative" in rel or "Movie" in rel or "Show" in rel:
        return "Creative"
    if "Research" in rel or "Projection" in rel or "Drone" in rel or "Local Inference" in rel or "3D Animation" in rel:
        return "TechVentures"
    if "Artifact" in rel or "Game" in rel or "Timebound" in rel or "ShatterHold" in rel or "Karmzah" in rel:
        return "Artifacts"
    return "Work"  # default: it's likely a Work doc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=r"D:\learning-layer",
                    help="Root directory of the local knowledge vault")
    ap.add_argument("--limit", type=int, default=0, help="Max files to process (0 = no limit)")
    ap.add_argument("--only-bb", action="store_true", help="Only 00-Brain/ files (smaller, higher signal)")
    ap.add_argument("--skip-100-library", action="store_true", default=True, help="Skip files already in 100-Library")
    ap.add_argument("--dry-run", action="store_true", help="Don't actually upload/enqueue")
    ap.add_argument("--max-bytes", type=int, default=20_000, help="Skip files larger than this")
    args = ap.parse_args()

    if not API_KEY:
        print("SAGE_API_KEY env var is required")
        sys.exit(1)

    print(f"=== Mining {args.root} -> {API_URL} ===")
    print(f"    limit={args.limit}  only-bb={args.only_bb}  dry-run={args.dry_run}  max-bytes={args.max_bytes}")

    # Health check first
    s, _ = http_get("/health")
    print(f"  health: {s}")
    if s != 200:
        print("Sage is not healthy, aborting")
        sys.exit(1)

    root = Path(args.root)
    if not root.exists():
        print(f"Root {args.root} does not exist")
        sys.exit(1)

    # Collect candidate files
    candidates = []
    for p in root.rglob("*.md"):
        rel = str(p.relative_to(root)).replace("\\", "/")
        if args.skip_100_library and rel.startswith("100-Library/"):
            continue
        if args.only_bb and not rel.startswith("00-Brain/"):
            continue
        if p.stat().st_size > args.max_bytes:
            continue
        if p.stat().st_size < 200:  # too small to be meaningful
            continue
        candidates.append((p, rel))

    candidates.sort(key=lambda x: x[1])
    if args.limit > 0:
        candidates = candidates[:args.limit]

    print(f"  candidates: {len(candidates)}")

    uploaded = 0
    enqueued = 0
    failed = 0
    for i, (path, rel) in enumerate(candidates, 1):
        content = path.read_text(encoding="utf-8", errors="replace")
        shelf = shelf_for_path(rel)
        print(f"  [{i:3d}/{len(candidates)}] {rel[:70]:70s}  -> {shelf}", end="", flush=True)
        if args.dry_run:
            print("  (dry)")
            continue
        # 0. Skip if already uploaded (resume support)
        archive_name = rel.replace("/", "__")
        try:
            s_list, list_body = http_get("/v1/library/raw/list")
            if s_list == 200 and archive_name in list_body.get("files", []):
                print("  (skip, already mined)")
                continue
        except Exception:
            pass
        # 1. Upload to raw archive
        s, body = http_post("/v1/library/raw/upload", {
            "filename": rel.replace("/", "__"),
            "content_b64": base64.b64encode(content.encode()).decode(),
            "source": f"mining:{rel}",
        })
        if s != 200:
            print(f"  upload fail: {s} {body}")
            failed += 1
            continue
        uploaded_path = body["path"]
        uploaded += 1
        # 2. Enqueue mining job via the worker queue (write directly to /opt/sage-worker/queue.db over SSH)
        # Easier: call the worker's enqueue endpoint. But we don't have one exposed.
        # Use the worker's underlying mechanism: write a job to the queue via sage-api enqueue endpoint.
        # For now, retain directly into sage-memory ourselves (the mining job can be re-run).
        # 2. Enqueue a mining job for the worker to process (non-blocking)
        s2, body2 = http_post("/v1/worker/enqueue", {
            "type": "mine",
            "payload": {
                "raw_path": uploaded_path,
                "target_shelf": shelf,
                "bank_id": "ceaser-core",
            },
        }, timeout=30)
        if s2 != 200:
            print(f"  enqueue fail: {s2} {body2}")
            failed += 1
        else:
            print(f"  ok  job_id={body2.get('job_id','?')}")
            enqueued += 1

    print()
    print(f"=== Done ===")
    print(f"  uploaded: {uploaded}")
    print(f"  retained: {enqueued}")
    print(f"  failed:   {failed}")


if __name__ == "__main__":
    main()
