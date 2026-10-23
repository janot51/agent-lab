"""Variables d'environnement : processus d'abord, puis $AGENT_LAB_HOME/.env."""
from __future__ import annotations

import os
from pathlib import Path


def home_dir() -> Path:
    return Path(os.environ.get("AGENT_LAB_HOME") or Path(__file__).resolve().parent.parent)


def env_value(name: str, fallback: str = "") -> str:
    value = os.environ.get(name, "").strip()
    if value:
        return value
    dotenv = home_dir() / ".env"
    if dotenv.is_file():
        for line in dotenv.read_text(encoding="utf-8-sig").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith(name + "="):
                found = stripped.split("=", 1)[1].strip().strip('"').strip("'")
                if found:
                    return found
    return fallback
