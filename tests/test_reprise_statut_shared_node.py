"""Lance les cas Statut partagés côté Node."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHARED_TEST = ROOT / "config" / "kilo-plugin" / "reprise-statut-shared.test.mjs"


def test_reprise_statut_shared_node():
    if not shutil.which("node"):
        import pytest

        pytest.skip("node absent")
    proc = subprocess.run(
        ["node", "--test", str(SHARED_TEST)],
        cwd=str(SHARED_TEST.parent),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout)
        sys.stderr.write(proc.stderr)
    assert proc.returncode == 0, proc.stderr or proc.stdout
