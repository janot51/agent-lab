#!/usr/bin/env python3
"""Démarre scix-mcp. Ajoute les racines Windows au magasin de Node.

Rien sur stdout : le MCP parle en stdio. Le jeton SCIX_API_TOKEN est déjà
dans l'environnement posé par Kilo.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from web_trust import write_windows_roots


def main() -> None:
    try:
        extra = write_windows_roots()
    except OSError:
        extra = None
    if extra is not None:
        os.environ["NODE_EXTRA_CA_CERTS"] = str(extra)
    node = shutil.which("node")
    if not node:
        print("node introuvable", file=sys.stderr)
        raise SystemExit(1)
    index = (
        Path(__file__).resolve().parents[1]
        / "node_modules-web"
        / "node_modules"
        / "scix-mcp"
        / "build"
        / "index.js"
    )
    if not index.is_file():
        print(f"scix introuvable : {index}", file=sys.stderr)
        raise SystemExit(1)
    # os.execv coupe les chemins qui contiennent un espace (Windows).
    # Le processus Python reste vivant : Kilo surveille ce PID.
    proc = subprocess.Popen([node, str(index)])
    raise SystemExit(proc.wait())


if __name__ == "__main__":
    main()
