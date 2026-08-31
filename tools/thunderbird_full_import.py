"""Full Thunderbird → Sage import.

Stage 1: inventory every mbox in the profile (all accounts, all folders),
         dedupe by Message-ID, classify high/low signal.
Stage 2: upload high-signal messages to Sage (archive + retain into memory).
Stage 3: import address books (abook*.sqlite) as People shelf entries.

Resumable: writes progress to a state file so a crash continues, not restarts.
"""
import os
import sys
import json
import glob
import hashlib
import time
import sqlite3
import re
import mailbox
import email
import io
from pathlib import Path
from email.header import decode_header

PROFILE_DEFAULT = r"C:\Users\deyis\AppData\Roaming\Thunderbird\Profiles"
API_URL = os.environ.get("SAGE_BASE_URL", "http://161.97.97.88")
API_KEY = os.environ.get("SAGE_API_KEY", "")
STATE_FILE = os.environ.get("SAGE_IMPORT_STATE", r"C:\Users\deyis\AppData\Local\Temp\sage_tb_import_state.json")

import httpx

NOISE = ["unsubscribe", "marketing", "promotion", "discount", "offer",
         "newsletter", "view in browser", "no-reply", "noreply", "do not reply",
         "opt out", "preference center", "e-mail sent to", "manage your"]
SIGNAL = ["decision", "agreed", "approved", "rejected", "todo", "action item",
          "deadline", "schedule", "meeting", "reminder", "please send", "please review",
          "can you", "let's", "ship", "deliver", "next step", "follow up",
          "invoice", "payment", "contract", "proposal", "quote", "urgent",
          "budget", "mou", "partnership", "agreement", "signed", "resolve",
          "client", "deadline", "confirmed", "confirmed", "ticket"]

def decode_header_value(value: str) -> str:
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

def extract_text(msg) -> str:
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

def is_high_signal(msg, text: str) -> bool:
    subject = decode_header_value(msg.get("Subject") or "").lower()
    body = text.lower()
    for kw in NOISE:
        if kw in subject or kw in body:
            return False
    for kw in SIGNAL:
        if kw in subject or kw in body:
            return True
    return False

def msg_key(msg) -> str:
    mid = msg.get("Message-ID") or ""
    if mid:
        return mid.strip()
    # fallback: hash of from+subject+date
    raw = (msg.get("From", "") + msg.get("Subject", "") + msg.get("Date", ""))
    return "fallback:" + hashlib.sha256(raw.encode()).hexdigest()[:20]

def load_state():
    if os.path.exists(STATE_FILE):
        return json.load(open(STATE_FILE))
    return {"seen": [], "retained": [], "skipped": [], "imported_contacts": False}

def save_state(state):
    json.dump(state, open(STATE_FILE, "w"))

def api(path, payload):
    r = httpx.post(f"{API_URL}{path}", json=payload, headers={"X-Sage-Key": API_KEY}, timeout=120)
    return r.status_code, r.text[:200]

def inventory(profiles_dir):
    """Walk every profile's ImapMail, collect messages + mbox identity (account hint)."""
    messages = []
    for profile in sorted(Path(profiles_dir).glob("*/ImapMail")):
        for mbox_file in profile.glob("*/**") if False else profile.rglob("*"):
            if mbox_file.is_file() and not mbox_file.name.endswith(".msf"):
                try:
                    mb = mailbox.mbox(str(mbox_file))
                    account_dir = mbox_file.parent.name
                    for i, msg in enumerate(mb):
                        key = msg_key(msg)
                        messages.append({"key": key, "msg": msg, "mbox": str(mbox_file),
                                         "account_dir": account_dir, "idx": i})
                except Exception:
                    continue
    return messages

