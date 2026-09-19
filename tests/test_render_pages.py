"""doc_render_pages rasterise uniquement les pages citees, sans muter l'extrait."""
from __future__ import annotations

import hashlib
import json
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
    _, err, code = rp.render_pages(root, "rapport_multipage.pdf", "1")
    assert code == 5
    assert dest.read_bytes() == b"not-a-png"
    report, _, code = rp.render_pages(root, "rapport_multipage.pdf", "1", force=True)
    assert code == 0 and report["pages"][0]["status"] == "ok"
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
