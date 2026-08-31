# Sage — Source Codebase Index

Where each one is, what license, what we're using it for.

| # | Repo | Path on disk | License | Used for |
|---|------|--------------|---------|----------|
| 1 | Hermes Agent | `D:/projects/sage-framework/sage/hermes-agent/` | MIT | Agent loop shape, skill bundle model, sub-agent isolation, tool gateway |
| 2 | Hindsight (vectorize-io) | `D:/projects/sage-framework/sage/hindsight/` | Apache-2.0 | Memory engine (retain/recall/reflect) — re-branded as sage-memory |
| 3 | OpenHands | `D:/projects/sage-framework/sage/openhands/` | MIT | Sandboxed execution pattern |
| 4 | SWE-agent | `D:/projects/sage-framework/sage/swe-agent/` | MIT | Philosophy: focused agents > generalist |
| 5 | Pi (huggingface/tau) | `D:/projects/sage-framework/sage/pi-agent/` | MIT | Minimalist agent shape |
| 6 | Goose | `D:/projects/sage-framework/sage/goose/` | Apache-2.0 | Extension/plugin model, session log |
| 7 | CrewAI | `D:/projects/sage-framework/sage/crewai/` | MIT | Role-based decomposition, task abstraction |
| 8 | LangGraph | `D:/projects/sage-framework/sage/langgraph/` | MIT | State graph mental model, checkpoint pattern |
| 9 | AutoGen / AG2 | `D:/projects/sage-framework/sage/autogen/` | Apache-2.0 | Multi-agent conversation pattern (reference) |
| 10 | Smolagents | `D:/projects/sage-framework/sage/smolagents/` | Apache-2.0 | "Small is good" philosophy |
| 11 | MS Agent Framework | `D:/projects/sage-framework/sage/ms-agent-framework/` | MIT | Namespacing capabilities |
| 12 | Google ADK | `D:/projects/sage-framework/sage/google-adk/` | Apache-2.0 | "Developer kit" framing |
| 13 | OpenAI Agents SDK | `D:/projects/sage-framework/sage/openai-agents/` | MIT | Agents-as-functions model, handoff pattern |
| 14 | Browser-Use | `D:/projects/sage-framework/sage/browser-use/` | MIT | Browser as a tool (via sandbox) |
| 15 | OpenClaw | `D:/projects/sage-framework/sage/openclaw/` | Apache-2.0 | Persistent memory pattern |
| 16 | Auto-GPT | `D:/projects/sage-framework/sage/auto-gpt/` | MIT | Goal-driven loop, browse→act→reflect pattern |
| 17 | Strix | `D:/projects/sage-framework/sage/strix/` | Apache-2.0 | Sandbox + scope + audit pattern, agent coordinator |
| 18 | Thunderbird | `D:/projects/sage-framework/sage/thunderbird/` + `thunderbird-patches/` | MPL-2.0 | Mail architecture (base/imap/local/mime/search) |
| 19 | (planned) OpenDesign | not yet cloned | Apache-2.0 | 140+ design reference systems, distillation only |
| — | (Sage own) | `D:/projects/sage-framework/sage-memory/` (fork) | proprietary | The memory engine fork, branded as sage-memory |

## Total disk footprint

- All 19 source codebases: ~9.7 GB on D:
- sage-framework/ total: ~10 GB
- All MIT/Apache/MPL licensed, no copyleft

## Read order for someone learning Sage

1. `extraction/INDEX.md` (this file) — 30 seconds, you know what's where
2. `extraction/PATTERN_EXTRACTION.md` — 10 minutes, you know what each one gave Sage
3. `sage/sage_client/agent.py` — the agent loop, 200 lines
4. `sage/sage_api/main.py` — the server entry, 15 lines, just wires up routers
5. `sage/sage_api/routers/sage_memory.py` — Sage-isms on top of Hindsight
6. `sage/sage_api/routers/mail.py` — Thunderbird architecture in Python
7. `sage/sage_api/routers/sandbox.py` — Strix-style sandbox with audit
8. `/opt/sage-worker/sage_worker/queue.py` — the brain's "rumination" loop
9. `/opt/sage-data/library/catalog.md` — what the brain knows
10. `/opt/sage-data/memory_audit.log` — what the brain has been told
