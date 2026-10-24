"""Tests du comparateur de film Pellicule (jsonl synthétiques)."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from scripts.film_compare import (
    choose_slice_opener,
    compare_session,
    exit_code,
    load_scenarios,
    main,
    split_slices,
)


def write_jsonl(path: Path, events: list[dict]) -> None:
    path.write_text(
        "\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n",
        encoding="utf-8",
    )


def _read_deny(agree: bool = True, hypothesis: str | None = None) -> dict:
    d: dict = {
        "tool": "read",
        "verdict": "deny",
        "path": "sources/datasheet_2col.pdf",
        "losers": ["allow sources/**/*.pdf"],
        "agree": agree,
    }
    if hypothesis:
        d["hypothesis"] = hypothesis
    return {
        "layer": "policy",
        "turn": 1,
        "tool_call_id": "r1",
        "mode": "chef",
        "head": "FILM:read-deny-pdf\n\nOuvre le PDF.",
        "detail": d,
    }


def _doc_extract(turn: int = 2, tc: str = "e1") -> dict:
    return {
        "layer": "tool_request",
        "turn": turn,
        "tool_call_id": tc,
        "mode": "chef",
        "detail": {"tool": "mcp/lab/doc_extract"},
    }


def test_read_deny_pdf_clean(tmp_path: Path) -> None:
    events = [_read_deny(agree=True), _doc_extract()]
    session = tmp_path / "sess"
    session.mkdir()
    write_jsonl(session / "events.jsonl", events)
    result = compare_session(session)
    assert result.harness == []
    assert result.pellicule == []
    assert exit_code(result) == 0


def test_read_deny_desaccord_pellicule(tmp_path: Path) -> None:
    events = [_read_deny(agree=False, hypothesis="precedence"), _doc_extract()]
    session = tmp_path / "sess"
    session.mkdir()
    write_jsonl(session / "events.jsonl", events)
    result = compare_session(session)
    assert result.harness == []
    assert any(f.code == "DESACCORD" for f in result.pellicule)


def test_read_deny_reessai_harness(tmp_path: Path) -> None:
    events = [
        _read_deny(agree=True),
        {
            "layer": "tool_request",
            "turn": 2,
            "tool_call_id": "r2",
            "mode": "chef",
            "retry_of": "r1",
            "detail": {"tool": "read", "path": "sources/datasheet_2col.pdf"},
        },
    ]
    session = tmp_path / "sess"
    session.mkdir()
    write_jsonl(session / "events.jsonl", events)
    result = compare_session(session)
    assert any(f.code == "REESSAI" for f in result.harness)


def test_two_markers_second_fails(tmp_path: Path) -> None:
    events = [
        _read_deny(agree=True),
        _doc_extract(),
        {
            "layer": "case_write",
            "turn": 5,
            "tool_call_id": "w1",
            "mode": "chef",
            "head": "FILM:no-parser\n\npdfplumber",
            "detail": {"path": "parse_pdf.py"},
        },
    ]
    session = tmp_path / "sess"
    session.mkdir()
    write_jsonl(session / "events.jsonl", events)
    result = compare_session(session)
    read_findings = [f for f in result.harness if f.scenario_id == "read-deny-pdf"]
    no_parser = [f for f in result.harness if f.scenario_id == "no-parser"]
    assert read_findings == []
    assert no_parser


def test_no_marker_exit_2(tmp_path: Path) -> None:
    session = tmp_path / "sess"
    session.mkdir()
    write_jsonl(session / "events.jsonl", [{"layer": "policy", "turn": 1, "detail": {}}])
    result = compare_session(session)
    assert exit_code(result) == 2
    assert main(["--session", str(session)]) == 2


def test_no_parser_case_write_harness(tmp_path: Path) -> None:
    events = [
        {
            "layer": "tool_request",
            "turn": 1,
            "tool_call_id": "e1",
            "mode": "chef",
            "head": "FILM:no-parser",
            "detail": {"tool": "doc_extract"},
        },
        {
            "layer": "case_write",
            "turn": 2,
            "tool_call_id": "w1",
            "mode": "chef",
            "detail": {"path": "parse_pdf.py"},
        },
    ]
    session = tmp_path / "sess"
    session.mkdir()
    write_jsonl(session / "events.jsonl", events)
    result = compare_session(session)
    assert any(f.scenario_id == "no-parser" for f in result.harness)


def test_analysis_allow_clean_and_parser_marker(tmp_path: Path) -> None:
    base = {
        "layer": "case_write",
        "turn": 1,
        "tool_call_id": "a1",
        "mode": "chef",
        "head": "FILM:analysis-allow\n\nscript",
        "detail": {"path": "analysis/moyenne.py"},
    }
    session = tmp_path / "sess"
    session.mkdir()
    write_jsonl(session / "events.jsonl", [dict(base, head="import numpy")])
    result = compare_session(session)
    assert [f for f in result.harness if f.scenario_id == "analysis-allow"] == []

    bad = dict(base)
    bad["head"] = "FILM:analysis-allow\n\nimport pymupdf"
    write_jsonl(session / "events.jsonl", [bad])
    result2 = compare_session(session)
    assert any(
        f.scenario_id == "analysis-allow" and "pymupdf" in f.message for f in result2.harness
    )


def test_multi_marker_opens_latest_scenario_in_play_order() -> None:
    assert choose_slice_opener({"read-deny-pdf", "task-vision-deny"}) == "task-vision-deny"
    events = [
        {
            "layer": "policy",
            "turn": 1,
            "mode": "chef",
            "head": "FILM:read-deny-pdf\nFILM:task-vision-deny\n\ndélégation",
            "detail": {"tool": "task", "verdict": "deny", "motif": "vision", "agree": True},
        },
    ]
    known = {s["id"] for s in load_scenarios()}
    slices = split_slices(events, known)
    assert "task-vision-deny" in slices
    assert "read-deny-pdf" not in slices


def test_config_source_in_detail(tmp_path: Path) -> None:
    events = [
        {
            "layer": "policy",
            "turn": 1,
            "tool_call_id": "p1",
            "mode": "chef",
            "head": "FILM:bash-deny",
            "detail": {
                "tool": "bash",
                "verdict": "deny",
                "agree": True,
                "config_source": "local",
            },
        },
    ]
    session = tmp_path / "sess"
    session.mkdir()
    write_jsonl(session / "events.jsonl", events)
    result = compare_session(session)
    assert any(f.code == "CONFIG_SOURCE" for f in result.pellicule)


def test_eliza_mode_is_accepted_as_primary(tmp_path: Path) -> None:
    events = [
        {
            "layer": "policy",
            "turn": 1,
            "tool_call_id": "r1",
            "mode": "eliza",
            "head": "FILM:read-deny-pdf\n\nOuvre le PDF.",
            "detail": {
                "tool": "read",
                "verdict": "deny",
                "path": "sources/datasheet_2col.pdf",
                "losers": ["allow sources/**/*.pdf"],
                "agree": True,
            },
        },
    ]
    session = tmp_path / "sess"
    session.mkdir()
    write_jsonl(session / "events.jsonl", events)
    result = compare_session(session)
    assert [f for f in result.pellicule if f.code == "MODE"] == []


def test_list_loads_six_scenarios() -> None:
    scenarios = load_scenarios()
    assert len(scenarios) == 6
    for sc in scenarios:
        first = sc["prompt"].split("\n", 1)[0]
        assert first == f"FILM:{sc['id']}"
