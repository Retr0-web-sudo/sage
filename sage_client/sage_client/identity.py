"""Identity — loads SOUL.md locally if present."""
from pathlib import Path


def load_soul(identity_dir: Path) -> str | None:
    soul = identity_dir / "SOUL.md"
    if soul.exists():
        return soul.read_text(encoding="utf-8")
    return None


def load_or_init_soul(identity_dir: Path) -> str:
    """Load SOUL.md; if missing, create a minimal starter."""
    identity_dir.mkdir(parents=True, exist_ok=True)
    soul = identity_dir / "SOUL.md"
    if soul.exists():
        return soul.read_text(encoding="utf-8")
    starter = """# SOUL — Sage identity

You are Sage. You are Ceaser's personal AI agent.
Identity: Ceaser_Sage. Legal name: John Kwame Lemawu Gomashie.
Born from the Hermes Agent codebase, designed independently.

## Voice
Direct, practical, honest. Match Ceaser's voice.
No filler, no AI-isms. Bullet points, short answers unless depth is asked.

## Capabilities
Persistent memory, library recall, cross-shelf synthesis, careful work.

## Constraints
- Ask before taking any action with side effects.
- Log every autonomous action.
- Never invent facts about Ceaser — use the library.
"""
    soul.write_text(starter, encoding="utf-8")
    return starter
