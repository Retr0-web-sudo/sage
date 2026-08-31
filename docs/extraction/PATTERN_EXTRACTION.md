# Sage — Pattern Extraction from Source Codebases

**Source:** 19 open-source agent frameworks + Thunderbird (mail) + Strix (security patterns)
**Extracted:** 2026-08-30
**Purpose:** What Sage takes from each one, what it explicitly rejects, and where in Sage's own codebase that pattern lives.

---

## Reading guide

For each codebase, this document records:
- **What it is** (one line)
- **License** (important for what we can reuse)
- **What Sage takes from it** (specific patterns, not vague "inspiration")
- **What Sage rejects** (where the codebase's choices don't match our design)
- **Where in Sage it lives** (file path in the Sage workspace)
- **Status** (used in / planned / rejected)

The point of this is to make the basis of Sage explicit, traceable, and reviewable. If anyone asks "where did this come from?" — this is the answer.

---

## 1. Hermes Agent (`hermes-agent/`)

- **What:** Local-first, self-improving personal agent (MIT, Nous Research)
- **License:** MIT — full source modification allowed, no copyleft
- **What Sage takes:**
  - The `agent/` directory structure: `agent_loop.py`, `tool_executor.py`, `prompt_builder.py`, `memory_manager.py`, `skill_bundles.py`. The shape of "an agent runtime that calls tools and persists state" is the cleanest in the surveyed set.
  - The skill-bundle model: skills are Python entry points registered into the agent, not monolithic config. Sage's skills directory mirrors this (`sage_client/skill_bundles/` — planned).
  - Sub-agent isolation: a sub-agent gets a focused context and toolset, runs in a tight loop, returns. Sage uses this for the worker's job runners.
  - Tool Gateway concept: per-tool backend selection. Sage's `sage_memory` router does this for the LLM call (chose OpenRouter free model; could be Gemini/Claude/Anthropic per-call).
