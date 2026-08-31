"""Real LLM-backed Sage agent loop.

Replaces the keyword-stub `ask()` in sage_client/agent.py. The shape is:
  1. User asks a question (or gives a task).
  2. Sage loads the desk + runs a recall on sage-memory for relevant context.
  3. Sage calls an LLM (OpenRouter free model by default) with the question,
     the desk, the recalled context, and a tool list.
  4. The LLM responds with either a final answer or a tool call.
  5. If tool call, Sage dispatches to /v1/library, /v1/sage-memory, /v1/sandbox.
  6. Tool result is appended to the conversation, LLM is called again.
  7. Loop until final answer or max steps.

The LLM is the brain. The tool calls are the hands. Sage is the wiring.
"""
from __future__ import annotations

import os
import json
import time
import httpx
from typing import Optional

from .config import load_config
from .transport import Transport
from .memory import MemoryClient
from .library import LibraryClient
from .identity import load_or_init_soul
from .config import Config


# System prompt template. Kept short — most of the context comes from
# the desk pages and the recalled memories, not from this prompt.
SYSTEM_PROMPT_TEMPLATE = """You are Sage, a personal AI agent for Ceaser. You are not a
generic assistant — you know him, his work, his projects, his voice.

Your tone: direct, practical, honest. No filler, no AI-isms. Match Ceaser's
voice. If you don't know something, say so rather than inventing.

Identity: Ceaser_Sage. Legal name: John Kwame Lemawu Gomashie.

You have access to:
  - The desk (always-loaded core pages, listed below)
  - The library (9 shelves of topic docs)
  - sage-memory (retain/recall/reflect — long-term memory)
  - The sandbox (run shell commands, audited)

## Current desk pages
{desk_index}

## Recalled memories for this question
{recalled}

When you need information from the library, you may read specific pages by
name. When you need to remember something, you may retain. When you need
to act, you may use the sandbox.

Respond in Ceaser's voice. Be direct. Use bullets for lists.
"""


# Tool definitions exposed to the LLM (OpenAI-compatible tool calling format)
TOOL_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "library_get_page",
            "description": "Read a single page from the library by its path. Path is like 'desk/identity.md' or 'shelves/Work/Work — LetiAfa VR Centre.md'. Use the desk index or shelves to find the right page name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path under the library root, e.g. 'desk/identity.md' or 'shelves/Work/SomePage.md'"}
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "library_list_shelf",
            "description": "List the pages in a specific shelf (Work, People, TechVentures, Artifacts, Emotional, Health, Money, Learning, Creative).",
            "parameters": {
                "type": "object",
                "properties": {
                    "shelf": {"type": "string", "description": "Shelf name"}
                },
                "required": ["shelf"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "memory_recall",
            "description": "Search long-term memory (sage-memory) for facts relevant to a query. Returns matching memories with relevance scores.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "limit": {"type": "integer", "default": 5},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "memory_retain",
            "description": "Store a fact in long-term memory. Use this when the user tells you something worth remembering. The fact should be self-contained.",
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "Self-contained fact to remember."},
                    "source": {"type": "string", "default": "chat", "description": "Where this fact came from: chat, file, observation, etc."},
                },
                "required": ["content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "sandbox_exec",
            "description": "Run a shell command in the audited sandbox. Only paths under /opt/sage-data, /opt/sage-api, /opt/sage-worker, /tmp, /home/sage are allowed. Use for inspecting files, checking status, listing directories. Don't use for mutations without user consent.",
            "parameters": {
                "type": "object",
                "properties": {
                    "argv": {"type": "array", "items": {"type": "string"}, "description": "Command as argv array, no shell."},
                    "timeout_s": {"type": "integer", "default": 30},
                },
                "required": ["argv"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "library_write_page",
            "description": "Write or update a library page. Use to update the desk (your identity, current roles, etc.) or to add new content to a shelf. Don't use for things that should go in memory instead.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
]


def _openrouter_chat(api_key: str, model: str, messages: list, tools: Optional[list] = None, max_tokens: int = 2048) -> dict:
    """Call OpenRouter's chat completions API (OpenAI-compatible)."""
    base = os.environ.get("SAGE_LLM_BASE_URL", os.environ.get("OPENROUTER_BASE_URL", "https://api.deepseek.com/v1"))
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.3,
    }
    if tools:
        payload["tools"] = tools
    with httpx.Client(timeout=120) as c:
        r = c.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
        )
        r.raise_for_status()
        return r.json()


