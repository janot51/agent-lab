from __future__ import annotations

import os
import re
import sys
from functools import lru_cache
from pathlib import Path

_NAME_SPLIT = re.compile(r"[,;\n]+")


def _names_from_env() -> set[str]:
    names: set[str] = set()
    raw = os.environ.get("AGENT_LAB_MEMORY_AFFAIR_NAMES", "")
    for part in _NAME_SPLIT.split(raw):
        token = part.strip()
        if token:
            names.add(token)
    path = os.environ.get("AGENT_LAB_MEMORY_AFFAIR_NAMES_FILE", "").strip()
    if path:
        p = Path(path).expanduser()
        if p.is_file():
            for line in p.read_text(encoding="utf-8").splitlines():
                token = line.strip()
                if token and not token.startswith("#"):
                    names.add(token)
    return names


def _names_from_project() -> set[str]:
    home = os.environ.get("AGENT_LAB_HOME", "").strip()
    if not home:
        return set()
    repo = Path(home).expanduser().resolve()
    tools = repo / "tools"
    if not tools.is_dir():
        return set()
    inserted = False
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
        inserted = True
    try:
        import agentlab_cli as cli  # noqa: WPS433

        project = cli.find_project(repo)
        if project is None:
            return set()
        return {p.name for p in cli.list_cases(project)}
    except Exception:
        return set()
    finally:
        if inserted:
            try:
                sys.path.remove(str(tools))
            except ValueError:
                pass


@lru_cache(maxsize=1)
def known_affair_name_tokens() -> frozenset[str]:
    """Noms d'affaires configurables : env, fichier, parcours projet `.agent-lab`."""
    merged = _names_from_env() | _names_from_project()
    return frozenset(merged)
