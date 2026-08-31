"""Profile isolation — Sage's multi-profile security layer.

Per the design doc (Section 9/Phase 8): split at minimum into a research
profile (read access, memory recall, library reads) and an action profile
(write access, sandbox, mail send). A request carries a profile header;
the router applies the appropriate policy.

This is a policy layer over the existing endpoints — it doesn't duplicate
their logic, it gates what they're allowed to do.
"""
from __future__ import annotations

import os
import json
import logging
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from sage_api.auth import require_sage_key

logger = logging.getLogger("sage_profiles")
logger.setLevel(logging.INFO)

router = APIRouter(prefix="/v1/profiles", tags=["profiles"], dependencies=[Depends(require_sage_key)])

# Policy: which profile can do what.
#   research: read-only (library reads, memory recall, desk)
#   action:   full (writes, sandbox, mail, retain)
#   admin:    everything + user management
POLICY = {
    "research": {
        "can_write": False,
        "can_sandbox": False,
        "can_mail": False,
        "can_retain": False,
        "label": "Read-only knowledge access",
    },
    "action": {
        "can_write": True,
        "can_sandbox": True,
        "can_mail": True,
        "can_retain": True,
        "label": "Full capability access",
    },
    "admin": {
        "can_write": True,
        "can_sandbox": True,
        "can_mail": True,
        "can_retain": True,
        "can_manage": True,
        "label": "Admin access",
    },
}

# Audit of profile access changes
ACCESS_LOG = Path(os.environ.get("SAGE_PROFILE_LOG", "/opt/sage-data/profile_audit.log"))


def _log(profile: str, action: str, detail: str = "") -> None:
    try:
        ACCESS_LOG.parent.mkdir(parents=True, exist_ok=True)
        line = {
            "ts": datetime.utcnow().isoformat() + "Z",
            "profile": profile,
            "action": action,
            "detail": detail[:200],
        }
        with open(ACCESS_LOG, "a") as f:
            f.write(json.dumps(line) + "\n")
    except Exception:
        pass


def check_profile(request: Request, required: str = "action") -> str:
    """Validate the X-Sage-Profile header against policy.
    Returns the profile name; raises 403 if the profile can't do `required`.
    """
    profile = request.headers.get("X-Sage-Profile", "action")
    if profile not in POLICY:
        raise HTTPException(status_code=403, detail=f"unknown profile: {profile}")
    p = POLICY[profile]
    checks = {
        "read": True,  # everyone can read
        "write": p["can_write"],
        "sandbox": p["can_sandbox"],
        "mail": p["can_mail"],
        "retain": p["can_retain"],
        "admin": p.get("can_manage", False),
    }
    if not checks.get(required, True):
        raise HTTPException(status_code=403, detail=f"profile '{profile}' cannot {required}")
    return profile


@router.get("/policy")
def get_policy() -> dict:
    return {
        name: {k: v for k, v in policy.items() if k != "label"} | {"label": policy["label"]}
        for name, policy in POLICY.items()
    }


@router.post("/audit")
def audit(limit: int = 50) -> dict:
    if not ACCESS_LOG.exists():
        return {"entries": []}
    lines = ACCESS_LOG.read_text().splitlines()
    entries = []
    for line in reversed(lines):
        if len(entries) >= limit:
            break
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return {"entries": entries}