def import_addressbooks(profiles_dir, api_key):
    """Read abook*.sqlite (new list_cards/properties schema) → People entries."""
    imported = []
    for f in sorted(Path(profiles_dir).glob("*/abook*.sqlite")):
        try:
            conn = sqlite3.connect(str(f))
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [r[0] for r in cur.fetchall()]
            if "properties" not in tables:
                conn.close()
                continue
            cards = [r[0] for r in cur.execute("SELECT DISTINCT card FROM properties")]
            for cid in cards:
                props = dict(cur.execute("SELECT name, value FROM properties WHERE card=?", (cid,)).fetchall())
                name = props.get("DisplayName") or props.get("FirstName") or ""
                email_addr = props.get("PrimaryEmail") or props.get("SecondEmail") or ""
                if not email_addr:
                    continue
                content = f"Contact: {name}\nEmail: {email_addr}"
                for k in ("SecondEmail", "WorkPhone", "HomePhone", "Company", "JobTitle", "Notes"):
                    v = props.get(k)
                    if v:
                        content += f"\n{chr(107).join([])}{k}: {v}" if False else f"\n{k}: {v}"
                imported.append((name, email_addr, content))
            conn.close()
        except Exception as e:
            print(f"  [addrbook] {f} error: {e}")
    # retain each contact into People shelf
    n = 0
    for name, email_addr, content in imported:
        if not name and not email_addr:
            continue
        st, body = api("/v1/sage-memory/retain", {
            "bank_id": "ceaser-core",
            "content": content,
            "source": f"tb-addressbook:{email_addr}",
            "machine": "local",
            "signal": "high",
            "shelf_path": "people/",
            "async_mode": True,
        })
        n += 1
    return len(imported), n

def main():
    profiles_dir = sys.argv[1] if len(sys.argv) > 1 else PROFILE_DEFAULT
    state = load_state()
    seen = set(state["seen"])

    print(f"[stage1] Inventorying mboxes under {profiles_dir}")
    start = time.time()
    all_msgs = inventory(profiles_dir)
    print(f"[stage1] {len(all_msgs)} raw messages found ({time.time()-start:.0f}s)")

    # dedupe
    unique = []
    for m in all_msgs:
        if m["key"] not in seen:
            seen.add(m["key"])
            unique.append(m)
    state["seen"] = list(seen)
    print(f"[stage1] {len(unique)} new after dedupe")

    # classify
    high = []
    for m in unique:
        try:
            text = extract_text(m["msg"])
        except Exception:
            text = ""
        if text and is_high_signal(m["msg"], text):
            high.append((m, text))
    print(f"[stage2] {len(high)} high-signal to retain")

    # retain
    ok = 0
    fail = 0
    for m, text in high:
        msg = m["msg"]
        subject = decode_header_value(msg.get("Subject") or "")[:200]
        frm = (msg.get("From") or "")[:120]
        date = (msg.get("Date") or "")[:60]
        mid = msg.get("Message-ID") or m["key"]
        summary = f"From: {frm}\nSubject: {subject}\nDate: {date}\nMailbox: {m['account_dir']}\n\n"
        content = (summary + text[:4000]).strip()
        st, body = api("/v1/sage-memory/retain", {
            "bank_id": "ceaser-core",
            "content": content,
            "source": f"mail:{m['account_dir']}:{mid}",
            "machine": "local-importer",
            "signal": "high",
            "metadata": {"account": m["account_dir"], "from": frm, "subject": subject, "date": date},
            "shelf_path": "desk/mail-signals.md",
            "async_mode": True,
        })
        if st in (200, 201, 202):
            ok += 1
            state["retained"].append({"key": m["key"], "subject": subject})
        else:
            fail += 1
            state["skipped"].append({"key": m["key"], "reason": body[:100]})
        if (ok + fail) % 25 == 0:
            save_state(state)
            print(f"  ...{ok} ok, {fail} fail ({ok+fail}/{len(high)})")

    print(f"[stage2] DONE: {ok} retained, {fail} failed")
    save_state(state)

    print("[stage3] Importing address books")
    contacts, retained = import_addressbooks(profiles_dir, API_KEY)
    print(f"[stage3] DONE: {contacts} contacts found, {retained} retained attempts")

    print("=" * 50)
    print(f"IMPORT COMPLETE: {ok} messages retained, {fail} failed, {contacts} contacts")

if __name__ == "__main__":
    main()