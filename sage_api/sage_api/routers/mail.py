"""Mail connector — Sage's IMAP/SMTP interface, Thunderbird-authentic.

Account wizard mirrors Thunderbird's actual autoconfig algorithm:
  1. Mozilla ISPDB (autoconfig.thunderbird.net/v1.1/<domain>)
  2. Domain-hosted config: https://autoconfig.<domain>/mail/config-v1.1.xml,
     http://autoconfig.<domain>/..., .well-known/autoconfig/mail/config-v1.1.xml
  3. Built-in provider table
  4. MX-record heuristics
  5. Generic guess (imap.<domain> / smtp.<domain>)

Each discovered server carries: hostname, port, socketType (SSL|STARTTLS|plain),
and a username template (%EMAILADDRESS% / %EMAILLOCALPART%). The connection
helpers respect socketType — SSL uses the *SSL classes, STARTTLS upgrades a
plain connection, plain connects raw. Authentication hints (OAuth2 vs
password-cleartext) are parsed and surfaced.

Pipeline (unchanged, the important part): poll() marks \\Seen on fetch,
edge-filters, retains high-signal into sage-memory with provenance. Data
stays on the server; the app only sees counts.
"""
from __future__ import annotations

import imaplib
import smtplib
import email
import ssl
import os
import json
import re
import uuid
import logging
import xml.etree.ElementTree as ET
from email.header import decode_header
from email.message import Message
from pathlib import Path
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from sage_api.auth import require_sage_key


logger = logging.getLogger("sage_mail")
logger.setLevel(logging.INFO)


# --- Account storage ---
ACCOUNTS_DIR = Path(os.environ.get("SAGE_MAIL_ACCOUNTS_DIR", "/opt/sage-data/mail/accounts"))
SAGE_MEMORY_URL = os.environ.get("SAGE_MEMORY_URL", "http://127.0.0.1:8000/v1/sage-memory")
SAGE_API_KEY = os.environ.get("SAGE_API_KEY", "")


# =====================================================================
# THUNDERBIRD AUTOCONFIG — same algorithm, same sources
# =====================================================================

ISPDB_URL = "https://autoconfig.thunderbird.net/v1.1/{domain}"

# Thunderbird's config-v1.1.xml spec:
#   <clientConfig version="1.1">
#     <emailProvider id="...">
#       <domain>...</domain>
#       <incomingServer type="imap">
#         <hostname>...</hostname>
#         <port>993</port>
#         <socketType>SSL|STARTTLS|plain</socketType>
#         <username>%EMAILADDRESS%|%EMAILLOCALPART%</username>
#         <authentication>OAuth2|password-cleartext|...</authentication>
#       </incomingServer>
#       <outgoingServer type="smtp">
#         ... same fields ...
#       </outgoingServer>
#     </emailProvider>
#   </clientConfig>

KNOWN_PROVIDERS = {
    "gmail.com":      {"imap": ("imap.gmail.com", 993, "SSL"),   "smtp": ("smtp.gmail.com", 465, "SSL"),   "user": "%EMAILADDRESS%"},
    "googlemail.com": {"imap": ("imap.gmail.com", 993, "SSL"),   "smtp": ("smtp.gmail.com", 465, "SSL"),   "user": "%EMAILADDRESS%"},
    "outlook.com":    {"imap": ("outlook.office365.com", 993, "SSL"),  "smtp": ("smtp-mail.outlook.com", 587, "STARTTLS"), "user": "%EMAILADDRESS%"},
    "hotmail.com":    {"imap": ("outlook.office365.com", 993, "SSL"),  "smtp": ("smtp-mail.outlook.com", 587, "STARTTLS"), "user": "%EMAILADDRESS%"},
    "live.com":       {"imap": ("outlook.office365.com", 993, "SSL"),  "smtp": ("smtp-mail.outlook.com", 587, "STARTTLS"), "user": "%EMAILADDRESS%"},
    "yahoo.com":      {"imap": ("imap.mail.yahoo.com", 993, "SSL"),    "smtp": ("smtp.mail.yahoo.com", 465, "SSL"), "user": "%EMAILADDRESS%"},
    "ymail.com":      {"imap": ("imap.mail.yahoo.com", 993, "SSL"),    "smtp": ("smtp.mail.yahoo.com", 465, "SSL"), "user": "%EMAILADDRESS%"},
    "icloud.com":     {"imap": ("imap.mail.me.com", 993, "SSL"),       "smtp": ("smtp.mail.me.com", 587, "STARTTLS"), "user": "%EMAILLOCALPART%"},
    "aol.com":        {"imap": ("imap.aol.com", 993, "SSL"),           "smtp": ("smtp.aol.com", 587, "STARTTLS"), "user": "%EMAILADDRESS%"},
    "zoho.com":       {"imap": ("imap.zoho.com", 993, "SSL"),          "smtp": ("smtp.zoho.com", 465, "SSL"), "user": "%EMAILADDRESS%"},
    "protonmail.com": {"imap": ("127.0.0.1", 1143, "plain"), "smtp": ("127.0.0.1", 1025, "plain"), "user": "%EMAILADDRESS%"},  # bridge only
}


