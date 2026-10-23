"""Journal opt-in des durées des appels run_script du MCP."""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent


def _load_mcp_module():
    path = HOME / "mcp" / "agent_lab_doc.py"
    spec = importlib.util.spec_from_file_location("agent_lab_doc", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["agent_lab_doc"] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def mcp_module():
    return _load_mcp_module()


def test_trace_is_off_by_default(mcp_module, tmp_path, monkeypatch):
    monkeypatch.delenv("LAB_TRACE", raising=False)
    lad = tmp_path / "lad"
    monkeypatch.setenv("LOCALAPPDATA", str(lad))
    code, out, err = mcp_module.run_script(
        "check_citations.py", ["--version"], tmp_path
    )
    assert code in (0, 1, 2)
    assert not list(lad.rglob("*"))


def test_trace_writes_one_line_when_enabled(mcp_module, tmp_path, monkeypatch):
    monkeypatch.setenv("LAB_TRACE", "1")
    lad = tmp_path / "lad"
    monkeypatch.setenv("LOCALAPPDATA", str(lad))
    mcp_module.run_script("check_citations.py", ["--version"], tmp_path)
    log = lad / "agent-lab" / "logs" / "mcp-timing.log"
    assert log.is_file()
    text = log.read_text(encoding="utf-8")
    assert "check_citations.py" in text
    assert "code=" in text
    assert "ms=" in text
    assert str(tmp_path) not in text
    assert "--version" not in text
    assert f"case={tmp_path.name}" in text


def test_trace_never_breaks_the_call(mcp_module, tmp_path, monkeypatch):
    monkeypatch.setenv("LAB_TRACE", "1")
    blocker = tmp_path / "not_a_dir"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(blocker))
    a = mcp_module.run_script("check_citations.py", ["--version"], tmp_path)
    monkeypatch.delenv("LAB_TRACE", raising=False)
    b = mcp_module.run_script("check_citations.py", ["--version"], tmp_path)
    assert a == b


def test_trace_rotates(mcp_module, tmp_path, monkeypatch):
    monkeypatch.setenv("LAB_TRACE", "1")
    lad = tmp_path / "lad"
    monkeypatch.setenv("LOCALAPPDATA", str(lad))
    log = lad / "agent-lab" / "logs" / "mcp-timing.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_bytes(b"x" * (1_048_576 + 1))
    mcp_module.run_script("check_citations.py", ["--version"], tmp_path)
    assert (lad / "agent-lab" / "logs" / "mcp-timing.log.1").is_file()
    assert log.is_file()
