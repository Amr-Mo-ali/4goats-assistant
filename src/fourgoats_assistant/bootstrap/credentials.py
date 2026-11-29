"""Explicit project-only provider credential loading; no reads at import."""

import os

from fourgoats_assistant.bootstrap.paths import PROJECT_ROOT
from fourgoats_assistant.modules.answering.contracts import InvalidAnswerInput

ROOT = PROJECT_ROOT


def project_groq_key(*, project_env: bool = False) -> str | None:
    """Read only the explicit project variable, or opt-in repository .env, never other projects."""
    key = os.environ.get("FOURGOATS_GROQ_API_KEY")
    if key:
        return key
    if not project_env:
        return None
    values = {}
    path = ROOT / ".env"
    if path.exists():
        if path.stat().st_size > 64_000:
            raise InvalidAnswerInput()
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, separator, value = line.strip().partition("=")
            if separator and name.strip() in ("FOURGOATS_GROQ_API_KEY", "GROQ_API_KEY"):
                values[name.strip()] = value.strip().strip("\"'")
    return values.get("FOURGOATS_GROQ_API_KEY") or values.get("GROQ_API_KEY") or None