def _parse_provider_xml(xml_text: str) -> Optional[dict]:
    """Parse a config-v1.1.xml into our internal server dict, honoring the
    socketType and username template exactly like Thunderbird does."""
    try:
        root = ET.fromstring(xml_text)
    except Exception:
        return None
    out = {}
    for prov in root.iter("emailProvider"):
        for incoming in prov.iter("incomingServer"):
            if incoming.get("type") != "imap":
                continue
            h = incoming.findtext("hostname")
            p = incoming.findtext("port")
            if not h or not p:
                continue
            st = (incoming.findtext("socketType") or "SSL").strip().upper()
            out["imap_host"] = h
            out["imap_port"] = int(p)
            out["imap_security"] = st  # SSL | STARTTLS | PLAIN
            out["imap_user_template"] = incoming.findtext("username") or "%EMAILADDRESS%"
            out["imap_auth"] = incoming.findtext("authentication") or "password-cleartext"
            break
        for outgoing in prov.iter("outgoingServer"):
            if outgoing.get("type") != "smtp":
                continue
            h = outgoing.findtext("hostname")
            p = outgoing.findtext("port")
            if not h or not p:
                continue
            st = (outgoing.findtext("socketType") or "SSL").strip().upper()
            out["smtp_host"] = h
            out["smtp_port"] = int(p)
            out["smtp_security"] = st
            out["smtp_user_template"] = outgoing.findtext("username") or "%EMAILADDRESS%"
            out["smtp_auth"] = outgoing.findtext("authentication") or "password-cleartext"
            break
    if out.get("imap_host") and out.get("smtp_host"):
        return out
    return None


def _fetch_domain_config(domain: str) -> Optional[dict]:
    """Thunderbird's second source: config hosted on the user's own domain.
    Tries, in order: https + http autoconfig subdomain, then .well-known."""
    candidates = [
        f"https://autoconfig.{domain}/mail/config-v1.1.xml",
        f"http://autoconfig.{domain}/mail/config-v1.1.xml",
        f"https://{domain}/.well-known/autoconfig/mail/config-v1.1.xml",
        f"http://{domain}/.well-known/autoconfig/mail/config-v1.1.xml",
    ]
    for url in candidates:
        try:
            r = httpx.get(url, timeout=8, follow_redirects=True, verify=False)
            if r.status_code == 200 and "<clientConfig" in r.text:
                cfg = _parse_provider_xml(r.text)
                if cfg:
                    cfg["source"] = "domain-config"
                    return cfg
        except Exception:
            continue
    return None


def _fetch_ispdb(domain: str) -> Optional[dict]:
    """Thunderbird's first source: Mozilla ISPDB."""
    try:
        r = httpx.get(ISPDB_URL.format(domain=domain), timeout=15, follow_redirects=True)
        if r.status_code == 200:
            cfg = _parse_provider_xml(r.text)
            if cfg:
                cfg["source"] = "ispdb"
                return cfg
    except Exception as e:
        logger.warning(f"ISPDB lookup failed for {domain}: {e}")
    return None