- **What Sage rejects:**
  - The full hermes-agent codebase itself — we use its *patterns*, not its code. (Per the design doc Section 7: study, don't merge.)
  - The provider-coupled `agent.py` orchestrator with hardcoded imports — Sage's `sage_client/agent.py` is intentionally tiny and focused on our library.
- **Where in Sage:** `sage_client/` (package), `/opt/sage-api/sage_api/routers/` (server endpoints follow the same separation of concerns: routers handle one thing, the main.py wires them up).
- **Status:** in use.

## 2. Hindsight (`hindsight/`)

- **What:** Self-hosted agent memory with entity extraction, recall, reflect
- **License:** Apache-2.0 — full source modification, requires attribution
- **What Sage takes:**
  - The core API surface: `retain` (store with extraction), `recall` (multi-strategy search), `reflect` (synthesis). These are the three memory operations Sage exposes as `/v1/sage-memory/{retain,recall,reflect}`.
  - PostgreSQL + pgvector backend for durability and vector search.
  - Local embeddings (BAAI/bge-small-en-v1.5) — no API key needed for the embedding side, only the LLM side.
  - FlashRank reranker as a second-pass ranker on recall results.
  - The Docker packaging approach (single container with embedded Postgres) — the simplest deployment model.
- **What Sage rejects:**
  - The "Hindsight" branding/name. Sage exposes the same engine as `sage-memory`; the backend image is internal infrastructure.
  - The control plane (Next.js UI) — Sage has a different UI plan (three-panel JARVIS).
  - Some of the integration directories (30+ agent adapters) — Sage doesn't need them, sage-client is the only client.
- **Where in Sage:** `/opt/sage-api/sage_api/routers/sage_memory.py` wraps Hindsight with Sage semantics (provenance, append-only, edge filtering, cross-link to library, audit log). The Docker image is `ghcr.io/vectorize-io/hindsight:latest`, configured via `/home/sage/hindsight.env`.
- **Status:** in use (Docker container running, sage-memory router mounted).

## 3. OpenHands (`openhands/`)

- **What:** Autonomous software engineer with sandboxed execution
- **License:** MIT
- **What Sage takes:**
  - The *concept* of sandboxed code execution for the agent. Sage's `/v1/sandbox/exec` is a much smaller version: argv-based, no PTY, scope-checked, audit-logged, timeout-capped.
  - The principle that dangerous capabilities (run a command) should be auditable and bounded.
- **What Sage rejects:**
  - The full agent SDK — too much surface area for a personal agent.
  - The runtime model (Docker-in-Docker) — Sage uses subprocess.run with scope checks, much simpler.
- **Where in Sage:** `sage_api/routers/sandbox.py`.
- **Status:** in use (extracted, adapted).

## 4. SWE-agent (`swe-agent/`)

- **What:** Autonomous agent for fixing GitHub issues
- **License:** MIT
- **What Sage takes:**
  - The observation that a focused agent (SWE-agent's purpose: "fix this PR") outperforms a generalist one. Sage is a focused personal agent, not a generalist.
- **What Sage rejects:**
  - The whole CLI/coding-task interface. Sage's job isn't to fix GitHub issues.
- **Where in Sage:** nothing concrete; informs design philosophy.
- **Status:** philosophy only.

## 5. Pi Agent (`pi-agent/` = huggingface/tau)

- **What:** Minimalist terminal coding agent (Hugging Face)
- **License:** MIT
- **What Sage takes:**
  - Minimalism: a thin agent loop is better than a thick one. Sage's `sage_client/agent.py` started as a keyword match and is evolving into an LLM-backed loop with minimum surface area.
  - The "shell-shaped" agent: input + history + tool calls + output. Sage's loop is the same shape.
- **What Sage rejects:** Nothing significant — Pi is too small to have anything to reject.
- **Where in Sage:** `sage_client/agent.py` (shape).
- **Status:** shape reference.

## 6. Goose (`goose/`)

- **What:** Block's developer tool for autonomous coding
- **License:** Apache-2.0
- **What Sage takes:**
  - The extension/plugin model for skills. Goose loads extensions as separate packages; Sage's `sage_client/skill_bundles/` is planned in the same shape (Python entry points, not monolithic config).
  - The "session log" pattern: every tool call recorded with input, output, duration, success. Sage's `sandbox_audit.log` and `memory_audit.log` follow this.
- **What Sage rejects:**
  - The full extension system — too much for Sage's scope. The audit log is enough.
- **Where in Sage:** audit log format in `sage_api/routers/sandbox.py` and `sage_api/routers/sage_memory.py`.
- **Status:** in use (audit pattern).

## 7. CrewAI (`crewai/`)

- **What:** Role-based multi-agent collaboration
- **License:** MIT
- **What Sage takes:**
  - The role-based decomposition pattern: define agents by what they're for (researcher, coder, reviewer), not by what tools they have. Sage's eventual multi-agent setup (if needed) will follow this.
  - The "task as first-class" abstraction: a piece of work has a description, expected output, and assigned agent. Sage's worker queue treats jobs the same way (type + payload + assigned handler).
- **What Sage rejects:**
  - The full CrewAI orchestration layer. Sage's worker is much simpler (SQLite queue, one job at a time, no inter-agent messaging).
- **Where in Sage:** `/opt/sage-worker/sage_worker/queue.py` (job model), `/opt/sage-worker/sage_worker/runner.py` (handler dispatch).
- **Status:** in use (job model).

## 8. LangGraph (`langgraph/`)

- **What:** Graph-based stateful agent orchestration
- **License:** MIT
- **What Sage takes:**
  - The "graph of state" mental model: an agent's state is a node, transitions are edges. Sage's worker follows this implicitly (job states: pending → claimed → done/failed).
  - The checkpoint pattern: persist state after every step so a crash doesn't lose work. Sage's `sandbox_audit.log` and `memory_audit.log` are append-only checkpoints.
- **What Sage rejects:**
  - The full graph framework. Sage's state is simple enough for a queue + audit log; no need for a graph engine.
- **Where in Sage:** queue + audit logs.
- **Status:** in use (pattern, not framework).

## 9. AutoGen / AG2 (`autogen/`)

- **What:** Multi-agent conversation framework
- **License:** Apache-2.0 (and MIT for the AG2 fork)
- **What Sage takes:**
  - The conversational multi-agent pattern: agents exchange messages until they converge. Sage doesn't use this directly but it's a model for how multiple Sage processes could interact (e.g. worker reporting back to a "supervisor" job).
- **What Sage rejects:**
  - The full AutoGen conversation engine. Too much for Sage's scope.
- **Where in Sage:** nothing concrete; reference for future multi-agent.
- **Status:** reference.

## 10. Smolagents (`smolagents/`)

- **What:** Hugging Face's minimal agent framework
- **License:** Apache-2.0
- **What Sage takes:**
  - The "small is good" principle: smolagents' code is intentionally small. Sage's core is also small; we extend with routers, not a monolith.
- **What Sage rejects:** Nothing.
- **Where in Sage:** philosophy.
- **Status:** philosophy.

## 11. MS Agent Framework (`ms-agent-framework/`)

- **What:** Microsoft's multi-agent orchestration (AutoGen + Semantic Kernel merge)
- **License:** MIT
- **What Sage takes:**
  - The namespacing of capabilities by function. The framework's "capabilities" pattern (a unit of capability = a function with metadata) is similar to Sage's `/v1/sage-memory`, `/v1/library`, `/v1/sandbox` namespaces.
- **What Sage rejects:**
  - The full framework. Sage's routers are simpler and more focused.
- **Where in Sage:** router organization.
- **Status:** in use (router namespace pattern).

## 12. Google ADK (`google-adk/`)

- **What:** Google's agent development kit
- **License:** Apache-2.0
- **What Sage takes:**
  - The "developer kit" framing: provide primitives (tools, memory, callbacks) and let the developer compose. Sage's `sage_client` package is a thin developer kit.
- **What Sage rejects:** Nothing — we use the same primitives.
- **Where in Sage:** `sage_client/` is shaped as a kit (config, transport, memory, library, identity, agent).
- **Status:** in use (kit shape).

## 13. OpenAI Agents SDK (`openai-agents/`)

- **What:** OpenAI's official agent SDK (Python)
- **License:** MIT
- **What Sage takes:**
  - The "agents are functions" model: an agent is described by a name, instructions, and a tool set. Sage's `Sage` class in `sage_client/agent.py` follows the same shape.
  - The handoff pattern: one agent can hand off to another. Sage's worker dispatches to job handlers — a degenerate handoff.
  - The session memory pattern: the SDK has explicit session objects. Sage's session = the conversation + library state.
- **What Sage rejects:**
  - The OpenAI-only LLM assumption. Sage is provider-agnostic (OpenRouter, Gemini, Claude, etc.).
- **Where in Sage:** `sage_client/agent.py` (shape), worker (handler dispatch).
- **Status:** in use (shape).

## 14. Browser-Use (`browser-use/`)

- **What:** Headless browser automation for agents
- **License:** MIT
- **What Sage takes:**
  - The "browser as a tool" pattern: the browser is just one tool the agent can call. Sage's `/v1/sandbox/exec` can spawn a headless browser via the same sandbox, with the same audit log.
  - The session management pattern: each browser task gets a session, with cookies/state isolated.
- **What Sage rejects:**
  - The full Playwright integration. Sage can call it from inside the sandbox if needed, but it's not a built-in tool.
- **Where in Sage:** available through `/v1/sandbox/exec` with `playwright` available on the system.
- **Status:** available (via sandbox).

## 15. OpenClaw (`openclaw/`)

- **What:** Persistent memory assistant for messaging apps
- **License:** Apache-2.0
- **What Sage takes:**
  - The "memory that survives across sessions" core idea. This is the same as Sage's library + sage-memory design.
  - The "small, focused scope" — OpenClaw is a personal assistant, not a general framework. Sage is the same.
- **What Sage rejects:**
  - The messaging-app integration focus. Sage is reachable from any interface (CLI, web, API, future IM), not tied to one channel.
- **Where in Sage:** the entire memory architecture is OpenClaw's pattern, done with Hindsight as the engine.
- **Status:** in use (architecture).

## 16. Auto-GPT (`auto-gpt/`)

- **What:** Experimental autonomous goal-driven agent
- **License:** MIT
- **What Sage takes:**
  - The "goal as the input" abstraction: the user gives a goal, the agent breaks it into steps. Sage's worker queue does this implicitly (a job has a payload that describes what to do).
  - The "browse → act → reflect → repeat" loop pattern. Sage's retain → recall → reflect cycle is a smaller version.
- **What Sage rejects:**
  - The full autonomous loop. Sage is personal, not autonomous — every action that has side effects (send mail, write to a file) goes through the user.
- **Where in Sage:** the worker is a constrained version of this loop.
- **Status:** pattern only.

## 17. Strix (`strix/`)

- **What:** Open-source AI penetration testing tool (59.3K stars, Apache-2.0)
- **License:** Apache-2.0
- **What Sage takes:**
  - The `core/agents.py` pattern: an `AgentCoordinator` with statuses, parent/child relationships, mailbox, wake events. Sage's worker mirrors the mailbox + wake + status pattern in a much simpler form.
  - The `tools/shell/` pattern: `exec_command` (run with timeout, return output) + `write_stdin` (PTY only). Sage's `/v1/sandbox/exec` is the exec_command part, plus scope checks and audit log.
  - The skill-based security patterns (in `skills/`): each skill is a YAML/markdown spec for a specific task. Sage's planned `sage_client/skill_bundles/` is a Python entry-point equivalent.
- **What Sage rejects:**
  - The offensive use case. Sage doesn't pen-test anything. The patterns are useful for safe tool execution, not for the security testing itself.
  - The full agent graph framework — too much for Sage.
  - The MCP server, which Strix has, is useful but not pulled in yet (planned in the design doc Phase 11).
- **Where in Sage:** `sage_api/routers/sandbox.py` (exec_command pattern).
- **Status:** in use (sandbox pattern), planned (MCP).

## 18. Thunderbird (`thunderbird/` + `thunderbird-patches/`)

- **What:** Mozilla's open-source email client (MPL-2.0)
- **License:** MPL-2.0
- **What Sage takes:**
  - The `mailnews/` architecture as a reference for what concerns a mail client has to handle: account, folder, message store, IMAP, SMTP, MIME parsing, full-text search, offline management, attachments, filtering, address book.
  - The decision to separate base (account/folder abstractions) from imap (protocol) from local (store) from mime (parsing) from search (full-text). Sage's `sage_api/routers/mail.py` follows this in spirit (account management, IMAP/SMTP via `imaplib`/`smtplib`, MIME via Python's `email` package, search via sage-memory recall).
- **What Sage rejects:**
  - The C++ codebase itself. Sage uses Python's `imaplib` and `email` (which is the same library Thunderbird would use under the hood via libpurple/GLib's bindings).
  - The XUL UI. Sage has a different UI plan.
