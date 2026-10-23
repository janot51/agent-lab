"""doc_open_source : résolution, refus, arguments SumatraPDF et Acrobat."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import open_source as osrc  # noqa: E402


def make_case(tmp_path: Path) -> Path:
    for name in ("sources", "extracts", "output", "analysis"):
        (tmp_path / name).mkdir(parents=True)
    return tmp_path


def write_pdf(path: Path, text: str = "page") -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text, fontsize=12)
    doc.save(path)
    doc.close()


def test_acrobat_exe_honors_lab_acrobat(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("ProgramFiles", raising=False)
    monkeypatch.delenv("ProgramFiles(x86)", raising=False)
    valid = tmp_path / "AcroRd32.exe"
    valid.write_bytes(b"")
    monkeypatch.setenv("LAB_ACROBAT", str(valid))
    assert osrc.acrobat_exe() == valid.resolve()
    evil = tmp_path / "evil.exe"
    evil.write_bytes(b"")
    monkeypatch.setenv("LAB_ACROBAT", str(evil))
    assert osrc.acrobat_exe() is None


def test_sumatra_exe_honors_lab_sumatra(tmp_path: Path, monkeypatch):
    valid = tmp_path / "SumatraPDF.exe"
    valid.write_bytes(b"")
    monkeypatch.setenv("LAB_SUMATRA", str(valid))
    assert osrc.sumatra_exe() == valid.resolve()
    evil = tmp_path / "evil.exe"
    evil.write_bytes(b"")
    monkeypatch.setenv("LAB_SUMATRA", str(evil))
    assert osrc.sumatra_exe() is None


def test_sumatra_argument_list_exact(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path)
    pdf = case / "sources" / "spec.pdf"
    write_pdf(pdf)
    (case / "extracts" / "spec.pdf.md").write_text(
        "<!-- page:2 method:native -->\n",
        encoding="utf-8",
    )
    fake_sumatra = tmp_path / "SumatraPDF.exe"
    fake_sumatra.write_bytes(b"")
    launched: list[list[str]] = []

    def popen(args):
        launched.append(list(args))

    monkeypatch.setattr(osrc, "sumatra_exe", lambda: fake_sumatra)
    code, _ = osrc.open_citation(case, "[extracts/spec.pdf.md#page:2]", popen=popen)
    assert code == 0
    assert launched == [
        [str(fake_sumatra), "-reuse-instance", "-page", "2", str(pdf.resolve())]
    ]


def test_sumatra_preferred_over_acrobat(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path)
    pdf = case / "sources" / "spec.pdf"
    write_pdf(pdf)
    (case / "extracts" / "spec.pdf.md").write_text(
        "<!-- page:1 method:native -->\n",
        encoding="utf-8",
    )
    fake_sumatra = tmp_path / "SumatraPDF.exe"
    fake_acrobat = tmp_path / "AcroRd32.exe"
    fake_sumatra.write_bytes(b"")
    fake_acrobat.write_bytes(b"")
    launched: list[list[str]] = []

    def popen(args):
        launched.append(list(args))

    monkeypatch.setattr(osrc, "sumatra_exe", lambda: fake_sumatra)
    monkeypatch.setattr(osrc, "acrobat_exe", lambda: fake_acrobat)
    code, _ = osrc.open_citation(case, "[extracts/spec.pdf.md#page:1]", popen=popen)
    assert code == 0
    assert launched[0][0] == str(fake_sumatra)


def test_acrobat_argument_list_exact(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path)
    pdf = case / "sources" / "spec.pdf"
    write_pdf(pdf)
    (case / "extracts" / "spec.pdf.md").write_text(
        "<!-- page:2 method:native -->\n",
        encoding="utf-8",
    )
    fake_acrobat = tmp_path / "AcroRd32.exe"
    fake_acrobat.write_bytes(b"")
    launched: list[list[str]] = []

    def popen(args):
        launched.append(list(args))

    monkeypatch.setattr(osrc, "sumatra_exe", lambda: None)
    monkeypatch.setattr(osrc, "acrobat_exe", lambda: fake_acrobat)
    code, _ = osrc.open_citation(case, "[extracts/spec.pdf.md#page:2]", popen=popen)
    assert code == 0
    assert launched == [[str(fake_acrobat), "/n", "/A", "page=2", str(pdf.resolve())]]


def test_parse_cite_path_with_spaces():
    cite = (
        "[../extracts/projet/1.Référence/020. DD/"
        "XIFU-DD-40000-00820-CNES Is2 XIFU DJD Vol6 Command Control.pdf.md#page:65]"
    )
    path, page = osrc.parse_cite(cite)
    assert page == 65
    assert path == (
        "extracts/projet/1.Référence/020. DD/"
        "XIFU-DD-40000-00820-CNES Is2 XIFU DJD Vol6 Command Control.pdf.md"
    )


def test_refuse_traversal(tmp_path: Path):
    case = make_case(tmp_path)
    code, message = osrc.open_citation(case, "[../extracts/x.pdf.md#page:1]")
    assert code != 0
    assert "refus" in message.casefold()


def test_refuse_non_pdf(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "sources" / "note.txt").write_text("x", encoding="utf-8")
    (case / "extracts" / "note.txt.md").write_text("<!-- page:1 method:text -->\n", encoding="utf-8")
    meta = {"source": "sources/note.txt"}
    (case / "extracts" / "note.txt.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    code, message = osrc.resolve_pdf(case, "extracts/note.txt.md", 1)
    assert code is None
    assert "PDF" in message


def test_resolution_prefers_meta_source(tmp_path: Path):
    case = make_case(tmp_path)
    write_pdf(case / "sources" / "a.pdf")
    write_pdf(case / "sources" / "b.pdf", "b")
    (case / "extracts" / "x.pdf.md").write_text("<!-- page:1 method:native -->\n", encoding="utf-8")
    meta = {"source": "sources/b.pdf"}
    (case / "extracts" / "x.pdf.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    path, err = osrc.resolve_pdf(case, "extracts/x.pdf.md", 1)
    assert err == ""
    assert path.name == "b.pdf"


def test_canonical_outside_project_refused(tmp_path: Path):
    project = tmp_path / "projet"
    case = project / "affaire"
    for folder in (project, case / "sources", case / "extracts", case / "output", case / "analysis"):
        folder.mkdir(parents=True)
    (project / "projet.json").write_text(
        json.dumps({"roles": {"reference": ["ref"]}}),
        encoding="utf-8",
    )
    outside = tmp_path / "hors.pdf"
    write_pdf(outside)
    rel = "extracts/projet/x.pdf.md"
    (case / rel).parent.mkdir(parents=True, exist_ok=True)
    (case / rel).write_text("<!-- page:1 method:native -->\n", encoding="utf-8")
    meta = {"source": "sources/x.pdf", "canonical_path": str(outside.resolve())}
    (case / "extracts" / "projet" / "x.pdf.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    path, err = osrc.resolve_pdf(case, rel, 1)
    assert path is None
    assert "projet" in err.casefold() or "hors" in err.casefold()
