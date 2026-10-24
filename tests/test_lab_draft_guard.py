"""Tests node pour lab-draft-guard.mjs (garde brouillon long)."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUARD_TEST = ROOT / "config" / "kilo-plugin" / "lab-draft-guard.test.mjs"


def _node_available() -> bool:
    return shutil.which("node") is not None


def test_lab_draft_guard_node():
    if not _node_available():
        import pytest

        pytest.skip("node absent — tests lab-draft-guard ignorés")
    if not GUARD_TEST.is_file():
        raise AssertionError(f"manquant : {GUARD_TEST}")
    proc = subprocess.run(
        ["node", "--test", str(GUARD_TEST)],
        cwd=str(GUARD_TEST.parent),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout)
        sys.stderr.write(proc.stderr)
    assert proc.returncode == 0, proc.stderr or proc.stdout
