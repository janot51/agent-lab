"""doc_write_* doit accepter le Markdown en argument : plan n'a pas write."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "mcp"))

import agent_lab_doc as mcp  # noqa: E402


def test_inline_markdown_is_written_under_output(tmp_path: Path):
    (tmp_path / "output").mkdir()
    path, err = mcp.stage_markdown(
        tmp_path, "", "# PV\n\nHello\n", "output/pv.docx"
    )
    assert err == ""
    assert path == "output/pv.md"
    assert (tmp_path / "output" / "pv.md").read_text(encoding="utf-8").startswith("# PV")


def test_stage_markdown_rewrites_root_image_links_under_output(tmp_path: Path):
    (tmp_path / "output").mkdir()
    path, err = mcp.stage_markdown(
        tmp_path,
        "",
        "# PV\n\n![a](sources/x.png)\n![b](extracts/p.pdf.p2.png)\n",
        "output/pv.docx",
    )
    assert err == "" and path == "output/pv.md"
    text = (tmp_path / "output" / "pv.md").read_text(encoding="utf-8")
    assert "![a](../sources/x.png)" in text
    assert "![b](../extracts/p.pdf.p2.png)" in text
    assert "![a](sources/x.png)" not in text


def test_stage_markdown_does_not_double_prefix(tmp_path: Path):
    (tmp_path / "output").mkdir()
    _, err = mcp.stage_markdown(
        tmp_path, "", "![a](../sources/x.png)\n", "output/pv.docx"
    )
    assert err == ""
    text = (tmp_path / "output" / "pv.md").read_text(encoding="utf-8")
    assert "![a](../sources/x.png)" in text
    assert "../../" not in text


def test_stage_markdown_rewrites_existing_output_file(tmp_path: Path):
    (tmp_path / "output").mkdir()
    md = tmp_path / "output" / "pv.md"
    md.write_text("![a](sources/x.png)\n", encoding="utf-8")
    path, err = mcp.stage_markdown(tmp_path, "output/pv.md", "", "output/pv.docx")
    assert err == "" and path == "output/pv.md"
    assert "![a](../sources/x.png)" in md.read_text(encoding="utf-8")


def test_inline_markdown_does_not_overwrite_existing_output_file(tmp_path: Path):
    """Le .md valide sur disque fait foi : un texte retape ne l'ecrase pas."""
    (tmp_path / "output").mkdir()
    md = tmp_path / "output" / "pv.md"
    md.write_text("# PV valide\n\n![a](sources/x.png)\n", encoding="utf-8")
    path, err = mcp.stage_markdown(
        tmp_path, "", "# PV retape\n", "output/pv.docx"
    )
    assert err == "" and path == "output/pv.md"
    text = md.read_text(encoding="utf-8")
    assert text.startswith("# PV valide")
    assert "![a](../sources/x.png)" in text


def test_extracts_draft_is_rejected(tmp_path: Path):
    (tmp_path / "extracts").mkdir()
    (tmp_path / "extracts" / "pv.md").write_text("# no\n", encoding="utf-8")
    path, err = mcp.stage_markdown(
        tmp_path, "extracts/pv.md", "", "output/pv.docx"
    )
    assert path == ""
    assert "extracts" in err.lower() or "markdown=" in err


def test_doc_write_docx_passes_no_links(tmp_path: Path, monkeypatch):
    (tmp_path / "output").mkdir()
    seen: list[list[str]] = []

    def fake_run(name: str, args: list[str], cwd: Path):
        seen.append(list(args))
        return 0, "", ""

    monkeypatch.setattr(mcp, "run_script", fake_run)
    mcp.doc_write_docx(
        out_path="output/pv.docx",
        markdown="# PV\n",
        links="false",
        case_dir=str(tmp_path),
    )
    assert seen and "--no-links" in seen[0]


def test_doc_write_pdf_passes_no_links_for_non(tmp_path: Path, monkeypatch):
    (tmp_path / "output").mkdir()
    seen: list[list[str]] = []

    def fake_run(name: str, args: list[str], cwd: Path):
        seen.append(list(args))
        return 0, "", ""

    monkeypatch.setattr(mcp, "run_script", fake_run)
    mcp.doc_write_pdf(
        out_path="output/pv.pdf",
        markdown="# PV\n",
        links="non",
        case_dir=str(tmp_path),
    )
    assert seen and "--no-links" in seen[0]


@pytest.mark.parametrize("links", ("false", "0", "non", "no", "off", "FALSE"))
@pytest.mark.parametrize(
    "writer,out_path",
    (
        ("docx", "output/pv.docx"),
        ("pdf", "output/pv.pdf"),
    ),
)
def test_doc_write_passes_no_links_for_disabled_values(
    tmp_path: Path, monkeypatch, links: str, writer: str, out_path: str
):
    (tmp_path / "output").mkdir()
    seen: list[list[str]] = []

    def fake_run(name: str, args: list[str], cwd: Path):
        seen.append(list(args))
        return 0, "", ""

    monkeypatch.setattr(mcp, "run_script", fake_run)
    if writer == "docx":
        mcp.doc_write_docx(
            out_path=out_path,
            markdown="# PV\n",
            links=links,
            case_dir=str(tmp_path),
        )
    else:
        mcp.doc_write_pdf(
            out_path=out_path,
            markdown="# PV\n",
            links=links,
            case_dir=str(tmp_path),
        )
    assert seen and "--no-links" in seen[0]


@pytest.mark.parametrize(
    "writer,out_path",
    (
        ("docx", "output/pv.docx"),
        ("pdf", "output/pv.pdf"),
    ),
)
def test_doc_write_keeps_links_when_enabled(
    tmp_path: Path, monkeypatch, writer: str, out_path: str
):
    (tmp_path / "output").mkdir()
    seen: list[list[str]] = []

    def fake_run(name: str, args: list[str], cwd: Path):
        seen.append(list(args))
        return 0, "", ""

    monkeypatch.setattr(mcp, "run_script", fake_run)
    if writer == "docx":
        mcp.doc_write_docx(
            out_path=out_path,
            markdown="# PV\n",
            links="true",
            case_dir=str(tmp_path),
        )
    else:
        mcp.doc_write_pdf(
            out_path=out_path,
            markdown="# PV\n",
            links="true",
            case_dir=str(tmp_path),
        )
    assert seen and "--no-links" not in seen[0]


def test_missing_output_md_points_to_markdown_arg(tmp_path: Path):
    (tmp_path / "output").mkdir()
    path, err = mcp.stage_markdown(
        tmp_path, "output/pv.md", "", "output/pv.docx"
    )
    assert path == ""
    assert "markdown=" in err
    assert "extracts/pv.md" in err
