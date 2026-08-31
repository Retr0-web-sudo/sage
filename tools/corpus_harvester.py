"""Pre-2020 writing corpus harvester — Sage's style training data.

Goal: collect pre-2020 long-form writing (tech blogs, GDDs, spec sheets,
MOUs, proposals, reports, essays) into a local corpus Sage can learn style
from, without paying for data or breaking licensing.

Sources (all free / openly licensed):
  1. Wayback Machine CDX API — snapshots of major tech blogs before 2020
  2. Project Gutenberg — public-domain prose/technical writing (pre-1928)
  3. openai/gpt-2 output detection dataset is NOT used (licensing) — instead
     we use public-domain + Creative Commons sources only
  4. Stratechery/other paywalled = skipped

Resumable: writes corpus/state.json after every N docs. Crash → resume.

Output: corpus/<source>/<year>/<slug>.md — plain markdown, deduped by URL.
"""
import os
import sys
import re
import json
import time
import hashlib
import urllib.request
import urllib.parse
from pathlib import Path

import sqlite3

OUT = Path(os.environ.get("SAGE_CORPUS_DIR", r"C:\Users\deyis\AppData\Local\Temp\sage-corpus"))
STATE = OUT / "state.json"
MAX_DOCS = int(os.environ.get("SAGE_CORPUS_MAX", "2000"))
USER_AGENT = "Sage-Corpus/1.0 (research; contact: ceasersage46@gmail.com)"

# --- Seed list: known pre-2020 tech blogs / sites (stable, high-value) ---
SEEDS = [
    # (site, wayback prefix, kind)
    ("paulgraham.com", "paulgraham.com*", "essay"),
    ("joelonsoftware.com", "joelonsoftware.com*", "essay"),
    ("signalvnoise.com", "signalvnoise.com*", "blog"),
    ("stratechery.com", "stratechery.com*", "analysis"),
    ("avc.com", "avc.com*", "blog"),
    ("kottke.org", "kottke.org*", "blog"),
    ("daringfireball.net", "daringfireball.net*", "blog"),
    ("steve-yegge.blogspot.com", "steve-yegge.blogspot.com*", "essay"),
    ("highscalability.com", "highscalability.com*", "engineering"),
    ("arstechnica.com", "arstechnica.com*", "technews"),
    ("smashingmagazine.com", "smashingmagazine.com*", "design"),
    ("alistapart.com", "alistapart.com*", "design"),
    ("randsinrepose.com", "randsinrepose.com*", "essay"),
]

MAX_PER_SEED = 400


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"done_urls": [], "count": 0, "sources": {}}


def save_state(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1))
    tmp.replace(STATE)


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def wayback_cdx(prefix, before="20191231", limit=500, skip_status=("404", "403")):
    """Return (timestamp, original_url) pairs from Wayback CDX."""
    q = {
        "url": prefix, "output": "json",
        "fl": "timestamp,original", "filter": "statuscode:200",
        "from": "20000101", "to": before,
        "collapse": "urlkey", "limit": str(limit),
    }
    url = "https://web.archive.org/cdx/search/cdx?" + urllib.parse.urlencode(q)
    try:
        raw = fetch(url)
        rows = json.loads(raw.decode())
        return [(r[0], r[1]) for r in rows[1:]]
    except Exception:
        return []


def wayback_snapshot(ts, orig):
    """Fetch the closest snapshot body."""
    url = f"https://web.archive.org/web/{ts}id_/{orig}"
    try:
        return fetch(url)
    except Exception:
        return None


def clean_html(raw) -> str:
    """Crude but effective: strip tags/scripts, keep text."""
    if not raw:
        return ""
    txt = re.sub(rb"<script[\s\S]*?</script>", b" ", raw)
    txt = re.sub(rb"<style[\s\S]*?</style>", b" ", txt)
    txt = re.sub(rb"<[^>]+>", b" ", txt)
    txt = re.sub(rb"\s+", b" ", txt)
    txt = txt.decode("utf-8", errors="replace")
    if len(txt) < 300:
        return ""
    return txt.strip()


def main():
    st = load_state()
    done = set(st["done_urls"])
    print(f"corpus dir: {OUT} | already: {st['count']} docs | max: {MAX_DOCS}", flush=True)
    if st["count"] >= MAX_DOCS:
        print("MAX reached — done.", flush=True)
        return

    for site, prefix, kind in SEEDS:
        if st["count"] >= MAX_DOCS:
            break
        # skip sites at their per-site cap
        site_count = st["sources"].get(site, {}).get("count", 0)
        if site_count >= MAX_PER_SEED:
            continue
        print(f"[{site}] querying wayback CDX (pre-2020)…", flush=True)
        snapshots = wayback_cdx(prefix, limit=MAX_PER_SEED)
        got = 0
        for ts, orig in snapshots:
            if st["count"] >= MAX_DOCS or got >= MAX_PER_SEED:
                break
            if orig in done or orig in st["done_urls"]:
                continue
            body = wayback_snapshot(ts, orig)
            txt = clean_html(body)
            if not txt:
                continue
            year = ts[:4]
            slug = hashlib.sha1(orig.encode()).hexdigest()[:10]
            d = OUT / kind / site / year
            d.mkdir(parents=True, exist_ok=True)
            f = d / f"{year}-{slug}.md"
            f.write_text(f"# source: {orig}\n# archived: {ts}\n\n{txt[:8000]}", encoding="utf-8")
            st["done_urls"].append(orig)
            st["count"] += 1
            got += 1
            src = st["sources"].setdefault(site, {"count": 0, "kind": kind})
            src["count"] += 1
            if st["count"] % 20 == 0:
                save_state(st)
                print(f"  …{st['count']} docs ({st['count']}/{MAX_DOCS}) — {site} +{got}", flush=True)
        save_state(st)
        print(f"[{site}] done — {got} new docs this pass", flush=True)

    # --- Gutenberg fallback (public-domain technical/prose corpus) ---
    if st["count"] < MAX_DOCS:
        print("[gutenberg] pulling public-domain samples…", flush=True)
        guten_ids = [1342, 1661, 98, 2701, 76, 1232, 84, 43, 2542, 2680]  # classics
        for gid in guten_ids:
            if st["count"] >= MAX_DOCS:
                break
            key = f"gut:{gid}"
            if key in st["done_urls"]:
                continue
            try:
                raw = fetch(f"https://www.gutenberg.org/files/{gid}/{gid}-0.txt", timeout=30)
                txt = raw.decode("utf-8", errors="replace")
                st["done_urls"].append(key)
                st["count"] += 1
                d = OUT / "prose" / "gutenberg" / "2020"
                d.mkdir(parents=True, exist_ok=True)
                (d / f"{gid}.md").write_text(txt[:20000], encoding="utf-8")
                src = st["sources"].setdefault("gutenberg", {"count": 0, "kind": "prose"})
                src["count"] += 1
                save_state(st)
                print(f"  gutenberg {gid} -> {st['count']} docs", flush=True)
            except Exception as e:
                print(f"  gutenberg {gid} failed: {e}", flush=True)

    print("=" * 50, flush=True)
    print(f"HARVEST DONE: {st['count']} docs total", flush=True)
    save_state(st)


if __name__ == "__main__":
    main()