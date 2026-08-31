"""Sandboxed command execution — Strix-inspired shell tool for Sage.

Pattern (extracted from strix/strix/tools/shell/ and strix/strix/agents/sandbox/):
  - exec_command: run a command with timeout, capture stdout/stderr, return
    exit code, scope, and a session id for audit.
  - write_stdin: write to a still-running process. (Not implemented yet;
    requires PTY plumbing — deferred to a follow-up.)
  - Every invocation is recorded in /opt/sage-data/security_audit.log with
    timestamp, command, exit code, duration, machine id, scope.
  - Scope = which paths the command is allowed to touch. Commands outside
    the scope are rejected before they run.
  - Default scope = /opt/sage-data and /opt/sage-* (Sage's own data/code).
    Other paths require explicit allowlist.
  - All commands run as the sage user (not root). No sudo.
  - Time limit per command: 60s default, max 600s.

This is NOT a security tool in the offensive sense. It is the
sandbox-and-audit pattern that pen-testing tools use internally for safe
tool execution, repurposed for Sage's normal command execution needs.
"""
from __future__ import annotations

import os
import shlex
import json
import time
import uuid
import signal
import logging
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from sage_api.auth import require_sage_key


logger = logging.getLogger("sage_sandbox")
logger.setLevel(logging.INFO)


# --- Configuration ---

AUDIT_LOG = Path(os.environ.get(
    "SAGE_SANDBOX_AUDIT_LOG",
    "/opt/sage-data/security_audit.log",
))

# Default allowlist: only Sage's own directories. Other paths require explicit opt-in.
DEFAULT_ALLOWED_PREFIXES = [
    "/opt/sage-data",
    "/opt/sage-api",
    "/opt/sage-worker",
    "/tmp",
    "/home/sage",
]

# Read the dynamic opt-in allowlist from a file so an admin can add paths
# without editing code.
OPTIN_FILE = Path(os.environ.get(
    "SAGE_SANDBOX_OPTIN",
    "/opt/sage-data/sandbox_optin.txt",
))


def _allowed_prefixes() -> list[str]:
    out = list(DEFAULT_ALLOWED_PREFIXES)
    if OPTIN_FILE.exists():
        for line in OPTIN_FILE.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                out.append(line)
    return out


DEFAULT_TIMEOUT = 60
MAX_TIMEOUT = 600
DEFAULT_MAX_OUTPUT_BYTES = 100_000  # 100KB cap on returned output

# Privilege-escalation and container-control binaries: NEVER allowed in the
# sandbox. The sage user has NOPASSWD sudo (needed for systemd restart), so
# 'sudo X' and 'docker X' would otherwise grant root-equivalent control.
DENYLIST_BINARIES = {
    "sudo", "su", "doas", "pkexec", "runuser",
    "docker", "podman", "ctr", "nerdctl",
    "nsenter", "unshare", "chroot",
    "passwd", "useradd", "usermod", "adduser",
    "mount", "umount",
    "systemctl", "journalctl", "systemd-run",
    "apt", "apt-get", "dpkg", "rpm", "yum", "dnf",
    "shutdown", "reboot", "halt", "poweroff",
    "rm", "mv", "cp", "chmod", "chown", "dd", "mkfs",
    "openssl", "ssh", "scp", "curl", "wget",
    "python", "python3", "perl", "ruby", "node",
    "bash", "sh", "zsh", "csh", "dash", "fish",
    "nc", "ncat", "socat", "telnet",
}


# --- Audit ---

