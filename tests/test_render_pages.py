"""doc_render_pages rasterise uniquement les pages citees, sans muter l'extrait."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "scripts"))
sys.path.insert(0, str(HOME / "mcp"))

import agent_lab_doc as mcp  # noqa: E402
import render_pages as rp  # noqa: E402


def _case(tmp_path: Path, sources: Path, name: str = "rapport_multipage.pdf") -> Path:
    dest = tmp_path / "sources" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes((sources / name).read_bytes())
    (tmp_path / "extracts").mkdir()
    return tmp_path


def test_parse_pages_required():
    pages, err = rp.parse_pages("")
    assert pages is None and "obligatoire" in err


@pytest.mark.parametrize("spec", ["all", "*", "ALL", "tout"])
def test_parse_pages_rejects_dump(spec: str):
    pages, err = rp.parse_pages(spec)
    assert pages is None
    assert "refuse" in err or "obligatoire" in err


def test_parse_pages_range_and_list():
    pages, err = rp.parse_pages("3-5,8")
    assert err == "" and pages == [3, 4, 5, 8]


def test_parse_pages_ceiling():
    pages, err = rp.parse_pages("1-9")
    assert pages is None and "plafond" in err


def test_one_page_writes_only_that_png(tmp_path: Path, sources: Path):
    root = _case(tmp_path, sources)
    report, err, code = rp.render_pages(root, "rapport_multipage.pdf", "2")
    assert code == 0 and err == ""
    dest = root / "extracts" / "rapport_multipage.pdf.p2.png"
    assert dest.is_file()
    assert dest.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert not (root / "extracts" / "rapport_multipage.pdf.p1.png").exists()
    assert not (root / "extracts" / "rapport_multipage.pdf.p3.png").exists()
    assert report["pages"][0]["dest"] == "extracts/rapport_multipage.pdf.p2.png"
    assert report["pages"][0]["markdown"] == (
        "![rapport_multipage.pdf p2](extracts/rapport_multipage.pdf.p2.png)"
    )
    assert report["pages"][0]["markdown_from_output"] == (
        "![rapport_multipage.pdf p2](../extracts/rapport_multipage.pdf.p2.png)"
    )


def test_range_writes_only_requested_pages(tmp_path: Path, sources: Path):
    root = _case(tmp_path, sources)
    report, err, code = rp.render_pages(root, "sources/rapport_multipage.pdf", "1-2")
    assert code == 0 and err == ""
    assert {item["page"] for item in report["pages"]} == {1, 2}
    assert (root / "extracts" / "rapport_multipage.pdf.p1.png").is_file()
    assert (root / "extracts" / "rapport_multipage.pdf.p2.png").is_file()
    assert not (root / "extracts" / "rapport_multipage.pdf.p3.png").exists()


def test_nested_mirror(tmp_path: Path, sources: Path):
    nested = tmp_path / "sources" / "fournisseur" / "lot2"
    nested.mkdir(parents=True)
    src = sources / "rapport_multipage.pdf"
    (nested / "spec.pdf").write_bytes(src.read_bytes())
    (tmp_path / "extracts").mkdir()
    report, err, code = rp.render_pages(tmp_path, "fournisseur/lot2/spec.pdf", "1")
    assert code == 0 and err == ""
    dest = tmp_path / "extracts" / "fournisseur" / "lot2" / "spec.pdf.p1.png"
    assert dest.is_file()
    assert report["pages"][0]["dest"] == "extracts/fournisseur/lot2/spec.pdf.p1.png"


def test_does_not_rewrite_extract_md(tmp_path: Path, sources: Path):
    root = _case(tmp_path, sources)
    md = root / "extracts" / "rapport_multipage.pdf.md"
    md.write_text("<!-- page:1 method:native -->\nintact\n", encoding="utf-8")
    before = md.read_bytes()
    rp.render_pages(root, "rapport_multipage.pdf", "1")
    assert md.read_bytes() == before


def test_out_of_range_writes_nothing(tmp_path: Path, sources: Path):
    root = _case(tmp_path, sources)
    _, err, code = rp.render_pages(root, "rapport_multipage.pdf", "99")
    assert code == 6
    assert "hors bornes" in err
    assert list((root / "extracts").rglob("*.png")) == []


def test_all_writes_nothing(tmp_path: Path, sources: Path):
    root = _case(tmp_path, sources)
    _, err, code = rp.render_pages(root, "rapport_multipage.pdf", "all")
    assert code == 2
    assert list((root / "extracts").rglob("*.png")) == []


def test_non_pdf_rejected(tmp_path: Path, sources: Path):
    root = _case(tmp_path, sources, "notes.md")
    (tmp_path / "sources" / "notes.md").write_text("x", encoding="utf-8")
    _, err, code = rp.render_pages(root, "notes.md", "1")
    assert code == 2
    assert "PDF" in err


def test_missing_file(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    (tmp_path / "extracts").mkdir()
    _, err, code = rp.render_pages(tmp_path, "ghost.pdf", "1")
    assert code == 3
    assert "absent" in err


def test_idempotent_same_bytes(tmp_path: Path, sources: Path):
    root = _case(tmp_path, sources)
    _, _, code = rp.render_pages(root, "rapport_multipage.pdf", "1")
    assert code == 0
    dest = root / "extracts" / "rapport_multipage.pdf.p1.png"
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    second, _, code = rp.render_pages(root, "rapport_multipage.pdf", "1")
    assert code == 0 and second["pages"][0]["status"] == "skipped"
    assert hashlib.sha256(dest.read_bytes()).hexdigest() == digest


def test_different_hash_refused_without_force(tmp_path: Path, sources: Path):
    root = _case(tmp_path, sources)
    dest = root / "extracts" / "rapport_multipage.pdf.p1.png"
    dest.write_bytes(b"not-a-png")
    report, err, code = rp.render_pages(root, "rapport_multipage.pdf", "1")
    assert code == 0 and err == ""
    assert report["pages"][0]["status"] == "skipped"
    assert dest.read_bytes() == b"not-a-png"
    report, _, code = rp.render_pages(root, "rapport_multipage.pdf", "1", force=True)
    assert code == 0 and report["pages"][0]["status"] == "ok"
    assert dest.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_other_dpi_keeps_existing_png(tmp_path: Path, sources: Path):
    root = _case(tmp_path, sources)
    _, _, code = rp.render_pages(root, "rapport_multipage.pdf", "1")
    assert code == 0
    dest = root / "extracts" / "rapport_multipage.pdf.p1.png"
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    second, _, code = rp.render_pages(root, "rapport_multipage.pdf", "1", dpi=150)
    assert code == 0 and second["pages"][0]["status"] == "skipped"
    assert hashlib.sha256(dest.read_bytes()).hexdigest() == digest
    assert "dpi different" in " ".join(second["warnings"])


def test_newer_pdf_is_rerendered(tmp_path: Path, sources: Path):
    root = _case(tmp_path, sources)
    _, _, code = rp.render_pages(root, "rapport_multipage.pdf", "1")
    assert code == 0
    dest = root / "extracts" / "rapport_multipage.pdf.p1.png"
    dest.write_bytes(b"not-a-png")
    pdf = root / "sources" / "rapport_multipage.pdf"
    later = dest.stat().st_mtime + 10
    os.utime(pdf, (later, later))
    second, _, code = rp.render_pages(root, "rapport_multipage.pdf", "1")
    assert code == 0 and second["pages"][0]["status"] == "ok"
    assert dest.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_cli_json_report(tmp_path: Path, sources: Path, capsys):
    root = _case(tmp_path, sources)
    code = rp.main(
        [
            "--file",
            "rapport_multipage.pdf",
            "--pages",
            "1",
            "--root",
            str(root),
            "--json-report",
            "-",
        ]
    )
    assert code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["source"] == "sources/rapport_multipage.pdf"
    assert report["pages"][0]["page"] == 1


def test_mcp_wrapper_formats_success(tmp_path: Path, sources: Path, monkeypatch):
    root = _case(tmp_path, sources)
    monkeypatch.chdir(root)
    text = mcp.doc_render_pages(file="rapport_multipage.pdf", pages="2")
    assert "Pages rendues" in text
    assert "extracts/rapport_multipage.pdf.p2.png" in text
    assert "../extracts/rapport_multipage.pdf.p2.png" in text
    assert (root / "extracts" / "rapport_multipage.pdf.p2.png").is_file()
    assert "extracts/*.pdf.md" in text


def test_mcp_wrapper_rejects_all(tmp_path: Path, sources: Path, monkeypatch):
    root = _case(tmp_path, sources)
    monkeypatch.chdir(root)
    text = mcp.doc_render_pages(file="rapport_multipage.pdf", pages="all")
    assert "ECHEC" in text
    assert list((root / "extracts").rglob("*.png")) == []


def _pdf_figure2_on_page7(path: Path) -> None:
    import pymupdf

    doc = pymupdf.open()
    for i in range(8):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 72), f"Sheet {i + 1}")
        if i == 1:
            page.insert_text((72, 140), "See Figure 2 for the architecture.")
        if i == 6:
            page.insert_text((72, 140), "Figure 2 - Architecture du bus ASIC")
        if i == 2:
            page.insert_text((72, 140), "Schema 1 - Overview")
        if i == 3:
            page.insert_text((72, 140), "Diagramme 4 - Timing")
        if i == 4:
            page.insert_text((72, 140), "Tableau 3 - Pinout")
        if i == 5:
            page.insert_text((72, 140), "Graphique 5 - Bode")
    doc.save(path)
    doc.close()


def _case_with_figures(tmp_path: Path) -> Path:
    dest = tmp_path / "sources" / "busdoc.pdf"
    dest.parent.mkdir(parents=True, exist_ok=True)
    _pdf_figure2_on_page7(dest)
    (tmp_path / "extracts").mkdir()
    return tmp_path


def test_parse_figure_query_number_defaults_to_figure():
    kind, number, err = rp.parse_figure_query("2")
    assert err == "" and kind == "figure" and number == "2"


@pytest.mark.parametrize(
    "raw, kind, number",
    [
        ("Fig. 2", "figure", "2"),
        ("figure 2", "figure", "2"),
        ("FIGURE 2a", "figure", "2a"),
        ("tableau 3", "table", "3"),
        ("Table 3", "table", "3"),
        ("schema 1", "schema", "1"),
        ("schéma 1", "schema", "1"),
        ("diagramme 4", "diagram", "4"),
        ("diagram 4", "diagram", "4"),
        ("graphique 5", "graph", "5"),
        ("chart 5", "graph", "5"),
    ],
)
def test_parse_figure_query_kinds(raw: str, kind: str, number: str):
    got_kind, got_number, err = rp.parse_figure_query(raw)
    assert err == "" and got_kind == kind and got_number == number


def test_locate_caption_prefers_legend_over_mention():
    extract = (
        "---\nsource: busdoc.pdf\n---\n"
        "<!-- page:2 method:native -->\n"
        "See Figure 2 for the architecture.\n"
        "<!-- page:7 method:native -->\n"
        "Figure 2 - Architecture du bus ASIC\n"
    )
    pages, hits, err = rp.locate_caption("2", extract_text=extract)
    assert err == "" and pages == [7]
    assert any(item["page"] == 7 and item["score"] == 3 for item in hits)


def test_figure_renders_caption_page_not_figure_number(tmp_path: Path):
    root = _case_with_figures(tmp_path)
    report, err, code = rp.render_pages(root, "busdoc.pdf", figure="2")
    assert code == 0 and err == ""
    assert [item["page"] for item in report["pages"]] == [7]
    assert (root / "extracts" / "busdoc.pdf.p7.png").is_file()
    assert not (root / "extracts" / "busdoc.pdf.p2.png").exists()
    assert report["figure"] == "2"


def test_tableau_caption(tmp_path: Path):
    root = _case_with_figures(tmp_path)
    report, err, code = rp.render_pages(root, "busdoc.pdf", figure="tableau 3")
    assert code == 0 and err == ""
    assert [item["page"] for item in report["pages"]] == [5]


def test_schema_caption(tmp_path: Path):
    root = _case_with_figures(tmp_path)
    report, err, code = rp.render_pages(root, "busdoc.pdf", figure="schema 1")
    assert code == 0 and err == ""
    assert [item["page"] for item in report["pages"]] == [3]


def test_diagramme_caption(tmp_path: Path):
    root = _case_with_figures(tmp_path)
    report, err, code = rp.render_pages(root, "busdoc.pdf", figure="diagramme 4")
    assert code == 0 and err == ""
    assert [item["page"] for item in report["pages"]] == [4]


def test_graphique_caption(tmp_path: Path):
    root = _case_with_figures(tmp_path)
    report, err, code = rp.render_pages(root, "busdoc.pdf", figure="graphique 5")
    assert code == 0 and err == ""
    assert [item["page"] for item in report["pages"]] == [6]


def test_pages_two_warns_when_figure_two_is_elsewhere(tmp_path: Path):
    root = _case_with_figures(tmp_path)
    report, err, code = rp.render_pages(root, "busdoc.pdf", "2")
    assert code == 0 and err == ""
    assert [item["page"] for item in report["pages"]] == [2]
    assert any("FIGURE" in warning and "p7" in warning for warning in report["warnings"])
    assert (root / "extracts" / "busdoc.pdf.p2.png").is_file()


def test_neither_pages_nor_figure_fails(tmp_path: Path):
    root = _case_with_figures(tmp_path)
    _, err, code = rp.render_pages(root, "busdoc.pdf")
    assert code == 2
    assert "figure" in err.casefold()
    assert list((root / "extracts").rglob("*.png")) == []


def test_mcp_wrapper_figure_locates_page(tmp_path: Path, monkeypatch):
    root = _case_with_figures(tmp_path)
    monkeypatch.chdir(root)
    text = mcp.doc_render_pages(file="busdoc.pdf", figure="2")
    assert "Pages rendues" in text
    assert "busdoc.pdf.p7.png" in text
    assert "p2.png" not in text
    assert (root / "extracts" / "busdoc.pdf.p7.png").is_file()
    assert "numero de figure" in text
