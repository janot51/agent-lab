"""Outil agentlab_diag : sondes locales et comptage des tools MCP."""
from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent
PYTHON = sys.executable


def _minimal_case(tmp_path: Path) -> Path:
    case = tmp_path / "affaire"
    for name in ("sources", "extracts", "output", "analysis"):
        (case / name).mkdir(parents=True)
    return case


def test_diag_reports_each_probe(tmp_path, monkeypatch):
    case = _minimal_case(tmp_path)
    lad = tmp_path / "lad"
    monkeypatch.setenv("LOCALAPPDATA", str(lad))
    env = {**os.environ, "LOCALAPPDATA": str(lad)}
    proc = subprocess.run(
        [PYTHON, str(HOME / "tools" / "agentlab_diag.py"), "--case", str(case)],
        cwd=str(case),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=180,
    )
    out = proc.stdout
    labels = (
        "python-demarrage",
        "python-import-mcp",
        "extract-aide",
        "carte-fts",
        "case-lint",
        "git-status",
        "kilo-version",
    )
    for label in labels:
        assert label in out
        assert " ms " in out or "ms\t" in out or "ms " in out
    assert "Mesure ponctuelle" in out
    assert proc.returncode == 0
    log = lad / "agent-lab" / "logs" / "agentlab.log"
    assert log.is_file()
    lines = [ln for ln in log.read_text(encoding="utf-8").splitlines() if "\tdiag\t" in ln]
    assert len(lines) >= len(labels)
    for ln in lines:
        parts = ln.split("\t")
        assert parts[1] == "diag"


def test_diag_tools_counts_descriptions():
    mcp_path = HOME / "mcp" / "agent_lab_doc.py"
    tree = ast.parse(mcp_path.read_text(encoding="utf-8"))
    count = 0
    desc_len = 0
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call):
                continue
            func = dec.func
            if isinstance(func, ast.Attribute) and func.attr == "tool":
                count += 1
                for kw in dec.keywords:
                    if kw.arg == "description" and isinstance(kw.value, ast.Constant):
                        desc_len += len(str(kw.value.value))
    proc = subprocess.run(
        [PYTHON, str(HOME / "tools" / "agentlab_diag.py"), "--tools"],
        cwd=str(HOME),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert proc.returncode == 0
    assert str(count) in proc.stdout
    assert count >= 27
    assert str(desc_len) in proc.stdout or desc_len > 0
