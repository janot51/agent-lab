#!/usr/bin/env python3
"""Lance Kilo en discussion dans le dossier d'affaire (`kilo -c`)."""
from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agentlab_cli import find_case  # noqa: E402

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "config"))
import detect_kilo  # noqa: E402

MCP_SERVER = detect_kilo.MCP_SERVER


def kilo_config_path() -> Path:
    return Path.home() / ".config" / "kilo" / "kilo.jsonc"


def config_has_lab_mcp() -> bool:
    path = kilo_config_path()
    if not path.is_file():
        return False
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return False
    if f'"{MCP_SERVER}"' not in text and MCP_SERVER not in text:
        return False
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return MCP_SERVER in text and '"mcp"' in text
    mcp = data.get("mcp") or {}
    server = mcp.get(MCP_SERVER) or {}
    return bool(server.get("enabled", True))


def find_kilo_exe() -> Path | None:
    override = os.environ.get("KILO_EXE", "").strip()
    if override:
        path = Path(override)
        if path.is_file():
            return path
    profile = os.environ.get("USERPROFILE") or str(Path.home())
    pattern = (
        Path(profile)
        / ".vscode"
        / "extensions"
        / "kilocode.kilo-code-*-win32-x64"
        / "bin"
        / "kilo.exe"
    )
    matches = sorted(glob.glob(str(pattern)), reverse=True)
    for match in matches:
        candidate = Path(match)
        if candidate.is_file():
            return candidate
    return None


def main(argv: list[str] | None = None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    start = Path(args[0]) if args else Path.cwd()
    case = find_case(start)
    if case is None:
        print(
            "Aucune affaire trouvée. Placez-vous dans un dossier qui contient "
            "sources/, extracts/, output/ et analysis/.",
            file=sys.stderr,
        )
        return 3
    if not config_has_lab_mcp():
        print(
            f"Le MCP {MCP_SERVER} n'est pas dans ~/.config/kilo/kilo.jsonc.\n"
            "Lancez .\\install.ps1 -ApplyConfig (detect_kilo --apply), "
            "puis fermez et rouvrez Kilo.",
            file=sys.stderr,
        )
        return 4
    kilo = find_kilo_exe()
    if kilo is None:
        print(
            "kilo.exe introuvable. Définissez KILO_EXE ou installez l'extension "
            "kilocode.kilo-code dans VS Code.",
            file=sys.stderr,
        )
        return 5
    proc = subprocess.run([str(kilo), "-c"], cwd=str(case))
    return int(proc.returncode or 0)


if __name__ == "__main__":
    raise SystemExit(main())
