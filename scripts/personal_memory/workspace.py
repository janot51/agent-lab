from __future__ import annotations

import os
import sys
from pathlib import Path


def memory_workspace_root() -> Path:
    """Racine projet / workspace MCP (comme le cwd Kilo), pas la toolbox AGENT_LAB_HOME."""
    for key in ("AGENT_LAB_MEMORY_PROJECT_ROOT", "AGENT_LAB_PROJECT_ROOT"):
        raw = os.environ.get(key, "").strip()
        if raw:
            return Path(raw).expanduser().resolve()
    return Path.cwd().resolve()


_CLI = None
_CLI_HOME: str | None = None


def _agentlab_cli():
    global _CLI, _CLI_HOME
    home = os.environ.get("AGENT_LAB_HOME", "").strip()
    if _CLI_HOME == home:
        return _CLI
    if not home:
        _CLI = None
        _CLI_HOME = home
        return None
    tools = Path(home).expanduser().resolve() / "tools"
    if not tools.is_dir():
        _CLI = None
        _CLI_HOME = home
        return None
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    try:
        import agentlab_cli as cli  # noqa: WPS433

        _CLI = cli
        _CLI_HOME = home
        return cli
    except Exception:
        _CLI = None
        _CLI_HOME = home
        return None


def project_root_for_affairs() -> Path | None:
    """Dossier contenant `.agent-lab`, remonté depuis le workspace."""
    cli = _agentlab_cli()
    if cli is None:
        return None
    return cli.find_project(memory_workspace_root())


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


def under_lab_project() -> bool:
    """Vrai si le workspace est sous un dossier qui contient `.agent-lab`."""
    return project_root_for_affairs() is not None


def reset_workspace_cache_for_tests() -> None:
    global _CLI, _CLI_HOME
    _CLI = None
    _CLI_HOME = None
