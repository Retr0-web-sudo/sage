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

## Capabilities (all live)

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

## Setup

Requires a Linux VPS with Docker + Python 3.11. See `docs/` for architecture,
security report, cognition model, and the 19-codebase audit.

## License

MIT (core), Apache-2.0 (Hindsight), MPL-2.0 (Thunderbird mailnews patterns).
Vendor repos in `sage/` retain their own licenses.