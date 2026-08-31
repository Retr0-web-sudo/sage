"""Agent endpoint — server-side conversational loop for Sage.

This is the same agent loop as sage_client.real_agent.SageAgent but running
on the server, so the JARVIS UI can talk to Sage directly without needing
the client package. It reuses the same desk-loading, recall seeding, and
tool dispatch logic.

Endpoints:
  POST /v1/agent/ask  {question, max_steps}  -> {answer, steps_used, tools_used}
  GET  /v1/agent/health                     -> {configured, model, base_url}
"""
from __future__ import annotations

import os
import json
import logging
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from sage_api.auth import require_sage_key
from sage_api.routers.sage_memory import _call_backend, DEFAULT_BANK

logger = logging.getLogger("sage_agent")
logger.setLevel(logging.INFO)

router = APIRouter(prefix="/v1/agent", tags=["agent"], dependencies=[Depends(require_sage_key)])

# LLM config — server-side reads from its own env (DeepSeek)
LLM_BASE_URL = os.environ.get("SAGE_LLM_BASE_URL", "https://api.deepseek.com/v1")
LLM_MODEL = os.environ.get("SAGE_MODEL", "deepseek-v4-flash")
LLM_API_KEY = os.environ.get("SAGE_LLM_API_KEY", "")

LIBRARY_BASE = "http://127.0.0.1:8000"
LIBRARY_KEY = os.environ.get("SAGE_API_KEY", "")


def _library_get(path: str, params: Optional[dict] = None) -> dict:
    with httpx.Client(base_url=LIBRARY_BASE, headers={"X-Sage-Key": LIBRARY_KEY}, timeout=15) as c:
        r = c.get(path, params=params)
        if r.status_code == 200:
            return r.json()
        return {"error": f"{r.status_code}"}


def _library_post(path: str, body: dict) -> dict:
    with httpx.Client(base_url=LIBRARY_BASE, headers={"X-Sage-Key": LIBRARY_KEY}, timeout=30) as c:
        r = c.post(path, json=body)
        if r.status_code == 200:
            return r.json()
        return {"error": f"{r.status_code}"}


def _dispatch(name: str, args: dict) -> str:
    """Server-side tool dispatch. Mirrors sage_client.real_agent._dispatch_tool."""
    try:
        if name == "library_get_page":
            r = _library_get("/v1/library/page", {"path": args.get("path", "")})
            return r.get("content", str(r))[:4000]
        if name == "library_list_shelf":
            r = _library_get(f"/v1/library/shelf/{args.get('shelf', '')}")
            return json.dumps(r)[:4000]
        if name == "library_write_page":
            r = _library_post("/v1/library/page", {"path": args.get("path", ""), "content": args.get("content", "")})
            return json.dumps(r)
        if name == "memory_recall":
            r = _call_backend("POST", f"/v1/default/banks/{DEFAULT_BANK}/memories/recall",
                              json_body={"query": args.get("query", ""), "limit": args.get("limit", 5)})
            return json.dumps(r)[:4000]
        if name == "memory_retain":
            r = _call_backend("POST", f"/v1/default/banks/{DEFAULT_BANK}/memories",
                              json_body={"items": [{"content": args.get("content", ""), "fact_type": "world"}]})
            return json.dumps(r)
        if name == "sandbox_exec":
            # The sandbox router is on the same app; call via httpx to keep the audit trail
            r = _library_post("/v1/sandbox/exec", {"argv": args.get("argv", [])})
            return json.dumps(r)[:4000]
        return json.dumps({"error": f"unknown tool: {name}"})
    except Exception as e:
        return json.dumps({"error": f"{type(e).__name__}: {e}"})


