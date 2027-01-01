"""HTTP transport with same-origin key authentication."""
from typing import Any
from urllib.parse import urlsplit
import httpx
from .config import Config, validate_endpoint


class Transport:
    """Thin httpx wrapper. Never send the Sage key to another origin."""

    def __init__(self, config: Config, timeout: float = 30.0, *, profile: str | None = None,
                 http_transport=None) -> None:
        self.config = config
        headers = {"X-Sage-Key": config.api_key}
        if profile:
            headers["X-Sage-Profile"] = profile
        self._client = httpx.Client(
            base_url=validate_endpoint(config.base_url, "SAGE_BASE_URL"), timeout=timeout,
            headers=headers, follow_redirects=False, trust_env=False, transport=http_transport,
        )

    @staticmethod
    def _path(path: str) -> str:
        parsed = urlsplit(path)
        if parsed.scheme or parsed.netloc or not path.startswith("/") or path.startswith("//") or "\\" in path:
            raise ValueError("Use a relative Sage API route beginning with a single slash")
        return path

    def get(self, path: str, params: dict | None = None) -> Any:
        r = self._client.get(self._path(path), params=params)
        r.raise_for_status()
        return r.json() if r.content else None

    def post(self, path: str, json: dict | None = None) -> Any:
        r = self._client.post(self._path(path), json=json if json is not None else {})
        r.raise_for_status()
        return r.json() if r.content else None

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "Transport":
        return self

    def __exit__(self, *args) -> None:
        self.close()
