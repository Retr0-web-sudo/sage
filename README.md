# Sage

Personal AI agent framework — a "second me" that knows everything you know
and more. Built from the MIT-licensed Hermes Agent skeleton plus patterns
extracted from 19 open-source agent frameworks, with a self-hosted Hindsight
memory engine (branded sage-memory).

## Architecture

```
┌─ Sage Desktop (Electron, local) ─┐     ┌─ VPS: Contabo ────────────────────┐
│  JARVIS UI (Library/Mail/Status) │ ──► │  Caddy :80 → sage-api (FastAPI)   │
│  sage CLI (ask/recall/retain)     │     │  sage-worker (queue + periodic)   │
│                                   │     │  Hindsight container (:8888)      │
│                                   │     │    = vector memory + LLM engine   │
│                                   │     │  Sage Vault (Fernet-encrypted)    │
└───────────────────────────────────┘     └───────────────────────────────────┘
```

## Components and intended capabilities

- **sage-memory** — retain (entity extraction), recall (multi-strategy search), reflect (cross-memory synthesis)
- **Mail** — Thunderbird-style autoconfig (ISPDB → domain config → table → MX → guess), OAuth2 via real refresh tokens, edge-filtering, \Seen dedupe, continuous polling
- **Vault** — Fernet-encrypted secrets, profile-gated decryption
- **DeAI** — AI-text detector (burstiness/lexicon scoring) + human-voice rewriter
- **Autonomous** — Auto-GPT goal loop (plan/act/observe with real tools)
- **Crews** — role-based multi-agent (CrewAI) + adversarial group chat (AutoGen)
- **Graphs** — LangGraph-style declarative node/edge workflows
- **Code agent** — SmolAgents-style sandboxed Python generation
- **Browser** — browser-use read pattern (fetch → text → links)
- **Sandbox** — scoped exec with denylist + audit IDs
- **Registry** — typed tool registry (MS Agent Framework) + capability adapters (OpenClaw)
- **Sentience** — hourly self-reflection loop (memory → reflection → memory)

## Setup and local client

The public repository includes the local client and selected API routers/UI. Server
startup, authentication, worker runtime, and deployment configuration are not all
included, so this checkout alone cannot reproduce the complete hosted service.
Use an existing trusted Sage instance or obtain the remaining deployment sources.

From the repository root:

```sh
python -m pip install -e ./sage_client
sage --help
sage mine /path/to/approved/notes --dry
```

Configure `SAGE_BASE_URL` (HTTPS for a remote service; loopback HTTP for local
services), `SAGE_API_KEY`, and your `SAGE_IDENTITY_DIR` if not using
`~/.sage/identity`. The CLI can read KEY=VALUE settings from that folder's `.env`.
Keep credentials out of Git and do not place keys in URLs or command history.
An earlier UI accepted and stored query-string keys; rotate keys that were exposed
that way before relying on the new UI.

For questions, also configure the **specific provider you trust** via
`SAGE_LLM_BASE_URL`, `SAGE_LLM_API_KEY`, and optionally `SAGE_MODEL`.
An ordinary `sage ask "question"` sends the question to that provider but does
not fetch personal memory or library content. To permit relevant private context
for one question, explicitly request it:

```sh
sage ask "What do my project notes say?" --with-context
sage recall "project notes"       # direct retrieval, not a chat-model call
sage retain "An operator-approved fact"  # explicit write
sage serve                        # opens the configured JARVIS deployment
```

The client and server conversation loops now advertise and enforce only read
operations. They cannot execute shell commands, write pages or retain memories.
An operator can still perform direct, purpose-built operations. The JARVIS UI
asks for the Sage API key in the current tab only and has a per-question private
context toggle. It no longer takes keys from URLs or persists them in browser
storage. For remote deployments, configure TLS before using this release.

`mine --dry` is local-only, does not load API credentials or read file content,
and previews eligible Markdown paths. A real mining invocation uploads only
selected eligible documents and reports successful queue IDs. Use the preview
before importing personal records.

Run client and included-router regression tests:

```sh
cd sage_client
python -m pip install -e '.[dev]' fastapi
python -m pytest -q
```

Router tests substitute missing deployment dependencies and exercise the included
logic using synthetic fixtures. They do not prove production authentication,
server deployment, live mail, or backend memory operation. Legacy import utilities
and direct server endpoints require a separate security review; the conversational
read-only change is not a replacement for server-wide access controls.

See `docs/` for architecture, the earlier security report, cognition model, and
the 19-codebase audit.

## License

MIT (core), Apache-2.0 (Hindsight), MPL-2.0 (Thunderbird mailnews patterns).
Vendor repos in `sage/` retain their own licenses.