def _mx_heuristic(domain: str) -> Optional[dict]:
    try:
        import subprocess
        out = subprocess.run(
            ["sh", "-c", f"getent hosts {domain} 2>/dev/null || nslookup -type=MX {domain} 2>/dev/null | head -8 || true"],
            capture_output=True, text=True, timeout=8,
        ).stdout
        low = out.lower()
        if "google" in low or "googlemail" in low:
            return {"imap_host": "imap.gmail.com", "imap_port": 993, "imap_security": "SSL",
                    "smtp_host": "smtp.gmail.com", "smtp_port": 465, "smtp_security": "SSL",
                    "source": "mx-heuristic"}
        if "outlook" in low or "office365" in low or "microsoft" in low:
            return {"imap_host": "outlook.office365.com", "imap_port": 993, "imap_security": "SSL",
                    "smtp_host": "smtp-mail.outlook.com", "smtp_port": 587, "smtp_security": "STARTTLS",
                    "source": "mx-heuristic"}
        if "yahoo" in low:
            return {"imap_host": "imap.mail.yahoo.com", "imap_port": 993, "imap_security": "SSL",
                    "smtp_host": "smtp.mail.yahoo.com", "smtp_port": 465, "smtp_security": "SSL",
                    "source": "mx-heuristic"}
        if "zoho" in low:
            return {"imap_host": "imap.zoho.com", "imap_port": 993, "imap_security": "SSL",
                    "smtp_host": "smtp.zoho.com", "smtp_port": 465, "smtp_security": "SSL",
                    "source": "mx-heuristic"}
    except Exception:
        pass
    return None


def autoconfig(email_address: str) -> dict:
    """Thunderbird's real algorithm: ISPDB -> domain config -> table -> MX -> guess."""
    domain = email_address.split("@")[-1].lower() if "@" in email_address else email_address.lower()
    local = email_address.split("@")[0] if "@" in email_address else ""

    cfg = (_fetch_ispdb(domain) or _fetch_domain_config(domain)
           or _fallback_table(domain) or _mx_heuristic(domain) or _generic_guess(domain))

    # Resolve username template -> actual login username
    def resolve_user(template: str) -> str:
        if not template or "%EMAILADDRESS%" in template:
            return email_address
        if "%EMAILLOCALPART%" in template:
            return local
        return template

    cfg.setdefault("imap_user_template", "%EMAILADDRESS%")
    cfg.setdefault("smtp_user_template", "%EMAILADDRESS%")
    cfg["imap_username"] = resolve_user(cfg.get("imap_user_template", "%EMAILADDRESS%"))
    cfg["smtp_username"] = resolve_user(cfg.get("smtp_user_template", "%EMAILADDRESS%"))
    cfg.setdefault("imap_security", "SSL")
    cfg.setdefault("smtp_security", "SSL")
    cfg.setdefault("imap_auth", "password-cleartext")
    cfg.setdefault("smtp_auth", "password-cleartext")
    cfg["domain"] = domain
    return cfg


def _fallback_table(domain: str) -> Optional[dict]:
    if domain not in KNOWN_PROVIDERS:
        return None
    p = KNOWN_PROVIDERS[domain]
    return {
        "imap_host": p["imap"][0], "imap_port": p["imap"][1], "imap_security": p["imap"][2],
        "smtp_host": p["smtp"][0], "smtp_port": p["smtp"][1], "smtp_security": p["smtp"][2],
        "imap_user_template": p["user"], "smtp_user_template": p["user"],
        "source": "table",
    }


def _generic_guess(domain: str) -> dict:
    return {
        "imap_host": f"imap.{domain}", "imap_port": 993, "imap_security": "SSL",
        "smtp_host": f"smtp.{domain}", "smtp_port": 465, "smtp_security": "SSL",
        "source": "guess",
    }


# =====================================================================
# CONNECTIONS — honor socketType (SSL / STARTTLS / plain)
# =====================================================================

