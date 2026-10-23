"""Intégration handler → open_source (même chaîne que l'extension VS Code)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import open_source as osrc  # noqa: E402


def _make_case(tmp_path: Path) -> Path:
    for name in ("sources", "extracts", "output", "analysis"):
        (tmp_path / name).mkdir(parents=True)
    return tmp_path


def _write_pdf(path: Path, label: str = "page") -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), label, fontsize=12)
    doc.save(path)
    doc.close()


def test_open_source_accepts_bracket_cite_from_output_context(tmp_path: Path, monkeypatch):
    """Le handler passe le crochet entier à open_source — comme doc_open_source."""
    case = _make_case(tmp_path)
    name = "ECSS-E-ST-10C-Rev.1(15February2017).pdf"
    pdf = case / "sources" / name
    _write_pdf(pdf)
    (case / "extracts" / f"{name}.md").write_text(
        "<!-- page:21 method:native -->\n",
        encoding="utf-8",
    )
    cite = f"[../extracts/{name}.md#page:21]"
    launched: list[list[str]] = []

    def popen(args):
        launched.append(list(args))

    fake = tmp_path / "AcroRd32.exe"
    fake.write_bytes(b"")
    monkeypatch.setattr(osrc, "sumatra_exe", lambda: None)
    monkeypatch.setattr(osrc, "acrobat_exe", lambda: fake)
    code, _ = osrc.open_citation(case, cite, popen=popen)
    assert code == 0
    assert launched
    assert launched[0][1] == "/n"
    assert launched[0][3] == "page=21"


def test_check_citations_unchanged_by_cite_extension_pattern(tmp_path: Path):
    """Les crochets PDF restent valides pour check_citations."""
    from check_citations import check, draft_path  # noqa: WPS433

    case = _make_case(tmp_path)
    name = "ECSS-M-ST-10C_Rev.16March2009.pdf"
    pdf = case / "sources" / name
    _write_pdf(pdf, "0.612")
    extract = case / "extracts" / f"{name}.md"
    extract.write_text(
        "<!-- page:24 method:native -->\n\n0.612 A/W\n",
        encoding="utf-8",
    )
    meta = {"source": f"sources/{name}"}
    (case / "extracts" / f"{name}.meta.json").write_text(
        json.dumps(meta),
        encoding="utf-8",
    )
    out = case / "output" / "note_livrables_SRR.md"
    out.write_text(
        f"Responsivité 0.612 A/W [{f'../extracts/{name}.md#page:24'}].\n",
        encoding="utf-8",
    )
    path, rel = draft_path(case, str(out.relative_to(case)))
    assert rel.startswith("output/")
    report, code, _msg = check(case, str(path.relative_to(case)))
    assert code == 0
    assert report is not None
    assert report.violations == []
