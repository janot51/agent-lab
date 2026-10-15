"""Façade tools/ : affaire, copie, extract en sous-processus, journal."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
import sys

sys.path.insert(0, str(TOOLS))

import agentlab_cli as cli  # noqa: E402


def make_case(tmp_path: Path) -> Path:
    for name in cli.CASE_DIRS:
        (tmp_path / name).mkdir(parents=True, exist_ok=True)
    return tmp_path


def test_find_case_walks_up(tmp_path: Path):
    case = make_case(tmp_path / "affaire")
    nested = case / "sources" / "lot"
    nested.mkdir(parents=True)
    assert cli.find_case(nested) == case.resolve()


def test_add_builds_extract_command(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path)
    outside = tmp_path / "piece.pdf"
    outside.write_bytes(b"%PDF-1.4 unique payload for extract test")

    calls: list[tuple[list[str], str]] = []

    class FakeProc:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def fake_runner(args, cwd):
        calls.append((args, cwd))
        return FakeProc()

    code, _ = cli.add([outside], case=case, runner=fake_runner)
    assert code == 0
    assert (case / "sources" / "piece.pdf").is_file()
    assert calls
    args, cwd = calls[0]
    assert cwd == str(case)
    assert "extract.py" in args[1]
    assert args[2:6] == ["--file", "sources/piece.pdf", "--in", "sources"]


def test_duplicate_sha_skips_copy(tmp_path: Path):
    case = make_case(tmp_path)
    payload = b"same bytes"
    (case / "sources" / "a.pdf").write_bytes(payload)
    incoming = tmp_path / "b.pdf"
    incoming.write_bytes(payload)
    code, message = cli.add([incoming], case=case)
    assert code == 0
    assert "doublon" in message
    assert not (case / "sources" / "b.pdf").exists()


def test_name_collision_refused(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "sources" / "doc.pdf").write_bytes(b"one")
    other = tmp_path / "doc.pdf"
    other.write_bytes(b"two")
    code, message = cli.add([other], case=case)
    assert code == 5
    assert "refuse" in message


def test_notify_uses_env_not_interpolation(monkeypatch):
    import subprocess

    import agentlab_add as add_mod

    evil = 'piece"$(whoami)'
    captured: list[tuple[list[str], dict]] = []

    def fake_run(cmd, **kwargs):
        captured.append((list(cmd), kwargs.get("env") or {}))
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(add_mod.os, "name", "nt")
    add_mod.notify_windows(f"statut {evil}")
    assert captured
    joined = " ".join(captured[0][0])
    assert evil not in joined
    assert captured[0][1].get("AGENTLAB_MSG", "").endswith(evil) or evil in captured[0][1].get(
        "AGENTLAB_MSG", ""
    )


def test_log_under_localappdata(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path)
    log_root = tmp_path / "appdata"
    monkeypatch.setenv("LOCALAPPDATA", str(log_root))
    cli.append_log(case, "f.pdf", "ok", 0)
    log_path = log_root / "agent-lab" / "logs" / "agentlab.log"
    assert log_path.is_file()
    text = log_path.read_text(encoding="utf-8")
    assert "f.pdf" in text and "ok" in text
