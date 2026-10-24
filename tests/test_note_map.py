"""note_map.py : carte JSON déterministe des notes output/."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import note_map as nm  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "note_srr.md"


def _case_with_note(tmp_path: Path) -> Path:
    out = tmp_path / "output"
    out.mkdir(parents=True)
    (out / "note_srr.md").write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    return tmp_path


def _sections(root: dict) -> list[dict]:
    return root["root"]["children"]


def _by_label(sections: list[dict], prefix: str) -> dict | None:
    for s in sections:
        if s["label"].startswith(prefix) or prefix in s["label"]:
            return s
    return None


def test_short_doc_names():
    assert nm.short_doc_name("extracts/ECSS-M-ST-10C_Rev.16March2009.pdf.md") == "ECSS-M-ST-10C"
    assert nm.short_doc_name("extracts/ECSS-E-ST-10C-Rev.1(15February2017).pdf.md") == "ECSS-E-ST-10C"
    assert nm.short_doc_name("extracts/ECSS-M-ST-10-01C15November2008.pdf.md") == "ECSS-M-ST-10-01C"
    long_name = (
        "extracts/projet/XIFU-DD-40000-00820-CNES Is2 XIFU DJD Vol6 Command Control.pdf.md"
    )
    assert nm.short_doc_name(long_name) == "XIFU-DD-40000-00820-CNES"


def test_srr_structure(tmp_path: Path):
    case = _case_with_note(tmp_path)
    data = nm.build_map(case / "output" / "note_srr.md", case)
    secs = _sections(data)
    assert len(secs) == 7
    assert data["root"]["label"].startswith("Note technique")


def test_srr_warn_sans_citation(tmp_path: Path):
    case = _case_with_note(tmp_path)
    data = nm.build_map(case / "output" / "note_srr.md", case)
    secs = _sections(data)
    s1 = secs[0]
    s7 = secs[6]
    assert s1["warn"] == "sans_citation"
    assert s7["warn"] == "sans_citation"


def test_srr_contexte_agg(tmp_path: Path):
    case = _case_with_note(tmp_path)
    data = nm.build_map(case / "output" / "note_srr.md", case)
    s2 = _sections(data)[1]
    agg = {(a["page"], a["count"]) for a in s2["agg"]}
    assert (24, 2) in agg
    assert (21, 1) in agg


def test_srr_management_rows(tmp_path: Path):
    case = _case_with_note(tmp_path)
    data = nm.build_map(case / "output" / "note_srr.md", case)
    s3 = _sections(data)[2]
    rows = [c for c in s3["children"] if c["kind"] == "row"]
    assert len(rows) == 10
    assert all(r["inherited"] for r in rows)
    pages = {a["page"]: a["count"] for a in s3["agg"]}
    assert pages.get(46) == 2


def test_srr_ingenierie_rows(tmp_path: Path):
    case = _case_with_note(tmp_path)
    data = nm.build_map(case / "output" / "note_srr.md", case)
    s4 = _sections(data)[3]
    rows = [c for c in s4["children"] if c["kind"] == "row"]
    assert len(rows) == 24
    assert all(r["inherited"] for r in rows)
    pages = {a["page"]: a["count"] for a in s4["agg"]}
    assert pages.get(53) == 1
    assert pages.get(54) == 1
    assert pages.get(55) == 1


def test_srr_points_attention(tmp_path: Path):
    case = _case_with_note(tmp_path)
    data = nm.build_map(case / "output" / "note_srr.md", case)
    s6 = _sections(data)[5]
    items = [c for c in s6["children"] if c["kind"] == "item"]
    assert len(items) == 4
    counts: dict[tuple[str, int], int] = {}
    for a in s6["agg"]:
        counts[(a["doc"], a["page"])] = a["count"]
    docs = data["docs"]
    e_doc = next(k for k, v in docs.items() if v["short"] == "ECSS-E-ST-10C")
    m_doc = next(k for k, v in docs.items() if v["short"] == "ECSS-M-ST-10C")
    assert counts.get((e_doc, 52)) == 3
    assert counts.get((m_doc, 45)) == 2


def test_mermaid_fence_ignored(tmp_path: Path):
    case = _case_with_note(tmp_path)
    text = FIXTURE.read_text(encoding="utf-8") + "\n\n```mermaid\nmindmap\n  root\n```\n"
    (case / "output" / "note_srr.md").write_text(text, encoding="utf-8")
    data = nm.build_map(case / "output" / "note_srr.md", case)
    labels = json.dumps(data)
    assert "mindmap" not in labels or "root" not in labels.split("mindmap")[0]


def test_docx_cite_with_spaces_is_clickable():
    raw = (
        "[../extracts/projet/3.Activités/2026/130. SRR DRE/extracts/"
        "0506-DRE_SRR_organisation_note_v1.1 (1).docx.md#page:1]"
    )
    cites = nm.extract_citations(raw)
    assert len(cites) == 1
    assert cites[0]["clickable"] is True
    assert cites[0]["page"] == 1
    plain = nm.extract_citations("[../extracts/note.txt.md#page:1]")
    assert plain[0]["clickable"] is False


def test_calcul_not_clickable(tmp_path: Path):
    cites = nm.extract_citations("valeur [../analysis/foo.py#calcul] fin")
    assert len(cites) == 1
    assert cites[0]["clickable"] is False
    assert cites[0]["page"] is None


def test_cli_errors(tmp_path: Path):
    case = _case_with_note(tmp_path)
    py = sys.executable
    script = ROOT / "scripts" / "note_map.py"
    (case / "NOTES.md").write_text("# x\n", encoding="utf-8")
    bad = subprocess.run(
        [py, str(script), "--file", "NOTES.md", "--root", str(case), "--json"],
        capture_output=True,
    )
    assert bad.returncode == 2
    missing = subprocess.run(
        [py, str(script), "--file", "output/absent.md", "--root", str(case), "--json"],
        capture_output=True,
    )
    assert missing.returncode == 3


def test_deterministic_json(tmp_path: Path):
    case = _case_with_note(tmp_path)
    a = json.dumps(nm.build_map(case / "output" / "note_srr.md", case), ensure_ascii=False)
    b = json.dumps(nm.build_map(case / "output" / "note_srr.md", case), ensure_ascii=False)
    assert a == b
