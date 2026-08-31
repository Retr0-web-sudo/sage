"""Sage — personal AI agent client.

CLI entry points:
  sage ask "question"          — ask Sage something (LLM-backed)
  sage desk                     — show desk pages
  sage recall "query"           — search memory
  sage retain "fact"            — store a fact
  sage status                   — server + memory + queue status
  sage mine "path"              — mine a file/folder into the library
  sage serve                    — run the JARVIS web UI locally

Config: reads D:/sage_identity/.env (or SAGE_* env vars).
"""
import os
import sys
import json
import base64
import argparse

# Ensure D:/sage_identity/.env is loaded when available
_ENV_PATH = os.path.join(os.environ.get("SAGE_IDENTITY_DIR", r"D:\sage_identity"), ".env")
if os.path.exists(_ENV_PATH):
    with open(_ENV_PATH) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

from sage_client.real_agent import SageAgent
from sage_client.transport import Transport
from sage_client.config import load_config


def _fmt(d: dict) -> str:
    return json.dumps(d, indent=2, default=str)


def cmd_ask(args):
    agent = SageAgent()
    try:
        ans = agent.ask(args.question, max_steps=args.steps)
        print(ans)
    finally:
        agent.close()


def cmd_desk(args):
    config = load_config()
    t = Transport(config)
    pages = t.get("/v1/library/desk").get("pages", [])
    print(f"Desk pages ({len(pages)}):")
    for p in pages:
        print(f"  - {p}")
    t.close()


def cmd_recall(args):
    config = load_config()
    t = Transport(config)
    r = t.post("/v1/sage-memory/recall", {"bank_id": config.bank_id, "query": args.query, "limit": args.limit})
    results = r.get("results", {}).get("results", [])
    print(f"Results ({len(results)}):")
    for item in results[:args.limit]:
        text = item.get("text", item.get("content", ""))
        score = item.get("scores", {}).get("final", 0)
        print(f"  [{score:.2f}] {text[:120]}")
    t.close()


def cmd_retain(args):
    config = load_config()
    t = Transport(config)
    r = t.post("/v1/sage-memory/retain", {
        "bank_id": config.bank_id,
        "content": args.fact,
        "source": args.source,
        "machine": "sage-cli",
        "signal": "high",
    })
    print(f"Retained: provenance={r.get('provenance', '?')}")
    t.close()


def cmd_status(args):
    config = load_config()
    t = Transport(config)
    h = t.get("/health")
    mh = t.get("/v1/sage-memory/health")
    q = t.get("/v1/worker/queue")
    who = t.get("/v1/whoami")
    print("=== Sage status ===")
    print(f"  identity:   {who.get('identity')}")
    print(f"  api:        {h.get('status')}")
    print(f"  memory:     {mh.get('status')} (backend {mh.get('backend')})")
    print(f"  queue:      {q.get('pending')} pending, {q.get('done')} done, {q.get('failed')} failed")
    t.close()


def cmd_mine(args):
    from sage_client.miner import mine_path
    count = mine_path(args.path, dry_run=args.dry)
    print(f"Mined {count} files")


def cmd_serve(args):
    import webbrowser
    import threading
    from http.server import SimpleHTTPRequestHandler, HTTPServer
    os.chdir(os.path.join(os.path.dirname(__file__), "static"))
    port = args.port
    key = open(r"C:\Users\deyis\.hermes\cache\sage_api_key.txt").read().strip()
    url = f"http://localhost:{port}/index.html?api={args.api}&key={key}"
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    print(f"Serving JARVIS UI at {url}")
    HTTPServer(("127.0.0.1", port), SimpleHTTPRequestHandler).serve_forever()


def main():
    ap = argparse.ArgumentParser(prog="sage", description="Sage — personal AI agent")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("ask", help="Ask Sage a question (LLM-backed)")
    p.add_argument("question")
    p.add_argument("--steps", type=int, default=8)
    p.set_defaults(fn=cmd_ask)

    p = sub.add_parser("desk", help="Show desk pages")
    p.set_defaults(fn=cmd_desk)

    p = sub.add_parser("recall", help="Search memory")
    p.add_argument("query")
    p.add_argument("--limit", type=int, default=8)
    p.set_defaults(fn=cmd_recall)

    p = sub.add_parser("retain", help="Store a fact")
    p.add_argument("fact")
    p.add_argument("--source", default="cli")
    p.set_defaults(fn=cmd_retain)

    p = sub.add_parser("status", help="Server + memory + queue status")
    p.set_defaults(fn=cmd_status)

    p = sub.add_parser("mine", help="Mine a file or folder into the library")
    p.add_argument("path")
    p.add_argument("--dry", action="store_true")
    p.set_defaults(fn=cmd_mine)

    p = sub.add_parser("serve", help="Serve the JARVIS UI locally")
    p.add_argument("--port", type=int, default=8300)
    p.add_argument("--api", default="http://161.97.97.88")
    p.set_defaults(fn=cmd_serve)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
