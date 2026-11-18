"""Variables d'environnement : processus d'abord, puis $AGENT_LAB_HOME/.env."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

_DLL_HANDLES: list[Any] = []
_DLL_PREPARED = False


def home_dir() -> Path:
    return Path(os.environ.get("AGENT_LAB_HOME") or Path(__file__).resolve().parent.parent)


def native_dll_dirs() -> list[Path]:
    """Repertoires Windows des DLL du venv (onnxruntime, Anaconda Library/bin).

    VS Code / Kilo / Cursor (Electron) mettent leurs propres binaires en tete
    de PATH. onnxruntime charge alors une DLL etrangere : « DLL load failed ».
    """
    dirs: list[Path] = []
    seen: set[str] = set()

    def add(path: Path) -> None:
        try:
            resolved = path.resolve()
        except OSError:
            return
        if not resolved.is_dir():
            return
        key = str(resolved).casefold()
        if key in seen:
            return
        seen.add(key)
        dirs.append(resolved)

    prefixes = [Path(sys.prefix)]
    base = Path(getattr(sys, "base_prefix", sys.prefix) or sys.prefix)
    if base != prefixes[0]:
        prefixes.append(base)
    for root in prefixes:
        add(root / "Library" / "bin")
        add(root / "DLLs")
        add(root / "Library" / "mingw-w64" / "bin")
        add(root / "Scripts")
        add(root / "Lib" / "site-packages" / "onnxruntime" / "capi")
    return dirs


def prepare_native_dll_search(env: dict[str, str] | None = None) -> dict[str, str]:
    """Place les DLL du venv avant celles de l'IDE. Sans effet hors Windows.

    Python 3.8+ ignore PATH pour les dependances d'un .pyd : il faut aussi
    os.add_dll_directory dans CE processus. PATH reste utile au worker.
    `env` fourni : on ne touche qu'a ce dict (sous-processus).
    """
    global _DLL_PREPARED
    target = os.environ if env is None else env
    dirs = native_dll_dirs() if os.name == "nt" else []
    if dirs:
        prefix = os.pathsep.join(str(path) for path in dirs)
        current = target.get("PATH", "")
        if not current:
            target["PATH"] = prefix
        elif not current.casefold().startswith(prefix.casefold()):
            target["PATH"] = prefix + os.pathsep + current
        if any((path / "Library" / "bin").is_dir() for path in (
            Path(sys.prefix),
            Path(getattr(sys, "base_prefix", sys.prefix) or sys.prefix),
        )):
            target.setdefault("CONDA_DLL_SEARCH_MODIFICATION_ENABLE", "1")
    if env is None and os.name == "nt" and not _DLL_PREPARED:
        adder = getattr(os, "add_dll_directory", None)
        if adder is not None:
            for path in dirs:
                try:
                    _DLL_HANDLES.append(adder(str(path)))
                except OSError:
                    pass
        _DLL_PREPARED = True
    return target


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
