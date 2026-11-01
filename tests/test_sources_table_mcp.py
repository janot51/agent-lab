"""Tool MCP doc_sources_table et instantane lab-versions."""
from __future__ import annotations

import re
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "mcp"))

import agent_lab_doc as mcp  # noqa: E402


def _case(tmp_path: Path) -> Path:
    for name in ("sources", "extracts", "output/reprise"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "NOTES.md").write_text("# notes\n", encoding="utf-8")
    (tmp_path / "extracts" / "spec.pdf.md").write_text(
        "<!-- page:1 method:vlm -->\n\nGain 0,612 A/W\n", encoding="utf-8"
    )
    (tmp_path / "output" / "note.md").write_text(
        "# Note\n\nGain 0,612 A/W [../extracts/spec.pdf.md#page:1].\n", encoding="utf-8"
    )
    return tmp_path


def test_doc_sources_table_writes_block(tmp_path: Path):
    case = _case(tmp_path)
    out = mcp.doc_sources_table("output/note.md", case_dir=str(case))
    assert "regenere" in out, out
    text = (case / "output" / "note.md").read_text(encoding="utf-8")
    assert "| 1 | spec | 1 | vlm | à confirmer |" in text
    again = mcp.doc_sources_table("output/note.md", case_dir=str(case))
    assert "inchange" in again, again


def test_doc_sources_table_refuses_reprise_and_options(tmp_path: Path):
    case = _case(tmp_path)
    (case / "output" / "reprise" / "note.md").write_text("- [ ] a\n", encoding="utf-8")
    for rel in ("output/reprise/note.md", "NOTES.md", "", "--write"):
        out = mcp.doc_sources_table(rel, case_dir=str(case))
        assert out.startswith("ECHEC"), (rel, out)
    assert (case / "output" / "reprise" / "note.md").read_text(encoding="utf-8") == "- [ ] a\n"


def test_lab_versions_snapshots_before_sources_table():
    text = (HOME / "config" / "kilo-plugin" / "lab-versions.ts").read_text(encoding="utf-8")
    match = re.search(r"^const OFFICE_TOOL = /(.+)/$", text, re.MULTILINE)
    assert match, "OFFICE_TOOL introuvable"
    office = re.compile(match.group(1))
    for name in ("lab_doc_write_docx", "lab_doc_write_pdf", "lab_doc_sources_table"):
        assert office.search(name), name
    for name in ("lab_doc_write_xlsx", "lab_doc_check_citations"):
        assert not office.search(name), name


def test_doc_write_trace_flag_is_opt_in(tmp_path: Path, monkeypatch):
    case = _case(tmp_path)
    calls: list[list[str]] = []

    def fake_run(name, args, cwd):
        calls.append([name, *args])
        return 0, "", ""

    monkeypatch.setattr(mcp, "run_script", fake_run)
    mcp.doc_write_docx("output/note.docx", markdown_path="output/note.md", case_dir=str(case))
    mcp.doc_write_pdf("output/note.pdf", markdown_path="output/note.md", case_dir=str(case))
    assert all("--trace" not in call for call in calls)
    calls.clear()
    mcp.doc_write_docx("output/note.docx", markdown_path="output/note.md", case_dir=str(case), trace=True)
    mcp.doc_write_pdf("output/note.pdf", markdown_path="output/note.md", case_dir=str(case), trace=True)
    assert [call[1] for call in calls] == ["docx", "pdf"]
    assert all("--trace" in call for call in calls)