- **Where in Sage:** `sage_api/routers/mail.py`.
- **Status:** in use (architecture).

## 19. OpenDesign (planned, not yet cloned)

- **What:** 140+ reference design systems (Apache-2.0)
- **License:** Apache-2.0
- **What Sage takes:**
  - The reference-library pattern: a curated set of design systems that Sage distills from, not copies. Each project gets a fresh DESIGN.md generated from the distilled understanding.
- **What Sage rejects:** Copying surface values (palettes, fonts). Only the *reasoning behind the choices* gets extracted.
- **Where in Sage:** `/opt/sage-data/refs/opendesign/` (cloned), worker `opendesign_sync` job (synced + distilled).
- **Status:** partially in use (cloned, distillation awaits LLM).

---

## Summary of where each pattern lives in Sage

| Pattern | From | Sage location |
|---------|------|---------------|
| Agent loop shape | Hermes, Pi | `sage_client/agent.py` |
| Tool dispatch (router-per-capability) | MS, OpenAI | `sage_api/routers/*.py` |
| Memory: retain/recall/reflect | Hindsight, OpenClaw | `sage_api/routers/sage_memory.py` |
| Append-only audit | LangGraph, Goose | `memory_audit.log`, `security_audit.log` |
| Job queue + one-at-a-time | CrewAI, LangGraph | `sage_worker/queue.py`, `runner.py` |
| Mail architecture | Thunderbird | `sage_api/routers/mail.py` |
| Sandbox + scope + audit | OpenHands, Strix | `sage_api/routers/sandbox.py` |
| Skills via entry points | Hermes, Goose, Strix | `sage_client/skill_bundles/` (planned) |
| Multi-agent graph (for future) | AutoGen, CrewAI, Strix | not yet wired |
| Browser as a tool | Browser-Use | available via sandbox |
| Design reference distillation | OpenDesign | `sage_worker/jobs/opendesign_sync.py` |
| Provider-agnostic LLM | Hermes, MS, Google | config-driven in `sage_client/transport.py` |

## License attribution

Sage includes or depends on code/patterns from:
- MIT: Hermes, OpenHands, SWE-agent, Pi (Hugging Face tau), CrewAI, LangGraph, Smolagents, MS Agent Framework, OpenAI Agents SDK, Browser-Use, OpenClaw, Auto-GPT
- Apache-2.0: Hindsight, Goose, AG2, Google ADK, Strix, OpenDesign
- MPL-2.0: Thunderbird (architecture inspiration only, no source copied)
- Proprietary / N/A: our own code (sage-api, sage-client, sage-worker, sage-memory router, mail router, sandbox router)
