import base64
import json
import os
import subprocess
import sys
from unittest.mock import MagicMock, patch

import httpx
import pytest

from sage_client.config import Config, validate_endpoint, load_config
from sage_client.miner import mine_path
from sage_client.real_agent import SageAgent, _dispatch_tool, TOOL_SCHEMA
from sage_client.transport import Transport


@pytest.fixture(autouse=True)
def isolated_config(monkeypatch, tmp_path):
    monkeypatch.setenv("SAGE_API_KEY", "fake-sage-key")
    monkeypatch.setenv("SAGE_LLM_API_KEY", "fake-llm-key")
    monkeypatch.setenv("SAGE_LLM_BASE_URL", "http://127.0.0.1:9999/v1")
    monkeypatch.setenv("SAGE_BASE_URL", "http://127.0.0.1:8765")
    monkeypatch.setenv("SAGE_BANK_ID", "test-bank")
    monkeypatch.setenv("SAGE_IDENTITY_DIR", str(tmp_path / "identity"))
    monkeypatch.setenv("SAGE_TRUST_LEVEL", "trusted")


def test_remote_plaintext_rejected_and_local_allowed():
    for endpoint in ("http://example.com", "https://user:secret@example.com", "https://example.com/?key=secret", "https://example.com:invalid"):
        with pytest.raises(ValueError):
            validate_endpoint(endpoint, "TEST")
    assert validate_endpoint("https://example.com/", "TEST") == "https://example.com"
    assert validate_endpoint("http://[::1]:8000", "TEST") == "http://[::1]:8000"


def test_transport_keeps_key_in_origin_and_never_follows_redirect():
    requested = []
    def handler(request):
        requested.append(request)
        return httpx.Response(302, headers={"location": "http://other.test"})
    with Transport(load_config(), profile="research", http_transport=httpx.MockTransport(handler)) as transport:
        for path in ("https://other.test/", "//other.test/", "/\\other.test/"):
            with pytest.raises(ValueError):
                transport.get(path)
        assert not requested
        with pytest.raises(httpx.HTTPStatusError):
            transport.get("/health")
    assert len(requested) == 1
    assert requested[0].url.host == "127.0.0.1"
    assert requested[0].headers["X-Sage-Key"] == "fake-sage-key"
    assert requested[0].headers["X-Sage-Profile"] == "research"


def _answer(content="ok"):
    return {"choices": [{"message": {"content": content}}]}