def _ctx() -> ssl.SSLContext:
    return ssl.create_default_context()


def _mint_gmail_access_token(refresh_token: str) -> str:
    """Exchange an OAuth2 refresh token for an access token (Thunderbird's client)."""
    import urllib.parse
    data = urllib.parse.urlencode({
        "client_id": "406964657835-aq8lmia8j95dhl1a2bvharmfk3t1hgqj.apps.googleusercontent.com",
        "client_secret": "kSmqreRr0qwBWJgbf5Y-PjSU",
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }).encode()
    import urllib.request
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=data)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            import json as _json
            d = _json.loads(r.read().decode())
            return d["access_token"]
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"OAuth2 token refresh failed: {e}")


def _imap_connect(account: dict) -> imaplib.IMAP4:
    """Connect respecting the discovered security mode and auth method."""
    sec = (account.get("imap_security") or "SSL").upper()
    host = account["imap_host"]
    port = account.get("imap_port", 993)
    if sec == "SSL":
        imap = imaplib.IMAP4_SSL(host, port, ssl_context=_ctx(), timeout=30)
    else:
        imap = imaplib.IMAP4(host, port)
        if sec == "STARTTLS":
            imap.starttls(ssl_context=_ctx())
    user = account["imap_username"] if "imap_username" in account else account["username"]
    auth = (account.get("auth_method") or "password-cleartext").lower()
    if "oauth2" in auth or "xoauth" in auth or account.get("refresh_token"):
        tok = _mint_gmail_access_token(account["refresh_token"])
        auth_str = f"user={user}\x01auth=Bearer {tok}\x01\x01"
        imap.authenticate("XOAUTH2", lambda x: auth_str.encode())
    else:
        imap.login(user, account["password"])
    return imap


def _smtp_connect(account: dict) -> smtplib.SMTP:
    sec = (account.get("smtp_security") or "SSL").upper()
    host = account["smtp_host"]
    port = account.get("smtp_port", 465)
    if sec == "SSL":
        s = smtplib.SMTP_SSL(host, port, context=_ctx(), timeout=30)
    else:
        s = smtplib.SMTP(host, port, timeout=30)
        if sec == "STARTTLS":
            s.starttls(context=_ctx())
    return s


# =====================================================================
# MIME + edge filter (unchanged semantics)
# =====================================================================

def _decode_header_value(value: str) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    out = []
    for text, charset in parts:
        if isinstance(text, bytes):
            out.append(text.decode(charset or "utf-8", errors="replace"))
        else:
            out.append(text)
    return "".join(out).strip()


