"""Tests node du rétablissement de .gitignore d'affaire."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST = ROOT / "config" / "kilo-plugin" / "case-gitignore.test.mjs"


def _node_available() -> bool:
    return shutil.which("node") is not None


def test_case_gitignore_node():
    if not _node_available():
        import pytest

        pytest.skip("node absent — tests case-gitignore ignorés")
    if not TEST.is_file():
        raise AssertionError(f"manquant : {TEST}")
    proc = subprocess.run(
        ["node", "--test", str(TEST)],
        cwd=str(TEST.parent),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout)
        sys.stderr.write(proc.stderr)
    assert proc.returncode == 0, proc.stderr or proc.stdout
