"""Secret resolution. Phase 1: env vars + file. Phase 2: Vault, AWS SM, GCP SM, Azure KV."""

from __future__ import annotations

import os
from pathlib import Path


class SecretNotFound(RuntimeError):
    pass


def from_env(name: str) -> str:
    value = os.environ.get(name)
    if value is None or value == "":
        raise SecretNotFound(f"env var not set: {name}")
    return value


def from_file(path: str | Path) -> str:
    p = Path(path)
    if not p.exists():
        raise SecretNotFound(f"secret file missing: {p}")
    return p.read_text(encoding="utf-8").strip()