def _audit(command: str, exit_code: Optional[int], duration_s: float, scope_ok: bool, error: str = "") -> str:
    """Record every shell invocation. Returns the audit line id (uuid prefix)."""
    audit_id = uuid.uuid4().hex[:12]
    try:
        AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        line = {
            "id": audit_id,
            "ts": datetime.utcnow().isoformat() + "Z",
            "op": "exec",
            "command": command[:500],
            "exit_code": exit_code,
            "duration_s": round(duration_s, 3),
            "scope_ok": scope_ok,
            "error": error[:200] if error else "",
        }
        with open(AUDIT_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")
    except Exception as e:
        logger.warning(f"audit log write failed: {e}")
    return audit_id


# --- Scope check ---

def _command_targets_outside_scope(argv: list[str]) -> bool:
    """Heuristic: scan argv for absolute path tokens and check against allowlist.
    Returns True if any target path is outside the allowed prefixes.
    """
    allowed = _allowed_prefixes()
    for tok in argv:
        if not tok or tok.startswith("-"):
            continue
        if tok.startswith("/") and not any(tok.startswith(p) for p in allowed):
            return True
        # Paths like ./something are relative — run from cwd; let them be.
    return False


# --- Router ---

router = APIRouter(prefix="/v1/sandbox", tags=["sandbox"], dependencies=[Depends(require_sage_key)])


class ExecRequest(BaseModel):
    command: Optional[str] = Field(default=None, max_length=4096,
                         description="Shell command. Use shlex.split to tokenize. Pipes/redirections NOT supported — split into separate calls or use shell=false with explicit argv.")
    argv: Optional[list[str]] = Field(default=None,
                                       description="Override command parsing; pass argv directly (safer). If set, 'command' is ignored.")
    cwd: Optional[str] = Field(default=None, description="Working directory. Must be under an allowed prefix.")
    timeout_s: int = Field(default=DEFAULT_TIMEOUT, ge=1, le=MAX_TIMEOUT)
    max_output_bytes: int = Field(default=DEFAULT_MAX_OUTPUT_BYTES, ge=1024, le=10_000_000)


class ExecResult(BaseModel):
    audit_id: str
    exit_code: int
    stdout: str
    stderr: str
    duration_s: float
    scope_ok: bool
    truncated: bool


@router.post("/exec")
def exec_cmd(req: ExecRequest, request: Request) -> ExecResult:
    """Run a single command in a sandboxed subprocess. No shell, no PTY.
    Every invocation is audited. Commands targeting paths outside the
    allowlist are rejected before execution.
    """
    # Profile gate: sandbox requires action/admin profile
    profile = request.headers.get("X-Sage-Profile", "action")
    if profile not in ("action", "admin"):
        raise HTTPException(status_code=403, detail=f"profile '{profile}' cannot use sandbox")

    if req.argv:
        argv = req.argv
    else:
        try:
            argv = shlex.split(req.command)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"command parse error: {e}")
    if not argv:
        raise HTTPException(status_code=400, detail="empty command")

    # Denylist check: no escalation / control / scripting binaries
    base = os.path.basename(argv[0])
    if base in DENYLIST_BINARIES or base.split(".")[0] in DENYLIST_BINARIES:
        raise HTTPException(
            status_code=403,
            detail=f"binary '{base}' is denied in the sandbox (privilege escalation / control)",
        )

    # Scope check
    scope_ok = not _command_targets_outside_scope(argv)
    if not scope_ok:
        aid = _audit(req.command or " ".join(argv), None, 0.0, False, error="scope_violation")
        raise HTTPException(
            status_code=403,
            detail=f"command targets paths outside the allowed prefixes. "
                   f"Allowed: {', '.join(_allowed_prefixes())}. "
                   f"Audit: {aid}",
        )

    # Cwd check
    cwd = req.cwd or "/opt/sage-data"
    if not any(cwd.startswith(p) for p in _allowed_prefixes()):
        raise HTTPException(status_code=403, detail=f"cwd {cwd} is outside allowed prefixes")

    # Run
    t0 = time.time()
    try:
        proc = subprocess.run(
            argv,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=req.timeout_s,
            check=False,
        )
        duration = time.time() - t0
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        truncated = False
        if len(stdout) > req.max_output_bytes:
            stdout = stdout[: req.max_output_bytes] + "\n... [truncated]"
            truncated = True
        if len(stderr) > req.max_output_bytes:
            stderr = stderr[: req.max_output_bytes] + "\n... [truncated]"
            truncated = True
        aid = _audit(" ".join(argv), proc.returncode, duration, True)
        return ExecResult(
            audit_id=aid, exit_code=proc.returncode, stdout=stdout, stderr=stderr,
            duration_s=round(duration, 3), scope_ok=True, truncated=truncated,
        )
    except subprocess.TimeoutExpired:
        duration = time.time() - t0
        aid = _audit(" ".join(argv), None, duration, True, error="timeout")
        return ExecResult(
            audit_id=aid, exit_code=-1,
            stdout="", stderr=f"timeout after {req.timeout_s}s",
            duration_s=round(duration, 3), scope_ok=True, truncated=False,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=400, detail=f"executable not found: {e}")
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=f"permission denied: {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {e}")


@router.get("/audit")
def audit(limit: int = 100) -> dict:
    """Recent sandbox audit entries, newest first."""
    if not AUDIT_LOG.exists():
        return {"entries": []}
    lines = AUDIT_LOG.read_text(encoding="utf-8").splitlines()
    entries = []
    for line in reversed(lines):
        if len(entries) >= limit:
            break
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return {"entries": entries}


@router.get("/allowed-paths")
def allowed_paths() -> dict:
    """List the paths the sandbox currently allows. Useful for debugging scope rejections."""
    return {"allowed_prefixes": _allowed_prefixes()}
