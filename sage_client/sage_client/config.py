"""Configuration loaded from env vars or .env file."""
import os
from pathlib import Path


class Config:
    def __init__(self) -> None:
        # Allow either SAGE_API_URL or SAGE_BASE_URL
        self.base_url: str = os.environ.get(
            "SAGE_BASE_URL",
            os.environ.get("SAGE_API_URL", "http://161.97.97.88"),
        ).rstrip("/")
        self.api_key: str = os.environ.get("SAGE_API_KEY", "")
        # Local identity dir for SOUL.md, persona, etc.
        self.identity_dir: Path = Path(
            os.environ.get("SAGE_IDENTITY_DIR", str(Path.home() / ".sage" / "identity"))
        )
        # Trust level: "trusted" (can cache) or "untrusted" (never disk-cache)
        self.trust_level: str = os.environ.get("SAGE_TRUST_LEVEL", "trusted")
        # Default bank for memory
        self.bank_id: str = os.environ.get("SAGE_BANK_ID", "ceaser-core")

    def __repr__(self) -> str:
        return f"Config(base_url={self.base_url!r}, trust={self.trust_level!r}, bank={self.bank_id!r})"


def load_config() -> Config:
    c = Config()
    if not c.api_key:
        raise RuntimeError("SAGE_API_KEY env var is required")
    return c
