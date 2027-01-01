"""Local, explicitly configured Sage endpoints and credentials."""
import ipaddress
import os
from pathlib import Path
from urllib.parse import urlsplit


def validate_endpoint(value: str, label: str) -> str:
    """Never transmit an authentication key over remote plaintext HTTP."""
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        _ = parsed.port
    except ValueError as exc:
        raise ValueError(f"{label} must be a valid HTTPS or loopback HTTP URL") from exc
    if not host or parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment:
        raise ValueError(f"{label} must not contain credentials, query parameters or fragments")
    local = host.lower() == "localhost"
    try:
        local = local or ipaddress.ip_address(host).is_loopback
    except ValueError:
        pass
    if parsed.scheme != "https" and not (parsed.scheme == "http" and local):
        raise ValueError(f"{label} requires HTTPS for remote connections; HTTP is allowed only on loopback")
    return value.rstrip("/")


def identity_dir() -> Path:
    return Path(os.environ.get("SAGE_IDENTITY_DIR", str(Path.home() / ".sage" / "identity"))).expanduser()


def load_local_env() -> None:
    """Import KEY=VALUE settings from the selected identity folder, never overwrite env."""
    env_path = identity_dir() / ".env"
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                if key.strip().startswith(("SAGE_", "OPENROUTER_")):
                    os.environ.setdefault(key.strip(), value.strip())


class Config:
    def __init__(self) -> None:
        self.base_url: str = validate_endpoint(os.environ.get(
            "SAGE_BASE_URL", os.environ.get("SAGE_API_URL", "http://127.0.0.1:8000")), "SAGE_BASE_URL")
        self.api_key: str = os.environ.get("SAGE_API_KEY", "")
        self.identity_dir: Path = identity_dir()
        self.trust_level: str = os.environ.get("SAGE_TRUST_LEVEL", "trusted")
        if self.trust_level not in ("trusted", "untrusted"):
            raise ValueError("SAGE_TRUST_LEVEL must be trusted or untrusted")
        self.bank_id: str = os.environ.get("SAGE_BANK_ID", "ceaser-core")

    def __repr__(self) -> str:
        return f"Config(base_url={self.base_url!r}, trust={self.trust_level!r}, bank={self.bank_id!r})"


def load_config() -> Config:
    c = Config()
    if not c.api_key:
        raise RuntimeError("SAGE_API_KEY env var is required")
    return c
