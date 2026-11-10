from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def memory_workspace_root() -> Path:
    """Racine projet / workspace MCP (comme le cwd Kilo), pas la toolbox AGENT_LAB_HOME."""
    for key in ("AGENT_LAB_MEMORY_PROJECT_ROOT", "AGENT_LAB_PROJECT_ROOT"):
        raw = os.environ.get(key, "").strip()
        if raw:
            return Path(raw).expanduser().resolve()
    return Path.cwd().resolve()


@lru_cache(maxsize=1)
def _agentlab_cli():
    home = os.environ.get("AGENT_LAB_HOME", "").strip()
    if not home:
        return None
    tools = Path(home).expanduser().resolve() / "tools"
    if not tools.is_dir():
        return None
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    try:
        import agentlab_cli as cli  # noqa: WPS433

        return cli
    except Exception:
        return None


def project_root_for_affairs() -> Path | None:
    """Dossier contenant `.agent-lab`, remonté depuis le workspace."""
    cli = _agentlab_cli()
    if cli is None:
        return None
    return cli.find_project(memory_workspace_root())


@lru_cache(maxsize=1)
def in_affair_context() -> bool:
    """Vrai si le workspace est une affaire ou sous un projet agent-lab."""
    cli = _agentlab_cli()
    if cli is None:
        return False
    root = memory_workspace_root()
    # Contexte affaire = dossier d'affaire (sources/extracts/output/analysis),
    # pas le simple ancêtre `.agent-lab` (celui-ci sert au registre des noms).
    if cli.is_case(root):
        return True
    return cli.find_case(root) is not None


def reset_workspace_cache_for_tests() -> None:
    memory_workspace_root.cache_clear()
    _agentlab_cli.cache_clear()
    in_affair_context.cache_clear()
