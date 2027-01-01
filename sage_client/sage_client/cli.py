"""Sage — personal AI agent client.

CLI entry points:
  sage ask "question"          — ask Sage something (LLM-backed)
  sage desk                     — show desk pages
  sage recall "query"           — search memory
  sage retain "fact"            — store a fact
  sage status                   — server + memory + queue status
  sage mine "path"              — mine a file/folder into the library
  sage serve                    — run the JARVIS web UI locally

Config: reads $SAGE_IDENTITY_DIR/.env (or SAGE_* env vars).
"""
import sys
import json
import argparse

from sage_client.real_agent import SageAgent
from sage_client.transport import Transport
from sage_client.config import Config, load_config, load_local_env


def _fmt(d: dict) -> str:
    return json.dumps(d, indent=2, default=str)


def cmd_ask(args):
    agent = SageAgent(with_context=args.with_context)
    try:
        print(f"Model endpoint: {agent.endpoint}; private context: {'enabled' if args.with_context else 'off'}", file=sys.stderr)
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
    print(f"{'Previewed' if args.dry else 'Queued'} {count} files")


def cmd_serve(args):
    # The public repository contains the server's JARVIS page but no bundled
    # client-side static directory. Open the configured deployment without
    # putting API credentials in browser URLs or logs.
    import webbrowser
    from sage_client.config import validate_endpoint
    endpoint = validate_endpoint(args.api or Config().base_url, "SAGE_BASE_URL")
    print(f"Opening Sage deployment at {endpoint}/ (no API key in the URL)")
    webbrowser.open(endpoint + "/")


def main():
    load_local_env()
    ap = argparse.ArgumentParser(prog="sage", description="Sage — personal AI agent")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("ask", help="Ask Sage a question (LLM-backed)")
    p.add_argument("question")
    p.add_argument("--steps", type=int, choices=range(1, 21), default=8)
    p.add_argument("--with-context", action="store_true",
                   help="Allow the configured LLM to receive relevant private library/memory context")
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

    p = sub.add_parser("serve", help="Open the configured JARVIS deployment in your browser")
    p.add_argument("--api", help="URL of an existing Sage deployment (default: SAGE_BASE_URL)")
    p.set_defaults(fn=cmd_serve)

    args = ap.parse_args()
    try:
        result = args.fn(args)
    except (ValueError, RuntimeError, OSError) as error:
        ap.exit(2, f"Sage: {error}\n")
    except Exception:
        ap.exit(1, "Sage: request failed; check configuration and server status.\n")
    return result or 0


if __name__ == "__main__":
    sys.exit(main())
