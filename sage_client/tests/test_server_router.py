"""Exercise included server routers with the deployment-only imports replaced.

The public checkout omits sage_api.auth/config and other deployment services;
these are isolated tests of the included request/dispatch paths, not an auth or
live server integration test.
"""
import json
import subprocess
import sys
import types
import importlib.util
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2] / "sage_api" / "sage_api" / "routers"


def load_router(name, monkeypatch, tmp_path):
    # Replacement dependencies are not deployed, and cannot read real data.
    auth = types.ModuleType("sage_api.auth")
    auth.require_sage_key = lambda: None
    memory = types.ModuleType("sage_api.routers.sage_memory")
    memory.DEFAULT_BANK = "test-bank"
    memory._call_backend = MagicMock(side_effect=AssertionError("Unexpected memory call"))
    config = types.ModuleType("sage_api.config")
    config.settings = types.SimpleNamespace(library_path=str(tmp_path))
    for key, value in {"sage_api.auth": auth, "sage_api.routers.sage_memory": memory,
                       "sage_api.config": config}.items():
        monkeypatch.setitem(sys.modules, key, value)
    monkeypatch.setenv("SAGE_LLM_BASE_URL", "http://127.0.0.1:9999/v1")
    monkeypatch.setenv("SAGE_LLM_API_KEY", "synthetic-key")
    spec = importlib.util.spec_from_file_location(f"test_{name}_router", ROOT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def model_calls(*messages):
    responses = []
    for message in messages:
        response = MagicMock()
        response.json.return_value = {"choices": [{"message": message}]}
        responses.append(response)
    client = MagicMock()
    client.__enter__.return_value = client
    client.post.side_effect = responses
    return client


def test_rest_ask_defaults_to_question_only(monkeypatch, tmp_path):
    router = load_router("agent", monkeypatch, tmp_path)
    client = model_calls({"tool_calls": [{"id": "one", "function": {"name": "sandbox_exec", "arguments": "{}"}}]},
                         {"content": "safe answer"})
    monkeypatch.setattr(router, "httpx", types.SimpleNamespace(Client=lambda **kw: client, HTTPStatusError=httpx.HTTPStatusError))
    router._library_get = MagicMock(side_effect=AssertionError("Unexpected library read"))
    app = fastapi.FastAPI()
    app.include_router(router.router)
    with TestClient(app) as api:
        result = api.post("/v1/agent/ask", json={"question": "hello"})
    assert result.status_code == 200
    assert result.json() == {"answer": "safe answer", "steps_used": 2, "tools_used": []}
    assert all("tools" not in call.kwargs["json"] for call in client.post.call_args_list)
    assert "Tool unavailable" in client.post.call_args_list[-1].kwargs["json"]["messages"][-1]["content"]
    router._library_get.assert_not_called()
    router._call_backend.assert_not_called()


def test_server_context_whitelist_and_policy(monkeypatch, tmp_path):
    router = load_router("agent", monkeypatch, tmp_path)
    router._library_get = MagicMock(return_value={"content": "synthetic passage"})
    for name in ["sandbox_exec", "library_write_page", "memory_retain", "mail_send", "unknown"]:
        assert "error" in json.loads(router._dispatch(name, {}, with_context=True))
    router._library_get.assert_not_called()
    router._call_backend.assert_not_called()
    assert router._dispatch("library_get_page", {"path": "shelves/Work/Memo — 1.md"}, with_context=True) == "synthetic passage"
    router._library_get.assert_called_once_with("/v1/library/page", {"path": "shelves/Work/Memo — 1.md"})


def test_server_requires_secure_provider(monkeypatch, tmp_path):
    router = load_router("agent", monkeypatch, tmp_path)
    router.LLM_BASE_URL = "http://outside.invalid"
    app = fastapi.FastAPI()
    app.include_router(router.router)
    with TestClient(app) as api:
        assert api.post("/v1/agent/ask", json={"question": "hello"}).status_code == 503
        assert api.get("/v1/agent/health").json()["configured"] is False
    router._call_backend.assert_not_called()


def test_library_path_reads_unicode_and_rejects_secret_or_symlinks(monkeypatch, tmp_path):
    library = load_router("library", monkeypatch, tmp_path)
    path = tmp_path / "shelves" / "Work" / "Meeting — notes.md"
    path.parent.mkdir(parents=True)
    path.write_text("synthetic passage")
    assert library.get_page("shelves/Work/Meeting — notes.md")["content"] == "synthetic passage"
    desk = tmp_path / "desk"
    desk.mkdir()
    private = tmp_path / "private.md"
    private.write_text("fictional private data")
    (desk / "linked.md").symlink_to(private)
    for forbidden in ("desk/../private.md", ".git/config.md", "private.md", "desk/linked.md", "/private.md"):
        with pytest.raises(fastapi.HTTPException) as error:
            library.get_page(forbidden)
        assert error.value.status_code == 400


def test_library_commit_does_not_consume_unrelated_staged_changes(monkeypatch, tmp_path):
    library = load_router("library", monkeypatch, tmp_path)
    def git(*args):
        return subprocess.run(["git", "-C", str(tmp_path), *args], capture_output=True, text=True, check=True).stdout
    git("init"); git("config", "user.email", "fixture@example.test"); git("config", "user.name", "Fixture")
    desk = tmp_path / "desk"; desk.mkdir()
    a = desk / "a.md"; b = desk / "b.md"
    a.write_text("first"); b.write_text("first")
    git("add", "desk"); git("commit", "-m", "baseline")
    b.write_text("unrelated edit"); git("add", "desk/b.md")
    result = library.write_page(library.WritePageRequest(path="desk/a.md", content="approved edit"))
    assert result["commit"]
    assert git("show", "--pretty=format:", "--name-only", "HEAD").strip() == "desk/a.md"
    assert git("diff", "--cached", "--name-only").strip() == "desk/b.md"