def _dispatch_tool(t: Transport, name: str, args: dict) -> str:
    """Run a tool by name. Returns a string result for the LLM."""
    try:
        if name == "library_get_page":
            return t.get("/v1/library/page", params={"path": args["path"]})["content"]
        if name == "library_list_shelf":
            return json.dumps(t.get(f"/v1/library/shelf/{args['shelf']}"))
        if name == "library_write_page":
            return json.dumps(t.post("/v1/library/page", {"path": args["path"], "content": args["content"]}))
        if name == "memory_recall":
            bank = t.get("/v1/whoami") and os.environ.get("SAGE_BANK_ID", "ceaser-core")
            r = t.post("/v1/sage-memory/recall", {"bank_id": bank, "query": args["query"], "limit": args.get("limit", 5)})
            return json.dumps(r)[:4000]  # cap size
        if name == "memory_retain":
            bank = os.environ.get("SAGE_BANK_ID", "ceaser-core")
            r = t.post("/v1/sage-memory/retain", {
                "bank_id": bank, "content": args["content"],
                "source": args.get("source", "chat"), "machine": "sage-client", "signal": "high",
            })
            return json.dumps(r)
        if name == "sandbox_exec":
            r = t.post("/v1/sandbox/exec", {"argv": args["argv"], "timeout_s": args.get("timeout_s", 30)})
            return json.dumps(r)[:4000]
        return json.dumps({"error": f"unknown tool: {name}"})
    except Exception as e:
        return json.dumps({"error": f"{type(e).__name__}: {e}"})


class SageAgent:
    """The real LLM-backed agent loop.

    Replaces the keyword-stub in agent.py for the full agent. Stub remains
    for offline / no-LLM use.
    """

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config or load_config()
        self.transport = Transport(self.config)
        self.memory = MemoryClient(self.transport)
        self.library = LibraryClient(self.transport)
        self.soul = load_or_init_soul(self.config.identity_dir)
        self.api_key = os.environ.get("SAGE_LLM_API_KEY", os.environ.get("OPENROUTER_API_KEY", ""))
        self.model = os.environ.get("SAGE_MODEL", "deepseek-v4-flash")
        if not self.api_key:
            raise RuntimeError("OPENROUTER_API_KEY env var is required for the real agent loop")
        # Load desk names for the system prompt
        self._desk_names = self.library.desk()

    def _build_system(self, recalled: list[dict]) -> str:
        desk_index = "\n".join(f"  - {n}" for n in self._desk_names)
        rec_text = ""
        if recalled:
            for r in recalled[:5]:
                content = r.get("content", r.get("text", ""))
                if isinstance(content, str):
                    rec_text += f"\n- {content[:200]}"
        return SYSTEM_PROMPT_TEMPLATE.format(desk_index=desk_index, recalled=rec_text or "(no recall results)")

    def _initial_recall(self, user_msg: str) -> list[dict]:
        """Run a first-pass recall to seed the context."""
        try:
            r = self.memory.recall(self.config.bank_id, user_msg, limit=5)
            return r.get("results", {}).get("results", []) or []
        except Exception:
            return []

    def ask(self, user_msg: str, max_steps: int = 8) -> str:
        """Run the full agent loop. Returns the final assistant message."""
        recalled = self._initial_recall(user_msg)
        messages = [
            {"role": "system", "content": self._build_system(recalled)},
            {"role": "user", "content": user_msg},
        ]
        for step in range(max_steps):
            try:
                resp = _openrouter_chat(self.api_key, self.model, messages, tools=TOOL_SCHEMA, max_tokens=2048)
            except httpx.HTTPStatusError as e:
                return f"(LLM error: {e.response.status_code} {e.response.text[:200]})"
            except Exception as e:
                return f"(LLM call failed: {type(e).__name__}: {e})"
            choice = resp.get("choices", [{}])[0]
            msg = choice.get("message", {})
            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                # Final answer
                return msg.get("content", "(empty response)")
            # Dispatch tools, append results, continue
            messages.append({
                "role": "assistant",
                "content": msg.get("content", "") or "",
                "tool_calls": tool_calls,
            })
            for tc in tool_calls:
                fn = tc.get("function", {})
                name = fn.get("name", "")
                try:
                    args = json.loads(fn.get("arguments", "{}"))
                except json.JSONDecodeError:
                    args = {}
                result = _dispatch_tool(self.transport, name, args)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id", ""),
                    "content": result,
                })
        return "(reached max_steps without final answer)"

    def close(self) -> None:
        self.transport.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
