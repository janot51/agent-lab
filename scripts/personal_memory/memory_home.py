from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from scripts.personal_memory.constants import MEMORY_FILENAME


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


_DECLARE_PHRASE = re.compile(
    r"^(je\s|j'|j’aime|j'aime|j'aimerais|j’aimerais|je\s+veux|je\s+préfère|je\s+prefere)",
    re.IGNORECASE,
)


def looks_like_declare_phrase(spec: str) -> bool:
    """Heuristique : l'utilisateur a passé la phrase à déclarer à la place du profil."""
    s = spec.strip()
    if not s or "/" in s or "\\" in s:
        return False
    if len(s) > 1 and s[1] == ":":
        return False
    if _DECLARE_PHRASE.search(s):
        return True
    return " " in s and s.count(" ") >= 2


def resolve_cli_profile_root(spec: str) -> Path:
    """Chemin absolu du profil : chemin explicite ou profile_id sous AGENT_LAB_MEMORY_HOME."""
    text = spec.strip()
    if not text:
        raise ValueError("racine profil vide")
    if looks_like_declare_phrase(text):
        raise ValueError(
            "l'argument ressemble à une phrase à déclarer, pas à une racine de profil. "
            "Ex. : python scripts/personal_memory_control.py declare person-demo-vivian "
            "— la phrase se tape ensuite au clavier."
        )
    has_path_sep = "/" in text or "\\" in text
    is_abs = Path(text).is_absolute() or (len(text) >= 2 and text[1] == ":")
    if has_path_sep or is_abs:
        return Path(text).expanduser().resolve()
    home = resolve_memory_home()
    by_id = home / text
    if by_id.is_dir() or (by_id / MEMORY_FILENAME).is_file():
        return by_id.resolve()
    if " " not in text:
        return profile_root_for(text)
    raise ValueError(f"racine profil non reconnue : {text!r}")
