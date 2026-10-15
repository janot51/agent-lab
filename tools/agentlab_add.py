#!/usr/bin/env python3
"""Point d'entrée « Envoyer vers » : ajoute des fichiers à l'affaire ouverte."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agentlab_cli import add, find_case  # noqa: E402

HOME = Path(__file__).resolve().parent.parent


def expand_inputs(argv: list[str]) -> list[Path]:
    files: list[Path] = []
    for arg in argv:
        path = Path(arg)
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.is_file():
                    files.append(child)
        elif path.is_file():
            files.append(path)
    return files


def notify_windows(title: str, message: str) -> None:
    if os.name != "nt":
        return
    script = (
        f'Add-Type -AssemblyName System.Windows.Forms; '
        f'[System.Windows.Forms.MessageBox]::Show("{message}", "{title}")'
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            check=False,
            capture_output=True,
        )
    except OSError:
        pass


def main(argv: list[str] | None = None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    files = expand_inputs(args)
    if not files:
        print("Aucun fichier à ajouter.", file=sys.stderr)
        return 2
    case = find_case(files[0])
    if case is None:
        print(
            "Aucune affaire trouvée. Ouvrez le dossier d'une affaire "
            "(sources/, extracts/, output/, analysis/) puis réessayez.",
            file=sys.stderr,
        )
        return 3
    code, message = add(files, case=case)
    print(message)
    if os.name == "nt":
        summary = message.splitlines()[0] if message else str(code)
        notify_windows("agent-lab", summary[:200])
    return code


if __name__ == "__main__":
    raise SystemExit(main())
