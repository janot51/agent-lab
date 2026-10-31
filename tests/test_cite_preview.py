"""Tests de l'extension VS Code cite (logique JS via node --test)."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CITE_DIR = ROOT / "editors" / "vscode-cite"
TEST_JS_FILES = (
    CITE_DIR / "cite-logic.test.js",
    CITE_DIR / "map-logic.test.js",
    CITE_DIR / "diff-logic.test.js",
    CITE_DIR / "git-store.test.js",
    CITE_DIR / "case-ignore.test.js",
)


def _node_available() -> bool:
    return shutil.which("node") is not None


def test_cite_logic_node():
    if not _node_available():
        import pytest

        pytest.skip("node absent — tests cite-logic ignorés")
    for test_js in TEST_JS_FILES:
        if not test_js.is_file():
            raise AssertionError(f"manquant : {test_js}")
    proc = subprocess.run(
        ["node", "--test", *[str(p) for p in TEST_JS_FILES]],
        cwd=str(CITE_DIR),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout)
        sys.stderr.write(proc.stderr)
    assert proc.returncode == 0, proc.stderr or proc.stdout
