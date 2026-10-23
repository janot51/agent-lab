"""Raccourcis clavier : candidats d'affaire et assistant Python."""
from __future__ import annotations

from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
import sys

sys.path.insert(0, str(TOOLS))

import agentlab_cli as cli  # noqa: E402


@pytest.fixture(autouse=True)
def isolate_log(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("AGENTLAB_NO_PAUSE", "1")


def make_case(tmp_path: Path) -> Path:
    for name in cli.CASE_DIRS:
        (tmp_path / name).mkdir(parents=True, exist_ok=True)
    return tmp_path


def test_candidate_cases_priority_order(tmp_path: Path, monkeypatch):
    explicit = make_case(tmp_path / "explicit")
    from_file = make_case(tmp_path / "from-file")
    from_hint = make_case(tmp_path / "from-hint")
    from_env = make_case(tmp_path / "from-env")
    from_log = make_case(tmp_path / "from-log")
    cli.append_log(from_log, "a.pdf", "extrait", 0)
    monkeypatch.setenv("AGENT_LAB_CASE", str(from_env))
    file_in_case = from_file / "sources" / "y.pdf"
    file_in_case.parent.mkdir(parents=True, exist_ok=True)
    file_in_case.write_bytes(b"y")
    ordered = cli.candidate_cases(explicit, [from_hint], [file_in_case], recent_limit=5)
    keys = [p.resolve() for p in ordered]
    assert keys == [
        explicit.resolve(),
        from_file.resolve(),
        from_hint.resolve(),
        from_env.resolve(),
        from_log.resolve(),
    ]


def test_candidate_cases_no_duplicates(tmp_path: Path):
    case = make_case(tmp_path / "unique")
    file_in = case / "sources" / "a.pdf"
    file_in.parent.mkdir(parents=True, exist_ok=True)
    file_in.write_bytes(b"a")
    cli.append_log(case, "a.pdf", "extrait", 0)
    ordered = cli.candidate_cases(case, [case], [file_in], recent_limit=5)
    assert len(ordered) == 1
    assert ordered[0].resolve() == case.resolve()


def test_candidate_cases_ignores_non_case_paths(tmp_path: Path):
    junk = tmp_path / "not-a-case"
    junk.mkdir()
    ordered = cli.candidate_cases(None, [junk], [junk / "file.txt"], recent_limit=5)
    assert ordered == []


def test_candidate_cases_file_outside_case_uses_hint(tmp_path: Path):
    case = make_case(tmp_path / "affaire")
    outside = tmp_path / "downloads" / "doc.pdf"
    outside.parent.mkdir(parents=True)
    outside.write_bytes(b"%PDF")
    ordered = cli.candidate_cases(None, [case], [outside], recent_limit=5)
    assert len(ordered) == 1
    assert ordered[0].resolve() == case.resolve()


def test_candidate_cases_recent_log_is_last_resort(tmp_path: Path):
    case = make_case(tmp_path / "logged")
    cli.trace("ligne de trace sans affaire")
    cli.append_log(case, "z.pdf", "extrait", 0)
    outside = tmp_path / "hors" / "f.pdf"
    outside.parent.mkdir(parents=True)
    outside.write_bytes(b"f")
    ordered = cli.candidate_cases(None, [], [outside], recent_limit=5)
    assert ordered == [case.resolve()]
