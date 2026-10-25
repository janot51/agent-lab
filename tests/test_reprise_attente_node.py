"""Lance les cas « En attente » côté Node."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ATTENTE_TEST = ROOT / "config" / "kilo-plugin" / "reprise-attente.test.mjs"


def test_reprise_attente_node():
    if not shutil.which("node"):
        import pytest

        pytest.skip("node absent")
    proc = subprocess.run(
        ["node", "--test", str(ATTENTE_TEST)],
        cwd=str(ATTENTE_TEST.parent),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout)
        sys.stderr.write(proc.stderr)
    assert proc.returncode == 0, proc.stderr or proc.stdout
