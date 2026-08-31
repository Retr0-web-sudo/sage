"""Memory wrappers — retain/recall/reflect through sage-api."""
from .transport import Transport


class MemoryClient:
    def __init__(self, transport: Transport) -> None:
        self._t = transport

    def retain(self, bank_id: str, content: str, metadata: dict | None = None) -> dict:
        return self._t.post(
            "/v1/memory/retain",
            {"bank_id": bank_id, "content": content, "metadata": metadata},
        )

    def recall(self, bank_id: str, query: str, limit: int = 10) -> dict:
        return self._t.post(
            "/v1/memory/recall",
            {"bank_id": bank_id, "query": query, "limit": limit},
        )

    def reflect(self, bank_id: str, query: str, budget: str = "low") -> dict:
        return self._t.post(
            "/v1/memory/reflect",
            {"bank_id": bank_id, "query": query, "budget": budget},
        )