def _extract_text(msg: Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            ct = part.get_content_type()
            if "attachment" in (part.get("Content-Disposition") or "").lower():
                continue
            if ct == "text/plain":
                payload = part.get_payload(decode=True)
                if payload:
                    return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        for part in msg.walk():
            ct = part.get_content_type()
            if "attachment" in (part.get("Content-Disposition") or "").lower():
                continue
            if ct == "text/html":
                payload = part.get_payload(decode=True)
                if payload:
                    html = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
                    return re.sub(r"<[^>]+>", " ", html)
        return ""
    payload = msg.get_payload(decode=True)
    if not payload:
        return ""
    ct = msg.get_content_type()
    text = payload.decode(msg.get_content_charset() or "utf-8", errors="replace")
    return re.sub(r"<[^>]+>", " ", text) if ct == "text/html" else text


DEFAULT_SIGNAL_KEYWORDS = [
    "decision", "agreed", "approved", "rejected", "todo", "action item",
    "deadline", "schedule", "meeting", "reminder", "please send", "please review",
    "can you", "let's", "ship", "deliver", "next step", "follow up",
    "invoice", "payment", "contract", "proposal", "quote", "urgent",
]
NOISE_KEYWORDS = [
    "unsubscribe", "marketing", "promotion", "discount", "offer",
    "newsletter", "view in browser", "no-reply", "noreply", "do not reply",
]


def _is_high_signal(msg: Message, text: str, account: dict) -> bool:
    from_email = (msg.get("From") or "").lower()
    subject = _decode_header_value(msg.get("Subject") or "").lower()
    body = text.lower()
    for kw in NOISE_KEYWORDS + account.get("noise_keywords", []):
        if kw.lower() in subject or kw.lower() in body:
            return False
    for s in account.get("signal_senders") or []:
        if s.lower() in from_email:
            return True
    for kw in account.get("signal_keywords") or DEFAULT_SIGNAL_KEYWORDS:
        if kw.lower() in subject or kw.lower() in body:
            return True
    return False


def _fetch_and_mark_unread(imap: imaplib.IMAP4, folder: str, limit: int = 50) -> list[tuple[Message, bytes]]:
    imap.select(f'"{folder}"' if " " in folder or "&" in folder else folder, readonly=False)
    typ, data = imap.search(None, "UNSEEN")
    if not data or not data[0]:
        return []
    ids = data[0].split()[-limit:]
    results = []
    for mid in ids:
        try:
            typ, msgdata = imap.fetch(mid, "(RFC822 FLAGS)")
            if not msgdata or not msgdata[0]:
                continue
            msg = email.message_from_bytes(msgdata[0][1])
            results.append((msg, mid))
            try:
                imap.store(mid, "+FLAGS", "(\\Seen)")
            except Exception:
                pass
        except Exception:
            continue
    return results


def _retain_message(account: dict, subject: str, from_: str, date: str, text: str, message_id: str, shelf_path: Optional[str]) -> dict:
    summary = f"From: {from_}\nSubject: {subject}\nDate: {date}\n\n"
    full = (summary + text[:4000]).strip()
    payload = {
        "bank_id": "ceaser-core",
        "content": full,
        "source": f"mail:{account['id']}:{message_id}",
        "machine": "vps",
        "signal": "high",
        "metadata": {"account": account["label"], "from": from_, "subject": subject[:200], "date": date},
    }
    if shelf_path:
        payload["shelf_path"] = shelf_path
    with httpx.Client(timeout=180, headers={"X-Sage-Key": SAGE_API_KEY}) as c:
        r = c.post(f"{SAGE_MEMORY_URL}/retain", json=payload)
        r.raise_for_status()
        return r.json()


# =====================================================================
# ROUTER
# =====================================================================

router = APIRouter(prefix="/v1/mail", tags=["mail"], dependencies=[Depends(require_sage_key)])


class AutoconfigIn(BaseModel):
    label: str = Field(..., description="Human name for this account, e.g. 'Gmail' or 'VR Centre'")
    email: str = Field(..., description="Full email address")
    password: str = Field(..., description="Password or app password")


class AccountOut(BaseModel):
    id: str
    label: str
    username: str
    imap_host: str
    imap_port: int
    imap_security: str = "SSL"
    smtp_host: str
    smtp_port: int
    smtp_security: str = "SSL"
    config_source: str = ""
    auth_method: str = "password"


class PollIn(BaseModel):
    folder: str = "INBOX"
    limit: int = 50
    shelf_path: Optional[str] = None


class PollResult(BaseModel):
    fetched: int
    retained: int
    skipped_low_signal: int
    error: Optional[str] = None


@router.post("/autoconfig", response_model=AccountOut)
def add_account_auto(req: AutoconfigIn) -> AccountOut:
    """Thunderbird-style: email + password only. Detects servers via the same
    algorithm Thunderbird uses, respects discovered security + username
    template, verifies by logging in, saves."""
    cfg = autoconfig(req.email)
    acc_id = uuid.uuid4().hex[:12]
    account = {
        "id": acc_id,
        "label": req.label,
        "username": req.email,
        "imap_username": cfg["imap_username"],
        "smtp_username": cfg["smtp_username"],
        "password": req.password,
        "imap_host": cfg["imap_host"],
        "imap_port": cfg["imap_port"],
        "imap_security": cfg["imap_security"],
        "smtp_host": cfg["smtp_host"],
        "smtp_port": cfg["smtp_port"],
        "smtp_security": cfg["smtp_security"],
        "config_source": cfg.get("source", "guess"),
        "auth_method": cfg.get("imap_auth", "password-cleartext"),
    }
    # Verify by actually connecting (Thunderbird does this silently)
    try:
        imap = _imap_connect(account)
        imap.logout()
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=(
                f"IMAP login failed for {cfg['imap_host']}:{cfg['imap_port']} "
                f"({cfg.get('imap_security')}, user='{cfg['imap_username']}') — {type(e).__name__}. "
                f"Config source: {cfg.get('source')}. "
                f"Auth expected: {cfg.get('imap_auth')}. "
                f"If the provider uses OAuth2 or 2FA, generate an app password "
                f"(Google: myaccount.google.com/apppasswords)."
            ),
        )
    p = ACCOUNTS_DIR / f"{acc_id}.json"
    ACCOUNTS_DIR.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(account, indent=2), encoding="utf-8")
    tmp.rename(p)
    p.chmod(0o600)
    return AccountOut(
        id=acc_id, label=req.label, username=req.email,
        imap_host=cfg["imap_host"], imap_port=cfg["imap_port"],
        imap_security=cfg["imap_security"],
        smtp_host=cfg["smtp_host"], smtp_port=cfg["smtp_port"],
        smtp_security=cfg["smtp_security"],
        config_source=cfg.get("source", "guess"),
        auth_method=cfg.get("imap_auth", "password-cleartext"),
    )


