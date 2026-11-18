"""DLL Anaconda / onnxruntime avant tout import. Copie : .venv/Lib/site-packages/sitecustomize.py

Le venv est cree depuis Anaconda. pip pose onnxruntime, qui a besoin de
Library/bin. Python 3.8+ ne cherche plus PATH pour un .pyd : sans
add_dll_directory au demarrage, Kilo (sans conda active) echoue.
"""
from __future__ import annotations

import sys
from pathlib import Path


def _scripts_dir() -> Path | None:
    here = Path(__file__).resolve()
    for candidate in (here.parent, *here.parents):
        scripts = candidate / "scripts"
        if (scripts / "lab_env.py").is_file():
            return scripts
    return None


_scripts = _scripts_dir()
if _scripts is not None and str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
try:
    from lab_env import prepare_native_dll_search
except ImportError:
    pass
else:
    prepare_native_dll_search()