def _tool(name, args):
    return {"choices": [{"message": {"tool_calls": [{"id": "one", "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}]}}]}


def test_no_context_by_default_even_if_provider_requests_it(monkeypatch):
    monkeypatch.delenv("SAGE_API_KEY")
    with SageAgent() as agent:
        agent.transport.get = MagicMock(side_effect=AssertionError("Must not fetch"))
        agent.transport.post = MagicMock(side_effect=AssertionError("Must not post"))
        def llm(key, model, messages, tools):
            assert tools is None
            assert "Retrieved data" not in str(messages)
            if len(messages) == 2:
                return _tool("library_get_page", {"path": "desk/private.md"})
            assert "Tool unavailable" in messages[-1]["content"]
            return _answer()
        with patch("sage_client.real_agent._openrouter_chat", side_effect=llm):
            assert agent.ask("Hello") == "ok"
        agent.transport.get.assert_not_called()
        agent.transport.post.assert_not_called()


def test_readonly_schema_and_dispatch_when_context_enabled():
    assert {x["function"]["name"] for x in TOOL_SCHEMA} == {"library_get_page", "library_list_shelf", "memory_recall"}
    with SageAgent(with_context=True) as agent:
        agent.transport.get = MagicMock(return_value={"pages": ["identity.md"], "content": "fictional example"})
        agent.transport.post = MagicMock(return_value={"results": {"results": [{"text": "fictional memory"}]}})
        seq = [_tool("sandbox_exec", {"argv": ["echo", "blocked"]}),
               _tool("library_write_page", {"path": "desk/identity.md", "content": "blocked"}),
               _tool("memory_retain", {"content": "blocked"}),
               _tool("library_get_page", {"path": "desk/identity.md"}), _answer()]
        with patch("sage_client.real_agent._openrouter_chat", side_effect=seq) as model:
            assert agent.ask("What is in the desk?") == "ok"
        agent.transport.post.assert_called_once_with("/v1/sage-memory/recall", {"bank_id": "test-bank", "query": "What is in the desk?", "limit": 5})
        assert agent.transport.get.call_count == 2
        last_messages = model.call_args.args[2]
        assert "fictional example" in str(last_messages)
        assert sum("Tool unavailable" in m.get("content", "") for m in last_messages) == 3


def test_agent_validates_paths_and_bank():
    transport = MagicMock(config=Config())
    for path in ("desk/../secret.md", "archive/private.md", "https://other.test/key.md", "shelves//bad.md", "desk/.env.md"):
        assert "error" in json.loads(_dispatch_tool(transport, "library_get_page", {"path": path}, with_context=True))
    transport.get.assert_not_called()
    assert "error" in json.loads(_dispatch_tool(transport, "memory_recall", {"query": "q", "limit": 1000}, with_context=True))
    transport.post.assert_not_called()
    transport.post.return_value = {"results": []}
    _dispatch_tool(transport, "memory_recall", {"query": "q", "bank_id": "evil", "limit": 5}, with_context=True)
    transport.post.assert_called_once_with("/v1/sage-memory/recall", {"bank_id": "test-bank", "query": "q", "limit": 5})


def test_no_provider_body_or_exception_echo_and_bounded_steps():
    with SageAgent() as agent:
        with patch("sage_client.real_agent._openrouter_chat", side_effect=RuntimeError("secret-token")):
            assert "secret-token" not in agent.ask("hello")
        with patch("sage_client.real_agent._openrouter_chat", return_value={"choices": []}):
            assert "invalid response" in agent.ask("hello")
        with pytest.raises(ValueError):
            agent.ask("hello", max_steps=0)
        with patch("sage_client.real_agent._openrouter_chat", return_value=_tool("sandbox_exec", {})):
            assert "max_steps" in agent.ask("hello", max_steps=2)


def test_explicit_provider_required(monkeypatch):
    monkeypatch.delenv("SAGE_LLM_BASE_URL")
    monkeypatch.delenv("OPENROUTER_BASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="Set SAGE_LLM_BASE_URL"):
        SageAgent()


def test_dry_run_entry_point_without_credentials(tmp_path):
    chapter = tmp_path / "note.md"
    chapter.write_text("# An authorised synthetic note\n")
    env = os.environ.copy()
    env.pop("SAGE_API_KEY")
    env["SAGE_BASE_URL"] = "http://not-a-real-host"
    result = subprocess.run([sys.executable, "-m", "sage_client.cli", "mine", str(chapter), "--dry"],
                            env=env, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    assert "[dry]" in result.stdout


def test_miner_uses_real_transport_interface_and_confirms_queue(tmp_path):
    file = tmp_path / "note.md"
    file.write_text("# Synthetic note\n")
    transport = MagicMock()
    transport.__enter__.return_value = transport
    transport.post.side_effect = [{"uploaded": True, "path": "/archive/note.md"}, {"job_id": 42}]
    with patch("sage_client.transport.Transport", return_value=transport):
        assert mine_path(str(file)) == 1
    upload, queue = transport.post.call_args_list
    assert upload.args[0] == "/v1/library/raw/upload"
    assert base64.b64decode(upload.args[1]["content_b64"]) == file.read_bytes()
    assert queue.args[1]["payload"]["bank_id"] == "test-bank"
    transport.__exit__.assert_called_once()


def test_miner_excludes_hidden_and_symlinked_files(tmp_path):
    root = tmp_path / "select"
    root.mkdir()
    (root / "okay.md").write_text("a" * 210)
    (root / ".private.md").write_text("b" * 210)
    outside = tmp_path / "outside.md"
    outside.write_text("c" * 210)
    (root / "link.md").symlink_to(outside)
    with patch("sage_client.transport.Transport", side_effect=AssertionError("dry run connects")):
        assert mine_path(str(root), dry_run=True) == 1
