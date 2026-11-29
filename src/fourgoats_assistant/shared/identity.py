"""Deterministic SHA-256 identity encoding for ordered, domain-tagged JSON inputs."""

import hashlib
import json


def deterministic_identity(parts: list[object]) -> str:
    # Domain-tagged, ordered JSON arrays avoid ambiguous delimiter concatenation.
    encoded = json.dumps(parts, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()
