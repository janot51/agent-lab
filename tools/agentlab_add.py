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

_BALLOON_PS = """
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$ni = New-Object System.Windows.Forms.NotifyIcon
$ni.Icon = [System.Drawing.SystemIcons]::Information
$ni.Visible = $true
$ni.BalloonTipTitle = $env:AGENTLAB_TITLE
$ni.BalloonTipText = $env:AGENTLAB_MSG
$ni.ShowBalloonTip(5000)
Start-Sleep -Milliseconds 300
$ni.Dispose()
""".strip()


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


def notify_windows(message: str, title: str = "agent-lab") -> None:
    if os.name != "nt":
        return
    env = {**os.environ, "AGENTLAB_MSG": message[:512], "AGENTLAB_TITLE": title[:64]}
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", _BALLOON_PS],
            check=False,
            capture_output=True,
            env=env,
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
        notify_windows(summary)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
