#!/usr/bin/env python3
"""Lance scripts/open_source.py sur une citation passée en argument."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
SCRIPT = HOME / "scripts" / "open_source.py"


def main() -> int:
    cite = " ".join(sys.argv[1:]).strip()
    if not cite:
        print("Passer une citation [extracts/….md#page:N] ou sources/….pdf#page:N", file=sys.stderr)
        return 2
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--cite", cite, "--root", "."],
        cwd=str(Path.cwd()),
    )
    return int(proc.returncode or 0)


if __name__ == "__main__":
    raise SystemExit(main())