# Tool schema — same as the client but with descriptions tuned for the server context
TOOLS = [
    {"type": "function", "function": {"name": "library_get_page", "description": "Read a library page by path (e.g. 'desk/identity.md', 'shelves/Work/Work — LetiAfa VR Centre.md').", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "library_list_shelf", "description": "List pages in a shelf: Work, People, TechVentures, Artifacts, Emotional, Health, Money, Learning, Creative.", "parameters": {"type": "object", "properties": {"shelf": {"type": "string"}}, "required": ["shelf"]}}},
    {"type": "function", "function": {"name": "library_write_page", "description": "Write or update a library page.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
    {"type": "function", "function": {"name": "memory_recall", "description": "Search long-term memory for facts relevant to a query.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "default": 5}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "memory_retain", "description": "Store a self-contained fact in long-term memory.", "parameters": {"type": "object", "properties": {"content": {"type": "string"}}, "required": ["content"]}}},
    {"type": "function", "function": {"name": "sandbox_exec", "description": "Run a shell command (audited, scoped). Use for inspecting files or checking status.", "parameters": {"type": "object", "properties": {"argv": {"type": "array", "items": {"type": "string"}}}, "required": ["argv"]}}},
]


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    max_steps: int = Field(default=8, ge=1, le=20)


class AskResponse(BaseModel):
    answer: str
    steps_used: int
    tools_used: list[str]


@router.get("/health")
def agent_health():
    return {
        "configured": bool(LLM_API_KEY),
        "model": LLM_MODEL,
        "base_url": LLM_BASE_URL.replace(LLM_API_KEY, "***") if LLM_API_KEY else LLM_BASE_URL,
        "tools": [t["function"]["name"] for t in TOOLS],
    }


@router.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    if not LLM_API_KEY:
        raise HTTPException(status_code=503, detail="SAGE_LLM_API_KEY not configured on server")
    if len(LLM_API_KEY) < 16:
        raise HTTPException(status_code=503, detail="SAGE_LLM_API_KEY invalid format")

    # Seed context: desk index + recall
    desk = _library_get("/v1/library/desk")
    desk_names = desk.get("pages", [])
    try:
        recalled = _call_backend("POST", f"/v1/default/banks/{DEFAULT_BANK}/memories/recall",
                                 json_body={"query": req.question, "limit": 5})
        rec_items = recalled.get("results", [])
    except Exception:
        rec_items = []

    rec_text = "\n".join(f"- {i.get('text','')[:200]}" for i in rec_items[:5]) or "(none)"
    desk_text = "\n".join(f"- {n}" for n in desk_names[:20]) or "(none)"

    system = f"""You are Sage, a personal AI agent for Ceaser. Not a generic assistant — you know
him, his work, his projects, his voice.

Tone: direct, practical, honest. No filler, no AI-isms. Match Ceaser's voice.
Identity: Ceaser_Sage. Legal name: John Kwame Lemawu Gomashie.

Desk pages available:
{desk_text}

Recalled memories:
{rec_text}

You have tools: library_get_page, library_list_shelf, library_write_page,
memory_recall, memory_retain, sandbox_exec. Use them when you need information
or want to remember something. Answer in Ceaser's voice, direct, bullets for lists."""

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": req.question},
    ]

    tools_used = []
    for step in range(req.max_steps):
        try:
            with httpx.Client(timeout=180) as c:
                r = c.post(
                    f"{LLM_BASE_URL}/chat/completions",
                    headers={"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"},
                    json={"model": LLM_MODEL, "messages": messages, "tools": TOOLS, "max_tokens": 2048, "temperature": 0.3},
                )
                r.raise_for_status()
                resp = r.json()
        except httpx.HTTPStatusError as e:
            return AskResponse(answer=f"(LLM error {e.response.status_code}: {e.response.text[:200]})", steps_used=step + 1, tools_used=tools_used)
        except Exception as e:
            return AskResponse(answer=f"(LLM call failed: {type(e).__name__}: {e})", steps_used=step + 1, tools_used=tools_used)

        msg = resp.get("choices", [{}])[0].get("message", {})
        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            return AskResponse(answer=msg.get("content", "(empty)"), steps_used=step + 1, tools_used=tools_used)

        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": tool_calls})
        for tc in tool_calls:
            fn = tc.get("function", {})
            name = fn.get("name", "")
            tools_used.append(name)
            try:
                args = json.loads(fn.get("arguments", "{}"))
            except json.JSONDecodeError:
                args = {}
            result = _dispatch(name, args)
            messages.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": result})

    return AskResponse(answer="(reached max steps without final answer)", steps_used=req.max_steps, tools_used=tools_used)