@router.get("/accounts")
def list_accounts() -> list[AccountOut]:
    out = []
    if ACCOUNTS_DIR.exists():
        for p in sorted(ACCOUNTS_DIR.glob("*.json")):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                out.append(AccountOut(
                    id=d.get("id", ""), label=d.get("label", ""), username=d.get("username", ""),
                    imap_host=d.get("imap_host", ""), imap_port=d.get("imap_port", 0),
                    imap_security=d.get("imap_security", "SSL"),
                    smtp_host=d.get("smtp_host", ""), smtp_port=d.get("smtp_port", 0),
                    smtp_security=d.get("smtp_security", "SSL"),
                    config_source=d.get("config_source", ""),
                    auth_method=d.get("auth_method", "password"),
                ))
            except Exception:
                pass
    return out


@router.delete("/accounts/{account_id}")
def delete_account(account_id: str) -> dict:
    p = ACCOUNTS_DIR / f"{account_id}.json"
    if p.exists():
        p.unlink()
    return {"deleted": account_id}


@router.post("/poll", response_model=PollResult)
def poll_mail(req: PollIn, account_id: str) -> PollResult:
    if not ACCOUNTS_DIR.exists():
        return PollResult(fetched=0, retained=0, skipped_low_signal=0, error="no accounts configured")
    accounts = []
    for p in ACCOUNTS_DIR.glob("*.json"):
        try:
            acc = json.loads(p.read_text(encoding="utf-8"))
            if account_id and acc["id"] != account_id:
                continue
            accounts.append(acc)
        except Exception:
            continue

    total_fetched = total_retained = total_skipped = 0
    for acc in accounts:
        try:
            imap = _imap_connect(acc)
        except Exception:
            continue
        try:
            pairs = _fetch_and_mark_unread(imap, req.folder, req.limit)
            for msg, mid in pairs:
                text = _extract_text(msg)
                subject = _decode_header_value(msg.get("Subject") or "")
                from_ = msg.get("From") or ""
                date = msg.get("Date") or ""
                mid_str = (msg.get("Message-ID") or f"uid-{mid.decode()}").strip()
                if not text or not _is_high_signal(msg, text, acc):
                    total_skipped += 1
                    continue
                try:
                    _retain_message(acc, subject, from_, date, text, mid_str, req.shelf_path)
                    total_retained += 1
                except Exception:
                    total_skipped += 1
                total_fetched += 1
        except Exception as e:
            logger.warning(f"poll failed for {acc.get('label')}: {e}")
        finally:
            try:
                imap.close()
                imap.logout()
            except Exception:
                pass

    return PollResult(fetched=total_fetched, retained=total_retained, skipped_low_signal=total_skipped)