from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from scripts.personal_memory.workspace import memory_workspace_root, project_root_for_affairs

_NAME_SPLIT = re.compile(r"[,;\n]+")

_CACHE: frozenset[str] | None = None
_CACHE_KEY: tuple | None = None


def _scan_signature() -> tuple:
    """Change si une affaire est créée ou renommée sous le projet."""
    project = project_root_for_affairs()
    if project is None or not project.is_dir():
        return ()
    try:
        names = tuple(sorted(p.name for p in project.iterdir() if p.is_dir()))
        return (project.stat().st_mtime_ns, names)
    except OSError:
        return ()


def _cache_key() -> tuple:
    fpath, mtime = _file_mtime_for_cache()
    return (
        os.environ.get("AGENT_LAB_MEMORY_AFFAIR_NAMES", ""),
        os.environ.get("AGENT_LAB_MEMORY_AFFAIR_NAMES_FILE", ""),
        os.environ.get("AGENT_LAB_HOME", ""),
        os.environ.get("AGENT_LAB_MEMORY_PROJECT_ROOT", ""),
        os.environ.get("AGENT_LAB_PROJECT_ROOT", ""),
        fpath,
        mtime,
        _scan_signature(),
    )


def _names_from_env() -> set[str]:
    names: set[str] = set()
    raw = os.environ.get("AGENT_LAB_MEMORY_AFFAIR_NAMES", "")
    for part in _NAME_SPLIT.split(raw):
        token = part.strip()
        if token:
            names.add(token)
    return names


def _names_from_file() -> set[str]:
    path = os.environ.get("AGENT_LAB_MEMORY_AFFAIR_NAMES_FILE", "").strip()
    if not path:
        return set()
    p = Path(path).expanduser()
    if not p.is_file():
        return set()
    names: set[str] = set()
    for line in p.read_text(encoding="utf-8-sig").splitlines():
        token = line.strip()
        if token and not token.startswith("#"):
            names.add(token)
    return names


def _names_from_project_scan() -> set[str]:
    """Parcours des affaires sous le workspace (pas AGENT_LAB_HOME toolbox)."""
    home = os.environ.get("AGENT_LAB_HOME", "").strip()
    if not home:
        return set()
    tools = Path(home).expanduser().resolve() / "tools"
    if not tools.is_dir():
        return set()
    inserted = False
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
        inserted = True
    try:
        import agentlab_cli as cli  # noqa: WPS433

        project = project_root_for_affairs()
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


def _file_mtime_for_cache() -> tuple[str | None, float | None]:
    path = os.environ.get("AGENT_LAB_MEMORY_AFFAIR_NAMES_FILE", "").strip()
    if not path:
        return None, None
    p = Path(path).expanduser()
    if not p.is_file():
        return str(p), None
    return str(p.resolve()), p.stat().st_mtime


@dataclass(frozen=True)
class AffairNamesDiagnostic:
    names: frozenset[str]
    project_root: str | None
    workspace_root: str
    from_env: int
    from_file: int
    from_scan: int
    warning: str | None

    def as_dict(self) -> dict:
        # Pas de chemins absolus : le statut MCP ne doit pas les exposer.
        return {
            "affair_names_count": len(self.names),
            "affair_names_project_found": self.project_root is not None,
            "affair_names_sources": {
                "env": self.from_env,
                "file": self.from_file,
                "project_scan": self.from_scan,
            },
            "affair_names_warning": self.warning,
        }


def affair_names_diagnostic() -> AffairNamesDiagnostic:
    env_n = _names_from_env()
    file_n = _names_from_file()
    scan_n = _names_from_project_scan()
    merged = frozenset(env_n | file_n | scan_n)
    project = project_root_for_affairs()
    warning = None
    if not merged:
        warning = (
            "PROFILE_WARN_AFFAIR_NAMES_EMPTY: aucun nom d'affaire connu "
            "(renseigner AGENT_LAB_MEMORY_AFFAIR_NAMES, "
            "AGENT_LAB_MEMORY_AFFAIR_NAMES_FILE, ou ouvrir le workspace projet "
            "avec .agent-lab ; AGENT_LAB_HOME seul ne suffit pas)"
        )
    return AffairNamesDiagnostic(
        names=merged,
        project_root=str(project) if project else None,
        workspace_root=str(memory_workspace_root()),
        from_env=len(env_n),
        from_file=len(file_n),
        from_scan=len(scan_n),
        warning=warning,
    )


def known_affair_name_tokens() -> frozenset[str]:
    global _CACHE, _CACHE_KEY
    key = _cache_key()
    if _CACHE is not None and key == _CACHE_KEY:
        return _CACHE
    diag = affair_names_diagnostic()
    _CACHE = diag.names
    _CACHE_KEY = key
    return _CACHE


def clear_affair_names_cache() -> None:
    global _CACHE, _CACHE_KEY
    _CACHE = None
    _CACHE_KEY = None
    from scripts.personal_memory.workspace import reset_workspace_cache_for_tests

    reset_workspace_cache_for_tests()
