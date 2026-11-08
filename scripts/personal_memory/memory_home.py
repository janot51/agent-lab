from __future__ import annotations

import os
import sys
from pathlib import Path


def default_memory_home() -> Path:
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if sys.platform == "win32" and local:
        return Path(local) / "AgentLab" / "PersonalMemory"
    return Path.home() / ".local" / "share" / "AgentLab" / "PersonalMemory"


def resolve_memory_home() -> Path:
    raw = os.environ.get("AGENT_LAB_MEMORY_HOME", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return default_memory_home().resolve()


def profile_root_for(profile_id: str) -> Path:
    pid = profile_id.strip()
    if not pid or "/" in pid or "\\" in pid or ".." in pid:
        raise ValueError("profile_id invalide")
    return resolve_memory_home() / pid
