"""Minimal agent loop stub. Reads the desk, takes a prompt, returns a response.
This is the SHELL of the agent loop - Phase 6+ will replace the LLM call.
For now, the stub demonstrates the round-trip: load desk, ask a question,
return relevant desk content. The actual LLM integration is Phase 6.
"""
from .config import load_config
from .transport import Transport
from .memory import MemoryClient
from .library import LibraryClient
from .identity import load_or_init_soul


class Sage:
    def __init__(self, config=None) -> None:
        self.config = config or load_config()
        self.transport = Transport(self.config)
        self.memory = MemoryClient(self.transport)
        self.library = LibraryClient(self.transport)
        self.soul = load_or_init_soul(self.config.identity_dir)

    def load_desk(self) -> dict:
        """Read all desk pages and return as {name: content}."""
        pages = self.library.desk()
        return {name: self.library.get_page(f"desk/{name}") for name in pages}

    def whoami(self) -> dict:
        return self.transport.get("/v1/whoami")

    def recall(self, query: str, bank_id=None) -> dict:
        return self.memory.recall(bank_id or self.config.bank_id, query)

    def ask(self, question: str) -> str:
        """Stub: pull relevant desk page by keyword match.
        The real LLM-backed loop is Phase 6.
        """
        desk = self.load_desk()
        scored = []
        q = question.lower()
        for name, content in desk.items():
            score = sum(1 for w in q.split() if len(w) > 3 and w in content.lower())
            scored.append((score, name, content))
        scored.sort(key=lambda x: -x[0])
        if not scored or scored[0][0] == 0:
            return f"Question: {question}\n\nI don't have that in my desk yet. Try a direct question about identity, roles, voice, projects, goals, or hosting."
        top_score, top_name, top_content = scored[0]
        return f"Question: {question}\n\nBest match: desk/{top_name} (relevance: {top_score})\n\n{top_content[:1500]}"

    def close(self) -> None:
        self.transport.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
