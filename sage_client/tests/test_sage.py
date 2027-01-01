"""Tests for sage-client, using mocked transport."""
from unittest.mock import patch, MagicMock
import pytest
from sage_client.config import load_config
from sage_client.transport import Transport
from sage_client.memory import MemoryClient
from sage_client.library import LibraryClient
from sage_client.identity import load_or_init_soul
from sage_client.agent import Sage


@pytest.fixture(autouse=True)
def isolated_config(monkeypatch, tmp_path):
    monkeypatch.setenv("SAGE_API_KEY", "test-key")
    monkeypatch.setenv("SAGE_BASE_URL", "http://127.0.0.1:8765")
    monkeypatch.setenv("SAGE_IDENTITY_DIR", str(tmp_path / "identity"))
    monkeypatch.setenv("SAGE_BANK_ID", "ceaser-core")
    monkeypatch.setenv("SAGE_TRUST_LEVEL", "trusted")


def test_config_load():
    c = load_config()
    assert c.api_key == "test-key"
    assert c.base_url == "http://127.0.0.1:8765"
    assert c.bank_id == "ceaser-core"


def test_transport_adds_key():
    t = Transport(load_config())
    assert t._client.headers["X-Sage-Key"] == "test-key"
    t.close()


def test_memory_retain_calls_api():
    t = MagicMock()
    m = MemoryClient(t)
    m.retain("b1", "hello")
    t.post.assert_called_once_with("/v1/memory/retain", {"bank_id": "b1", "content": "hello", "metadata": None})


def test_memory_recall():
    t = MagicMock()
    m = MemoryClient(t)
    m.recall("b1", "query", limit=5)
    t.post.assert_called_once_with("/v1/memory/recall", {"bank_id": "b1", "query": "query", "limit": 5})


def test_library_get_page():
    t = MagicMock()
    t.get.return_value = {"content": "body"}
    l = LibraryClient(t)
    assert l.get_page("desk/identity.md") == "body"
    t.get.assert_called_once_with("/v1/library/page", params={"path": "desk/identity.md"})


def test_library_shelves():
    t = MagicMock()
    t.get.return_value = {"shelves": ["Work", "People"]}
    l = LibraryClient(t)
    assert l.shelves() == ["Work", "People"]


def test_soul_init():
    soul = load_or_init_soul(load_config().identity_dir)
    assert "Sage" in soul
    assert "Ceaser" in soul
    soul2 = load_or_init_soul(load_config().identity_dir)
    assert soul == soul2


def test_sage_ask_keyword_match():
    s = Sage()
    s.library = MagicMock()
    s.library.desk.return_value = ["identity.md", "voice.md"]
    s.library.get_page = MagicMock(side_effect=lambda p: {
        "desk/identity.md": "Legal name: John Kwame Lemawu Gomashie. Ceaser_Sage handle.",
        "desk/voice.md": "Direct, practical, honest voice rules.",
    }[p])
    answer = s.ask("What is the legal name")
    assert "John Kwame Lemawu Gomashie" in answer
