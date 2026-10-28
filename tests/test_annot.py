"""Annotations PDF : sidecar séparé du texte des pages."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

from conftest import HOME, run_script

SCRIPTS = HOME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import note_map as nm  # noqa: E402
import extract  # noqa: E402

NOTE = "revoir le seuil ALR-NOTE-8841"
HIGHLIGHT = "marquage ALR-HL-8841"
INK = "trace ALR-INK-8841"
PAGE = "Valeur de reference 0,185 K dans le rapport."


def make_case(root: Path) -> Path:
    for name in ("sources", "extracts", "output", "analysis"):
        (root / name).mkdir(parents=True, exist_ok=True)
    (root / "AGENTS.md").write_text("# Affaire\n", encoding="utf-8")
    (root / "NOTES.md").write_text("# NOTES\n", encoding="utf-8")
    return root


def write_commented_pdf(path: Path) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(pymupdf.Point(72, 100), PAGE)
    note = page.add_text_annot(pymupdf.Point(400, 80), NOTE)
    note.set_info(
        title="ALR",
        content=NOTE,
        creationDate="D:20261023114450+02'00'",
    )
    note.update()
    rects = page.search_for("0,185")
    assert rects
    mark = page.add_highlight_annot(rects[0])
    mark.set_info(title="ALR", content=HIGHLIGHT)
    mark.update()
    ink = page.add_ink_annot([[(400.0, 400.0), (430.0, 420.0)]])
    ink.set_info(title="ALR", content=INK)
    ink.update()
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    doc.close()


def test_annots_stay_out_of_the_page_extract(tmp_path: Path):
    case = make_case(tmp_path)
    write_commented_pdf(case / "sources" / "rapport.pdf")
    pages = run_script(
        "extract.py",
        [
            "--file",
            "sources/rapport.pdf",
            "--layout",
            "off",
            "--in",
            "sources",
            "--out",
            "extracts",
            "--root",
            ".",
        ],
        case,
    )
    assert pages.returncode == 0, pages.stderr
    page_md = case / "extracts" / "rapport.pdf.md"
    body = page_md.read_text(encoding="utf-8")
    assert "0,185" in body
    assert NOTE not in body
    assert HIGHLIGHT not in body
    digest = hashlib.sha256(page_md.read_bytes()).hexdigest()

    annots = run_script(
        "extract.py",
        [
            "--annots",
            "--file",
            "sources/rapport.pdf",
            "--in",
            "sources",
            "--out",
            "extracts",
            "--root",
            ".",
            "--json-report",
            "-",
        ],
        case,
    )
    assert annots.returncode == 0, annots.stderr
    assert hashlib.sha256(page_md.read_bytes()).hexdigest() == digest
    sidecar = (case / "extracts" / "rapport.pdf.annot.md").read_text(encoding="utf-8")
    assert "produced_by: agent-lab/extract.py" in sidecar
    assert "rien n'est tranch" in sidecar
    assert "<!-- page:" not in sidecar
    assert sidecar.count(NOTE) == 1
    assert HIGHLIGHT in sidecar
    assert INK in sidecar
    assert "| page | type | auteur | date | commentaire | passage |" in sidecar

    def cells(line: str) -> list[str]:
        return [part.strip() for part in line.strip().strip("|").split("|")]

    highlight = cells(next(line for line in sidecar.splitlines() if HIGHLIGHT in line))
    assert highlight[5] and "0,185" in highlight[5]
    assert highlight[2] == "ALR"
    note = cells(next(line for line in sidecar.splitlines() if NOTE in line))
    ink = cells(next(line for line in sidecar.splitlines() if INK in line))
    assert note[3] == "2026-10-23 11:44:50 +02:00"
    assert note[5] == ""
    assert ink[5] == ""
    meta = json.loads(
        (case / "extracts" / "rapport.pdf.annot.meta.json").read_text(encoding="utf-8")
    )
    assert meta["kind"] == "annot"
    assert meta["sha256"] == hashlib.sha256(
        (case / "sources" / "rapport.pdf").read_bytes()
    ).hexdigest()

    again = run_script(
        "extract.py",
        [
            "--annots",
            "--file",
            "sources/rapport.pdf",
            "--in",
            "sources",
            "--out",
            "extracts",
            "--root",
            ".",
            "--json-report",
            "-",
        ],
        case,
    )
    assert again.returncode == 0, again.stderr
    report = json.loads(again.stdout)
    assert report["files"][0]["status"] == "skipped"


def test_pdf_date_reads_as_clock_time():
    assert extract.format_pdf_date("D:20261023114450+02'00'") == (
        "2026-10-23 11:44:50 +02:00"
    )
    assert extract.format_pdf_date("D:20261023") == "2026-10-23"
    assert extract.format_pdf_date("D:20261023114450Z") == "2026-10-23 11:44:50 Z"
    assert extract.format_pdf_date("pas une date") == "pas une date"
    assert extract.format_pdf_date("") == ""


def test_annot_sidecar_resolves_to_the_pdf(tmp_path: Path):
    case = make_case(tmp_path)
    write_commented_pdf(case / "sources" / "rapport.pdf")
    built = run_script(
        "extract.py",
        [
            "--annots",
            "--file",
            "sources/rapport.pdf",
            "--in",
            "sources",
            "--out",
            "extracts",
            "--root",
            ".",
        ],
        case,
    )
    assert built.returncode == 0, built.stderr
    fresh = run_script("case_lint.py", ["--root", ".", "--json"], case)
    report = json.loads(fresh.stdout)
    codes = {item["code"] for item in report["findings"]}
    assert "ORPHELINS" not in codes
    assert "PERIME" not in codes
    assert "PROVENANCE" not in codes

    (case / "sources" / "rapport.pdf").write_bytes(
        (case / "sources" / "rapport.pdf").read_bytes() + b"\n"
    )
    stale = run_script("case_lint.py", ["--root", ".", "--json"], case)
    stale_report = json.loads(stale.stdout)
    hits = [item for item in stale_report["findings"] if item["code"] == "PERIME"]
    assert len(hits) == 1
    assert hits[0]["path"] == "extracts/rapport.pdf.annot.md"
    assert "doc_extract_annot(file=sources/rapport.pdf, force=true)" in hits[0]["fix"]


def test_fts_ignores_annot_sidecar_even_with_a_fake_page_anchor(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "extracts" / "rapport.pdf.annot.md").write_text(
        "---\nproduced_by: test\nkind: annot\n---\n\n"
        "<!-- page:1 method:native -->\n\nANNOT-TOKEN-FAUX dans un avis.\n",
        encoding="utf-8",
    )
    rebuilt = run_script("carte.py", ["--root", ".", "fts", "--rebuild"], case)
    assert rebuilt.returncode == 0, rebuilt.stderr
    hit = run_script(
        "carte.py",
        ["--root", ".", "fts", "--query", '"ANNOT-TOKEN-FAUX"'],
        case,
    )
    assert hit.returncode == 0, hit.stderr
    assert hit.stdout.casefold().startswith("aucun hit")
    assert "#page:" not in hit.stdout


def _check(case: Path) -> tuple[int, dict]:
    result = run_script(
        "check_citations.py",
        ["--file", "output/note.md", "--root", ".", "--json"],
        case,
    )
    return result.returncode, json.loads(result.stdout)


def test_annot_cite_warns_only_the_number_on_its_line(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "extracts" / "rapport.pdf.annot.md").write_text(
        "---\nproduced_by: test\n---\n\nRevue.\n",
        encoding="utf-8",
    )
    (case / "output" / "note.md").write_text(
        "## Revue\n\n"
        "ALR signale 0,200 [../extracts/rapport.pdf.annot.md].\n"
        "Autre seuil 1,5 K sans lien.\n",
        encoding="utf-8",
    )
    code, report = _check(case)
    assert code == 1
    by_line = {item["line"]: item for item in report["findings"]}
    annot = by_line[3]
    assert annot["code"] == "ANNOT"
    assert annot["level"] == "warning"
    assert annot["value"] == "0,200"
    bare = by_line[4]
    assert bare["code"] == "SANS_CITATION"
    assert bare["value"] == "1,5"

    (case / "output" / "note.md").write_text(
        "ALR signale 0,200 [../extracts/rapport.pdf.annot.md].\n",
        encoding="utf-8",
    )
    code, report = _check(case)
    assert code == 0
    assert [item["code"] for item in report["findings"]] == ["ANNOT"]


def test_page_cite_on_annot_file_fails(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "extracts" / "rapport.pdf.annot.md").write_text(
        "---\nproduced_by: test\n---\n\nRevue.\n",
        encoding="utf-8",
    )
    (case / "output" / "note.md").write_text(
        "0,200 [../extracts/rapport.pdf.annot.md#page:1].\n",
        encoding="utf-8",
    )
    code, report = _check(case)
    assert code == 1
    assert report["findings"][0]["code"] == "PAGE"


def test_note_map_counts_an_annot_file_cite(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "# Note\n\n"
        "## Revue\n\n"
        "ALR demande un complément [../extracts/rapport.pdf.annot.md].\n",
        encoding="utf-8",
    )
    data = nm.build_map(case / "output" / "note.md", case)
    section = data["root"]["children"][0]
    assert section.get("warn") != "sans_citation"
    assert section["agg"]
    assert section["agg"][0]["page"] is None
    assert section["agg"][0]["raw"].endswith("rapport.pdf.annot.md]")
    assert nm.cite_type("../extracts/rapport.pdf.annot.md") == "annot"
    assert (
        nm.is_clickable_pdf_cite("[../extracts/rapport.pdf.annot.md]", "annot") is False
    )
