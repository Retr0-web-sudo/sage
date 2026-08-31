"""HTTP transport with key auth."""
import httpx
from typing import Any
from .config import Config


class Transport:
    """Thin httpx wrapper. Adds X-Sage-Key to every request."""

    def __init__(self, config: Config, timeout: float = 30.0) -> None:
        self.config = config
        self._client = httpx.Client(
            base_url=config.base_url,
            timeout=timeout,
            headers={"X-Sage-Key": config.api_key},
        )

    def get(self, path: str, params: dict | None = None) -> Any:
        r = self._client.get(path, params=params)
        r.raise_for_status()
        return r.json() if r.content else None

    def post(self, path: str, json: dict | None = None) -> Any:
        r = self._client.post(path, json=json or {})
        r.raise_for_status()
        return r.json() if r.content else None

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "Transport":
        return self

    def __exit__(self, *args) -> None:
        self.close()
