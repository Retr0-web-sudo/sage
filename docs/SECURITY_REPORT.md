# Sage Security Assessment — Strix Audit + Manual Verification

**Date:** 2026-08-30
**Tool:** Strix 1.5.3 (AI pen-testing agent, Apache-2.0) + manual probing
**Target:** sage-api at http://161.97.97.88 (authorized, our own server)
**LLM drivers:** deepseek-v4-flash (2 completed runs), gemini-2.5-flash (final run)

---

## Summary

| Area | Strix verdict | Manual verdict | Fixed? |
|------|--------------|----------------|--------|
| Auth model (X-Sage-Key) | No issue — all 36 /v1 routes gated, missing→422 | 4,669 bypass attempts all rejected; 91 JWT variants (alg none, HS256 weak secrets) failed | ✅ already secure |
| Header manipulation | No issue — empty/whitespace/null/0/false/true/undefined/[] all rejected | ✅ | — |
| Path traversal (/v1/library/page) | Requires review | `..%2F`, `..%2f..%2f..%2fetc%2fpasswd`, null byte all blocked (400) | ✅ already secure |
| Injection via shelf_path | Requires review | Traversal shelf_path was ACCEPTED by retain (write blocked by resolve() guard) → **now rejected up front (400)** | ✅ FIXED |
| Public API docs | **(Strix captured /docs + /openapi.json as 200)** | Real finding: schema publicly exposed | ✅ FIXED (404 now) |
| Sandbox escape / RCE | Requires review | **REAL: `sudo id` returned uid=0(root)** — sage user has NOPASSWD sudo; `sudo systemctl/docker` = full control | ✅ FIXED (denylist) |
| Command injection | No shell used (argv-based) | `;`, `|`, `$(...)` all treated as literal args | ✅ already secure |
| Hidden endpoint discovery | No issue — katana crawl found only / | — | ✅ |

---

## Vulnerabilities FOUND and FIXED this session

### 1. Public API documentation exposure (HIGH)
- **Before:** `GET /docs`, `/redoc`, `/openapi.json` returned 200 with NO auth — full 34-path API schema public.
- **Impact:** complete API surface disclosure for anyone scanning the IP.
- **Fix:** docs/redoc/openapi disabled by default (`docs_url=None` etc.); enabled only with `SAGE_DEBUG=1`.
- **Verified:** `/docs` → 404, `/openapi.json` → 404, `/ui/` + `/health` still 200.

### 2. Sandbox privilege escalation via sudo (CRITICAL)
- **Before:** `/v1/sandbox/exec` with `{"argv":["sudo","id"]}` returned `uid=0(root)`. The sage user has NOPASSWD sudo (needed for systemd restarts), and the scope check only examined path prefixes — `sudo systemctl stop hindsight` or `sudo docker ...` had no path tokens, so they passed the scope check and ran as root.
- **Impact:** full root control of the VPS from the sandbox endpoint (if the API key leaked, that's the box owned).
- **Fix:** denylist of escalation/control/scripting binaries (sudo, su, doas, pkexec, docker, podman, systemctl, journalctl, apt, mount, chroot, nsenter, sh/ch/bash/zsh, python, rm/mv/cp/chmod/chown/dd, ssh/scp/curl/wget, nc/socat, ...) enforced before execution.
- **Verified:** `sudo id` → 403, `docker ps` → 403, `systemctl stop` → 403; `ls`/`cat` on allowed paths still work.

### 3. Shelf path traversal accepted at retain (MEDIUM)
- **Before:** `POST /v1/sage-memory/retain` with `shelf_path: "../../../../tmp/evil"` returned `retained: true`. The cross-link file write was blocked by the library's `resolve()` guard (no file escaped), but the endpoint accepted garbage input.
- **Impact:** low (write was guarded) but sloppy validation.
- **Fix:** shelf_path validated up front — rejects `..`, leading `/`, backslashes, null bytes, colons (400).
- **Verified:** traversal shelf_path → 400; valid shelf_path still retains.

---

## What Strix confirmed as SOLID (no changes needed)

- **Auth:** every /v1 route requires X-Sage-Key; missing → 422, wrong → 401. Empty/whitespace/null/0/false/true/undefined/[] header values all rejected.
- **No JWT forgery:** 91 JWT variants (alg none, HS256 with 12 weak secrets) — no bypass.
- **Path traversal:** URL-encoded and raw traversal in library paths blocked; null-byte blocked.
- **Command injection:** sandbox is argv-based (no shell), so `; | && $()` are literal — no injection surface.
- **Sandbox runs as non-root:** `id` shows uid=1001 (sage), with scope restricted to /opt/sage-data, /opt/sage-api, /opt/sage-worker, /tmp, /home/sage.

---

## Residual risks (accepted, documented)

| Risk | Why accepted |
|------|-------------|
| HTTP (no TLS) | No domain yet; Caddy on :80. TLS via domain later. The API key is the only gate. |
| Single API key | One key gates everything. Profile isolation (research/action/admin) mitigates scope. |
| DeepSeek key balance | Depleted mid-scan; switched to Gemini free tier. Balance-dependent if user tops up. |
| Free-tier LLM latency | Extraction 8-40s; async mode for bulk work. |

---

## Test evidence (key logs)

- Strix run 1 (`_66fb`): 8 findings, all no-issue — auth mapping, header semantics, JWT forgery, endpoint enumeration, docs capture.
- Strix run 2 (`_e370`): 6 findings, no-issue or requires-review — service fingerprint, hidden endpoints, auth key handling, path traversal, injection surface, sandbox.
- API log: 4,669 GET /v1/whoami attempts (auth probing), all 401.
- 16/16 sage-api tests pass after fixes.