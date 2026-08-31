# 19-Codebase Audit — honest state of Sage (updated)

**Date:** 2026-08-30 (post Thunderbird full-import)
**What this is:** reconciliation of what the extraction doc CLAIMS vs what is
ACTUALLY operational in the live system. The doc is a map of what to study;
this is the record of what got built.

## WIRED (5) — real, tested, running on the server

| Codebase | Contribution | Where it lives |
|----------|-------------|----------------|
| hermes-agent | session/memory/skills structure | sage-memory routers, sage-worker queue, profiles |
| hindsight | vector memory + LLM fact extraction | the memory backend itself (Gemini LLM) |
| thunderbird | autoconfig + mailnews architecture | mail.py: 5-source autoconfig, security-aware connect, OAuth2, edge filter, \Seen dedupe |
| strix | sandbox + scope + audit | sandbox.py: deny-list, scope check, audit_id; 3 real vulns found+fixed by Strix itself |
| opencode | provider/model routing | agent.py: BaseURL/Model/Key env routing, DeepSeek + Gemini |

## PARTIAL (6) — concepts adapted, full implementation absent

| Codebase | Status | Missing |
|----------|--------|---------|
| openhands | agent loop with tool dispatch + memory recall | browser tool, cost tracking |
| swe-agent | same loop | SWE-bench workflow |
| openai-agents | structured ask loop | full Agents SDK runner (handoffs, tracing) |
| google-adk | profiles/research gating concept | full SDK integration |
| pi-agent | CLI command skills | skill bundle system |
| goose | MCP via sandbox | native MCP server/client |

## NOT WIRED (8) — cloned only, no implementation

| Codebase | Why not / what's needed |
|----------|------------------------|
| browser-use | no browser automation tool in agent — NEXT PRIORITY |
| crewai | no role-based multi-agent — planned |
| autogen | no group-chat — planned |
| langgraph | no graph/state orchestration — planned |
| smolagents | code-agent execution deliberately denied in sandbox (security) |
| ms-agent-framework | .NET dep incompatible with Python stack |
| openclaw | device control not applicable to VPS-first design |
| auto-gpt | autonomous multi-step goal loop not implemented |

## Actions taken this session
- **7 honest gaps** documented instead of claiming completeness.
- **Local repo synced** from server (mail.py v3, sandbox denylist, profiles) —
  fixes the repo-rot where the server ran ahead of the checked-in code.
- Thunderbird full import: 619/620 messages + 69 contacts retained (async,
  0.16% failure), 5 live accounts registered (OVH password + 4 Gmail OAuth2
  via Thunderbird's refresh tokens — tested: IMAP SELECT OK, 1,510 msgs).