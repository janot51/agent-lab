"""Tests de production de livrables. On verifie le CONTENU du binaire produit,
pas seulement qu'un fichier existe."""
from __future__ import annotations

import json
import sys
import zlib
from pathlib import Path
from struct import pack

import pytest

from conftest import HOME, run_script

sys.path.insert(0, str(HOME / "scripts"))
import write_office as wo  # noqa: E402

MARKDOWN = HOME / "tests" / "fixtures" / "rapport_test.md"


def write(kind: str, args: list[str], cwd: Path):
    return run_script("write_office.py", [kind, *args], cwd)


def test_docx_keeps_structure_and_provenance(tmp_path: Path):
    import docx

    out = tmp_path / "out" / "pv.docx"
    result = write("docx", ["--in", str(MARKDOWN), "--out", str(out)], tmp_path)
    assert result.returncode == 0 and out.is_file()

    document = docx.Document(str(out))
    texts = [p.text for p in document.paragraphs]
    assert any("Procès-verbal" in t for t in texts), "accents perdus"
    assert len(document.tables) == 1
    table = document.tables[0]
    assert table.cell(0, 0).text == "Lambda (nm)"
    row = [table.cell(3, c).text for c in range(4)]
    assert row[0] == "905" and row[1] == "0,612", f"ligne desalignee : {row}"
    assert "write_office.py" in (document.core_properties.comments or "")


def test_docx_strip_anchors_removes_provenance_notes(tmp_path: Path):
    import docx

    with_anchor = tmp_path / "a.docx"
    without = tmp_path / "b.docx"
    write("docx", ["--in", str(MARKDOWN), "--out", str(with_anchor)], tmp_path)
    write("docx", ["--in", str(MARKDOWN), "--out", str(without), "--strip-anchors"], tmp_path)

    def texts(path: Path) -> str:
        return "\n".join(p.text for p in docx.Document(str(path)).paragraphs)

    assert "methode layout" in texts(with_anchor)
    assert "methode layout" not in texts(without)


def test_pdf_is_produced_locally_with_content(tmp_path: Path):
    """Aucune dependance systeme : ni LibreOffice, ni pandoc, ni service en ligne."""
    import pymupdf

    out = tmp_path / "pv.pdf"
    result = write("pdf", ["--in", str(MARKDOWN), "--out", str(out)], tmp_path)
    assert result.returncode == 0 and out.is_file()

    document = pymupdf.open(str(out))
    text = "\n".join(page.get_text() for page in document)
    assert "Procès-verbal" in text
    assert "0,612" in text
    assert "905" in text
    assert "write_office.py" in (document.metadata.get("producer") or "")
    document.close()


def test_title_is_not_duplicated(tmp_path: Path):
    """Un agent passe presque toujours --title alors que le Markdown a deja son
    titre de niveau 1."""
    import docx

    out = tmp_path / "t.docx"
    result = write(
        "docx", ["--in", str(MARKDOWN), "--out", str(out), "--title", "Mon titre"], tmp_path
    )
    assert "--title ignore" in result.stderr
    texts = [p.text for p in docx.Document(str(out)).paragraphs]
    assert "Mon titre" not in texts


def test_xlsx_from_json_coerces_numbers(tmp_path: Path):
    """Un nombre a virgule venu d'un extrait doit redevenir un nombre, sinon
    aucune formule ne fonctionne en aval."""
    from openpyxl import load_workbook

    spec = tmp_path / "spec.json"
    spec.write_text(
        json.dumps(
            {
                "sheets": [
                    {
                        "name": "resp",
                        "header": ["Lambda", "R"],
                        "rows": [[405, "0,185"], ["1 064", "0.487"]],
                        "number_formats": {"B": "0.000"},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "x.xlsx"
    assert write("xlsx", ["--in", str(spec), "--out", str(out)], tmp_path).returncode == 0

    sheet = load_workbook(out)["resp"]
    assert sheet["B2"].value == 0.185 and isinstance(sheet["B2"].value, float)
    assert sheet["A3"].value == 1064, "separateur de milliers non interprete"
    assert sheet["B2"].number_format == "0.000"
    assert sheet.freeze_panes == "A2"


def test_xlsx_from_csv_and_bom(tmp_path: Path):
    """PowerShell et le Bloc-notes ajoutent un BOM : un agent Windows en
    produira un tot ou tard."""
    from openpyxl import load_workbook

    source = tmp_path / "data.csv"
    source.write_bytes("\ufeffa;b\n1;2\n".encode("utf-8"))
    out = tmp_path / "c.xlsx"
    assert write("xlsx", ["--in", str(source), "--out", str(out)], tmp_path).returncode == 0
    sheet = load_workbook(out).active
    assert [c.value for c in sheet[1]] == ["a", "b"]
    assert [c.value for c in sheet[2]] == [1, 2]


def test_missing_input_exits_5(tmp_path: Path):
    result = write("docx", ["--in", "absent.md", "--out", str(tmp_path / "x.docx")], tmp_path)
    assert result.returncode == 5
    assert "entree introuvable" in result.stderr


def test_invalid_json_exits_5(tmp_path: Path):
    bad = tmp_path / "bad.json"
    bad.write_text("{ceci n'est pas du json", encoding="utf-8")
    result = write("xlsx", ["--in", str(bad), "--out", str(tmp_path / "x.xlsx")], tmp_path)
    assert result.returncode == 5


def test_parse_markdown_keeps_images_as_blocks():
    import sys

    sys.path.insert(0, str(HOME / "scripts"))
    import write_office as wo  # noqa: E402

    blocks = wo.parse_markdown(
        "# Titre\n\n![trame](sources/frame.png)\n\nSuite.\n", False
    )
    assert [b.kind for b in blocks] == ["heading", "image", "para"]
    assert blocks[1].src == "sources/frame.png"
    assert blocks[1].text == "trame"


PNG_1X1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
)


def _note_with_image(tmp_path: Path, href: str) -> Path:
    (tmp_path / "sources").mkdir(exist_ok=True)
    (tmp_path / "output").mkdir(exist_ok=True)
    (tmp_path / "sources" / "frame.png").write_bytes(PNG_1X1)
    md = tmp_path / "output" / "note.md"
    md.write_text(f"# Titre\n\n![trame]({href})\n\nSuite.\n", encoding="utf-8")
    return md


def test_docx_embeds_image_linked_from_case_root(tmp_path: Path):
    """Le lien sources/… dans output/*.md doit trouver le PNG a la racine."""
    import docx

    md = _note_with_image(tmp_path, "sources/frame.png")
    out = tmp_path / "output" / "note.docx"
    result = write("docx", ["--in", str(md), "--out", str(out)], tmp_path)
    assert result.returncode == 0, result.stderr
    document = docx.Document(str(out))
    assert len(document.inline_shapes) == 1
    texts = "\n".join(p.text for p in document.paragraphs)
    assert "image introuvable" not in texts
    assert "trame" in texts


def test_docx_embeds_image_linked_from_output_relative(tmp_path: Path):
    import docx

    md = _note_with_image(tmp_path, "../sources/frame.png")
    out = tmp_path / "output" / "note.docx"
    result = write("docx", ["--in", str(md), "--out", str(out)], tmp_path)
    assert result.returncode == 0, result.stderr
    assert len(docx.Document(str(out)).inline_shapes) == 1


def test_pdf_embeds_image_linked_from_case_root(tmp_path: Path):
    import pymupdf

    md = _note_with_image(tmp_path, "sources/frame.png")
    out = tmp_path / "output" / "note.pdf"
    result = write("pdf", ["--in", str(md), "--out", str(out)], tmp_path)
    assert result.returncode == 0, result.stderr
    document = pymupdf.open(str(out))
    images = [img for page in document for img in page.get_images()]
    document.close()
    assert images, "aucune image embarquee dans le PDF"


def test_missing_image_is_placeholder_not_failure(tmp_path: Path):
    import docx

    (tmp_path / "output").mkdir()
    md = tmp_path / "output" / "note.md"
    md.write_text("# Titre\n\n![x](sources/ghost.png)\n", encoding="utf-8")
    out = tmp_path / "output" / "note.docx"
    result = write("docx", ["--in", str(md), "--out", str(out)], tmp_path)
    assert result.returncode == 0, result.stderr
    document = docx.Document(str(out))
    texts = "\n".join(p.text for p in document.paragraphs)
    assert "image introuvable" in texts
    assert len(document.inline_shapes) == 0


def test_unescape_latex_arrows_and_ohm():
    text = wo.unescape_latex_markdown(
        "I2C $\\rightarrow$ RS485 et $120\\ \\Omega$."
    )
    assert "→" in text and "120 Ω" in text
    assert "$" not in text
    assert "\\rightarrow" not in text
    assert "\\Omega" not in text


def test_unescape_latex_skips_code_fence():
    raw = "voir `$\\rightarrow$` et\n```\n$\\Omega$\n```\n"
    text = wo.unescape_latex_markdown(raw)
    assert "`$\\rightarrow$`" in text
    assert "$\\Omega$" in text


def test_unescape_latex_scripts_and_mathrm():
    text = wo.unescape_latex_markdown(r"$\mathrm{I}^{2}\mathrm{C}$ et $10^{-6}$ A")
    assert "I²C" in text
    assert "10⁻⁶" in text


def test_docx_and_pdf_flatten_latex(tmp_path: Path):
    import docx
    import pymupdf

    md = tmp_path / "note.md"
    md.write_text(
        "# Note\n\n- Conversion : I2C $\\rightarrow$ RS485.\n"
        "- Terminaison : $120\\ \\Omega$.\n",
        encoding="utf-8",
    )
    docx_out = tmp_path / "note.docx"
    pdf_out = tmp_path / "note.pdf"
    assert write("docx", ["--in", str(md), "--out", str(docx_out)], tmp_path).returncode == 0
    assert write("pdf", ["--in", str(md), "--out", str(pdf_out)], tmp_path).returncode == 0
    texts = "\n".join(p.text for p in docx.Document(str(docx_out)).paragraphs)
    assert "I2C → RS485" in texts
    assert "120 Ω" in texts
    assert "\\rightarrow" not in texts
    pdf = pymupdf.open(str(pdf_out))
    pdf_text = "\n".join(page.get_text() for page in pdf)
    pdf.close()
    assert "→" in pdf_text and "Ω" in pdf_text
    assert "rightarrow" not in pdf_text


def test_materialize_math_leaves_simple_inline():
    text, store = wo.materialize_math(r"I2C $\rightarrow$ RS485")
    assert store == []
    assert r"$\rightarrow$" in text


def test_materialize_math_rasters_display_and_layout_inline():
    display, store = wo.materialize_math(
        r"$$\frac{\mathrm{NEP}}{\sqrt{\Delta f}}$$"
    )
    assert len(store) == 1
    assert store[0][:8] == b"\x89PNG\r\n\x1a\n"
    assert "agent-lab-math:0" in display
    inline, store2 = wo.materialize_math(r"voir $\frac{a}{b}$ ici")
    assert len(store2) == 1
    assert "@@MATH:0@@" in inline


def test_materialize_math_skips_code_fence():
    raw = "```\n$$\\frac{a}{b}$$\n```\n"
    text, store = wo.materialize_math(raw)
    assert store == []
    assert r"\frac{a}{b}" in text


def test_decode_tex_does_not_eat_left_as_leq():
    text = wo.decode_tex(r"\left(x-\mu\right)")
    assert "≤ft" not in text
    assert "\\left" not in text
    assert "x" in text and "μ" in text


def test_materialize_math_multiline_cfrac_and_pmatrix():
    multiline, store1 = wo.materialize_math(
        "$$\n"
        r"\frac{1}{\sqrt{2\pi}\,\sigma}\;"
        "\n"
        r"  \exp\!\left(-\frac{(x-\mu)^2}{2\sigma^2}\right)"
        "\n$$"
    )
    assert len(store1) == 1
    assert "agent-lab-math:0" in multiline
    cfrac, store2 = wo.materialize_math(r"$$\cfrac{a}{b}$$")
    assert len(store2) == 1
    pmatrix, store3 = wo.materialize_math(
        "$$\n"
        r"A = \begin{pmatrix}"
        "\n"
        r"a_{11} & a_{12} \\"
        "\n"
        r"a_{21} & a_{22}"
        "\n"
        r"\end{pmatrix}"
        "\n$$"
    )
    assert len(store3) == 1
    assert "agent-lab-math:0" in pmatrix
    aligned, store4 = wo.materialize_math(
        "$$\n"
        r"\left\{"
        "\n"
        r"\begin{aligned}"
        "\n"
        r"x &= 1 \\"
        "\n"
        r"y &= 2"
        "\n"
        r"\end{aligned}"
        "\n"
        r"\right."
        "\n$$"
    )
    assert len(store4) == 1


def test_docx_and_pdf_embed_display_math_without_rewriting_markdown(tmp_path: Path):
    import docx
    import pymupdf

    md = tmp_path / "nep.md"
    source = (
        "# NEP\n\n"
        "La bande $\\Delta f$ reste du texte.\n\n"
        "$$\\frac{\\mathrm{NEP}}{\\sqrt{\\Delta f}}$$\n"
    )
    md.write_text(source, encoding="utf-8")
    docx_out = tmp_path / "nep.docx"
    pdf_out = tmp_path / "nep.pdf"
    assert write("docx", ["--in", str(md), "--out", str(docx_out)], tmp_path).returncode == 0
    assert write("pdf", ["--in", str(md), "--out", str(pdf_out)], tmp_path).returncode == 0
    assert md.read_text(encoding="utf-8") == source
    assert len(docx.Document(str(docx_out)).inline_shapes) >= 1
    document = pymupdf.open(str(pdf_out))
    try:
        assert any(page.get_images() for page in document)
    finally:
        document.close()


def test_pdf_math_uses_word_point_size(tmp_path: Path):
    """Story affiche 1 px = 1 pt : sans width/height les PNG 200 dpi sont x2.8."""
    import pymupdf

    tex = r"\sum_{k=0}^{\infty}\frac{(-1)^k}{(2k+1)}=\frac{\pi}{4}"
    md = tmp_path / "m.md"
    md.write_text(f"# T\n\n$${tex}$$\n", encoding="utf-8")
    pdf_out = tmp_path / "m.pdf"
    assert write("pdf", ["--in", str(md), "--out", str(pdf_out)], tmp_path).returncode == 0
    png = wo.render_mathtext_png(tex, display=True)
    w_px, _ = wo._png_size(png)
    expected_w, _ = wo.png_box_pt(png)
    document = pymupdf.open(str(pdf_out))
    try:
        page = document[0]
        widths = [rect.width for image in page.get_images() for rect in page.get_image_rects(image)]
        assert widths, "aucune image dans le PDF"
        width = max(widths)
        assert w_px > expected_w + 20, "formule trop etroite pour detecter le bug 1px=1pt"
        assert width < w_px * 0.7, f"PDF encore en pixels bruts : {width:.1f} pt pour {w_px} px"
        assert abs(width - expected_w) < 12, f"{width:.1f} vs {expected_w:.1f} pt"
    finally:
        document.close()


def _tiny_png() -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return pack(">I", len(data)) + tag + data + pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"".join(b"\x00" + b"\xff\xff\xff" * 8 for _ in range(8))))
        + chunk(b"IEND", b"")
    )


def _with_mermaid_renderer(fn):
    previous = wo._MERMAID_RENDERER
    wo._MERMAID_RENDERER = fn
    try:
        yield
    finally:
        wo._MERMAID_RENDERER = previous


MERMAID_MD = (
    "# Note\n\n"
    "```mermaid\n"
    "flowchart LR\n"
    "  A[Debut] --> B[Fin]\n"
    "```\n"
)


def test_rasterize_skips_non_mermaid_fence():
    blocks = wo.parse_markdown("```python\nprint(1)\n```\n", strip_anchors=True)
    for _ in _with_mermaid_renderer(lambda src: (_ for _ in ()).throw(AssertionError(src))):
        wo.rasterize_mermaid(blocks)
    assert blocks[0].kind == "code"
    assert blocks[0].language == "python"
    assert "print(1)" in blocks[0].text


def test_docx_and_pdf_embed_mocked_mermaid(tmp_path: Path):
    import docx
    import pymupdf

    md = tmp_path / "note.md"
    md.write_text(MERMAID_MD, encoding="utf-8")
    png = _tiny_png()
    blocks = wo.parse_markdown(md.read_text(encoding="utf-8"), strip_anchors=True)
    for _ in _with_mermaid_renderer(lambda src: png):
        wo.rasterize_mermaid(blocks)
    assert any(b.kind == "image" and b.image_bytes == png for b in blocks)
    docx_out = tmp_path / "note.docx"
    pdf_out = tmp_path / "note.pdf"
    wo.write_docx(blocks, docx_out, "", None, md, tmp_path, [])
    wo.write_pdf(blocks, pdf_out, "", None, md, tmp_path, [])
    texts = "\n".join(p.text for p in docx.Document(str(docx_out)).paragraphs)
    assert "flowchart" not in texts
    assert docx.Document(str(docx_out)).inline_shapes
    document = pymupdf.open(str(pdf_out))
    try:
        images = [img for page in document for img in page.get_images()]
        pdf_text = "\n".join(page.get_text() for page in document)
    finally:
        document.close()
    assert images, "aucune image mermaid dans le PDF"
    assert "flowchart" not in pdf_text


def test_mermaid_renderer_failure_keeps_fence(tmp_path: Path):
    import docx

    md = tmp_path / "note.md"
    md.write_text(MERMAID_MD, encoding="utf-8")
    blocks = wo.parse_markdown(md.read_text(encoding="utf-8"), strip_anchors=True)

    def boom(_src: str) -> bytes | None:
        raise RuntimeError("rendu mermaid casse")

    for _ in _with_mermaid_renderer(boom):
        wo.rasterize_mermaid(blocks)
    assert any(b.kind == "code" and "flowchart" in b.text for b in blocks)
    out = tmp_path / "note.docx"
    wo.write_docx(blocks, out, "", None, md, tmp_path, [])
    texts = "\n".join(p.text for p in docx.Document(str(out)).paragraphs)
    assert "flowchart" in texts
    assert "Debut" in texts


def test_mermaid_real_flowchart_embeds(tmp_path: Path):
    import docx
    import pymupdf

    pytest.importorskip("playwright")
    if wo.probe_mermaid_browser() is None or not wo.MERMAID_JS.is_file():
        pytest.skip("navigateur mermaid absent")
    md = tmp_path / "note.md"
    md.write_text(MERMAID_MD, encoding="utf-8")
    docx_out = tmp_path / "note.docx"
    pdf_out = tmp_path / "note.pdf"
    assert write("docx", ["--in", str(md), "--out", str(docx_out)], tmp_path).returncode == 0
    assert write("pdf", ["--in", str(md), "--out", str(pdf_out)], tmp_path).returncode == 0
    texts = "\n".join(p.text for p in docx.Document(str(docx_out)).paragraphs)
    assert "flowchart" not in texts
    assert docx.Document(str(docx_out)).inline_shapes
    document = pymupdf.open(str(pdf_out))
    try:
        images = [img for page in document for img in page.get_images()]
        pdf_text = "\n".join(page.get_text() for page in document)
    finally:
        document.close()
    assert images
    assert "flowchart" not in pdf_text


def test_pdf_citation_adds_gotor_link(tmp_path: Path):
    import pymupdf

    for name in ("sources", "extracts", "output", "analysis"):
        (tmp_path / name).mkdir()
    pdf_src = tmp_path / "sources" / "spec.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "valeur de reference", fontsize=12)
    doc.save(pdf_src)
    doc.close()
    (tmp_path / "extracts" / "spec.pdf.md").write_text(
        "<!-- page:1 method:native -->\n\nvaleur de reference\n",
        encoding="utf-8",
    )
    md = tmp_path / "output" / "note.md"
    md.write_text(
        "# Note\n\nMesure 0,612 [../extracts/spec.pdf.md#page:1].\n",
        encoding="utf-8",
    )
    out = tmp_path / "output" / "note.pdf"
    result = write("pdf", ["--in", str(md), "--out", str(out)], tmp_path)
    assert result.returncode == 0
    document = pymupdf.open(str(out))
    links = []
    for page in document:
        links.extend(page.get_links())
    document.close()
    gotor = [link for link in links if link.get("kind") == pymupdf.LINK_GOTOR]
    assert gotor, links
    assert gotor[0]["file"].replace("\\", "/") == "../sources/spec.pdf"
    assert gotor[0]["page"] == 0


def _touch_pdf(path: Path) -> None:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "page", fontsize=12)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    doc.close()


def test_pdf_citation_links_survive_wrap_underscore_and_parens(tmp_path: Path):
    import pymupdf

    for name in ("sources", "extracts", "output", "analysis"):
        (tmp_path / name).mkdir()
    long_name = "W" * 90 + ".pdf"
    names = {
        "ECSS_A.pdf": 4,
        "ECSS_B.pdf": 5,
        "ECSS-E-ST-10C-Rev.1(15February2017).pdf": 7,
        long_name: 9,
    }
    for filename in names:
        _touch_pdf(tmp_path / "sources" / filename)
    prefix = "Phrase d'introduction assez longue pour couper la citation. " * 4
    md = tmp_path / "output" / "note.md"
    md.write_text(
        "# Note\n\n"
        "Paire [../extracts/ECSS_A.pdf.md#page:4][../extracts/ECSS_B.pdf.md#page:5].\n\n"
        "Parentheses [../extracts/ECSS-E-ST-10C-Rev.1(15February2017).pdf.md#page:7].\n\n"
        f"{prefix}[../extracts/{long_name}.md#page:9].\n",
        encoding="utf-8",
    )
    out = tmp_path / "output" / "note.pdf"
    result = write(
        "pdf",
        ["--in", str(md), "--out", str(out), "--cite-style", "chemin"],
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    document = pymupdf.open(str(out))
    try:
        text = "\n".join(page.get_text() for page in document)
        links = [link for page in document for link in page.get_links()]
    finally:
        document.close()
    assert "ECSS_A" in text and "ECSS_B" in text
    gotor = [link for link in links if link.get("kind") == pymupdf.LINK_GOTOR]
    found = {(link["file"].replace("\\", "/"), link["page"]) for link in gotor}
    assert ("../sources/ECSS_A.pdf", 3) in found
    assert ("../sources/ECSS_B.pdf", 4) in found
    assert ("../sources/ECSS-E-ST-10C-Rev.1(15February2017).pdf", 6) in found
    assert (f"../sources/{long_name}", 8) in found
    wrapped = [
        link["from"].y0
        for link in gotor
        if long_name in link["file"].replace("\\", "/")
    ]
    assert len({round(y, 0) for y in wrapped}) >= 2


def test_pdf_citation_link_with_spaces_in_path(tmp_path: Path):
    import pymupdf

    for name in ("sources", "extracts", "output", "analysis"):
        (tmp_path / name).mkdir()
    pdf_name = (
        "projet/1.Référence/020. DD/"
        "XIFU-DD-40000-00820-CNES Is2 XIFU DJD Vol6 Command Control.pdf"
    )
    pdf_path = tmp_path / "sources" / pdf_name
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    _touch_pdf(pdf_path)
    extract_rel = pdf_name + ".md"
    (tmp_path / "extracts" / extract_rel).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / "extracts" / extract_rel).write_text(
        "<!-- page:65 method:native -->\n",
        encoding="utf-8",
    )
    cite = (
        f"[../extracts/{extract_rel}#page:65]"
    )
    md = tmp_path / "output" / "note.md"
    md.write_text(f"Tension 5 V {cite}.\n", encoding="utf-8")
    out = tmp_path / "output" / "note.pdf"
    result = write("pdf", ["--in", str(md), "--out", str(out)], tmp_path)
    assert result.returncode == 0, result.stderr
    document = pymupdf.open(str(out))
    try:
        links = [link for page in document for link in page.get_links()]
    finally:
        document.close()
    gotor = [link for link in links if link.get("kind") == pymupdf.LINK_GOTOR]
    assert gotor
    target = gotor[0]["file"].replace("\\", "/")
    assert "Command%20Control.pdf" in target or "Command Control.pdf" in target
    assert gotor[0]["page"] == 64


def test_calcul_cite_keeps_underscore_without_link(tmp_path: Path):
    import pymupdf
    from docx import Document

    for name in ("sources", "extracts", "output", "analysis"):
        (tmp_path / name).mkdir()
    (tmp_path / "analysis" / "moyenne_responsivite.py").write_text(
        "print('moyenne')\n", encoding="utf-8"
    )
    md = tmp_path / "output" / "note.md"
    md.write_text(
        "Note_fit moyenne 0,425 A/W [../analysis/moyenne_responsivite.py#calcul].\n",
        encoding="utf-8",
    )
    out_pdf = tmp_path / "output" / "note.pdf"
    result = write("pdf", ["--in", str(md), "--out", str(out_pdf)], tmp_path)
    assert result.returncode == 0, result.stderr
    document = pymupdf.open(str(out_pdf))
    try:
        text = "\n".join(page.get_text() for page in document)
        links = [link for page in document for link in page.get_links()]
    finally:
        document.close()
    assert "moyenne_responsivite.py#calcul" in text
    gotor = [link for link in links if link.get("kind") == pymupdf.LINK_GOTOR]
    assert not any(".py" in (link.get("file") or "") for link in gotor)

    out_docx = tmp_path / "output" / "note.docx"
    result = write("docx", ["--in", str(md), "--out", str(out_docx)], tmp_path)
    assert result.returncode == 0
    docx = Document(str(out_docx))
    joined = "\n".join(p.text for p in docx.paragraphs)
    assert "moyenne_responsivite.py#calcul" in joined
    rels = docx.part.rels
    targets = [
        rels[r_id].target_ref
        for r_id in rels
        if rels[r_id].reltype.endswith("/hyperlink")
    ]
    assert not any(".py" in t for t in targets)


def test_docx_citation_hyperlink_opens_pdf_page(tmp_path: Path):
    from docx import Document

    for name in ("sources", "extracts", "output", "analysis"):
        (tmp_path / name).mkdir()
    pdf_src = tmp_path / "sources" / "spec.pdf"
    pdf_src.write_bytes(b"%PDF-1.4\n")
    (tmp_path / "extracts" / "spec.pdf.md").write_text(
        "<!-- page:1 method:native -->\n",
        encoding="utf-8",
    )
    md = tmp_path / "output" / "note.md"
    cite = "../extracts/spec.pdf.md#page:1"
    md.write_text(f"Mesure [../{cite}].\n", encoding="utf-8")
    out = tmp_path / "output" / "note.docx"
    result = write("docx", ["--in", str(md), "--out", str(out)], tmp_path)
    assert result.returncode == 0
    document = Document(str(out))
    rels = document.part.rels
    targets = [
        rels[r_id].target_ref.replace("\\", "/")
        for r_id in rels
        if rels[r_id].reltype.endswith("/hyperlink")
    ]
    assert targets == ["../sources/spec.pdf#page=1"]


def test_docx_citation_hyperlink_opens_source_docx(tmp_path: Path):
    from docx import Document

    for name in ("sources", "extracts", "output", "analysis"):
        (tmp_path / name).mkdir()
    rel = "0506-DRE_SRR_organisation_note_v1.1 (1).docx"
    src = tmp_path / "sources" / rel
    src.write_bytes(b"PK")
    (tmp_path / "extracts" / f"{rel}.md").write_text(
        "<!-- page:1 method:native -->\n",
        encoding="utf-8",
    )
    md = tmp_path / "output" / "note.md"
    md.write_text(
        f"Objet [../extracts/{rel}.md#page:1].\n",
        encoding="utf-8",
    )
    out = tmp_path / "output" / "note.docx"
    result = write("docx", ["--in", str(md), "--out", str(out)], tmp_path)
    assert result.returncode == 0, result.stderr
    document = Document(str(out))
    rels = document.part.rels
    targets = [
        rels[r_id].target_ref.replace("\\", "/")
        for r_id in rels
        if rels[r_id].reltype.endswith("/hyperlink")
    ]
    assert targets == [
        "../sources/0506-DRE_SRR_organisation_note_v1.1%20%281%29.docx"
    ]


def test_docx_pdf_link_encodes_parentheses_and_keeps_each_page(tmp_path: Path):
    from docx import Document

    for name in ("sources", "extracts", "output", "analysis"):
        (tmp_path / name).mkdir()
    filename = "ECSS-E-ST-10C-Rev.1(15February2017).pdf"
    (tmp_path / "sources" / filename).write_bytes(b"%PDF-1.4\n")
    (tmp_path / "extracts" / f"{filename}.md").write_text(
        "<!-- page:14 method:native -->\n<!-- page:22 method:native -->\n",
        encoding="utf-8",
    )
    md = tmp_path / "output" / "note.md"
    md.write_text(
        f"A [../extracts/{filename}.md#page:14].\n\n"
        f"B [../extracts/{filename}.md#page:22].\n",
        encoding="utf-8",
    )
    out = tmp_path / "output" / "note.docx"
    assert write("docx", ["--in", str(md), "--out", str(out)], tmp_path).returncode == 0
    document = Document(str(out))
    rels = document.part.rels
    targets = {
        rels[r_id].target_ref.replace("\\", "/")
        for r_id in rels
        if rels[r_id].reltype.endswith("/hyperlink")
    }
    stem = "ECSS-E-ST-10C-Rev.1%2815February2017%29.pdf"
    assert targets == {
        f"../sources/{stem}#page=14",
        f"../sources/{stem}#page=22",
    }


def test_align_fallback_does_not_fail(tmp_path: Path):
    md = tmp_path / "align.md"
    md.write_text(
        "# X\n\n$$\\begin{align}a &= b \\\\ c &= d\\end{align}$$\n",
        encoding="utf-8",
    )
    out = tmp_path / "align.docx"
    result = write("docx", ["--in", str(md), "--out", str(out)], tmp_path)
    assert result.returncode == 0
    assert out.is_file()


def _hyperlink_count(document) -> int:
    rels = document.part.rels
    return sum(1 for r_id in rels if rels[r_id].reltype.endswith("/hyperlink"))


def _setup_cite_case(tmp_path: Path) -> Path:
    import shutil

    root = HOME / "tests" / "fixtures" / "cite_render"
    case = tmp_path / "affaire"
    shutil.copytree(root, case)
    pdf = case / "sources" / "ECSS-M-ST-10-01C15November2008.pdf"
    pdf.parent.mkdir(parents=True, exist_ok=True)
    import pymupdf

    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "ref", fontsize=12)
    doc.save(pdf)
    doc.close()
    spec = case / "sources" / "spec_courte.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "spec", fontsize=12)
    doc.save(spec)
    doc.close()
    return case


def test_docx_citation_numbered_label_and_screentip(tmp_path: Path):
    from docx import Document

    case = _setup_cite_case(tmp_path)
    md = case / "output" / "chiffres.md"
    out = case / "output" / "chiffres.docx"
    assert write("docx", ["--in", str(md), "--out", str(out)], case).returncode == 0
    document = Document(str(out))
    text = "\n".join(p.text for p in document.paragraphs)
    assert "[1 p.12]" in text
    hyperlinks = document.part.element.body.findall(
        ".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}hyperlink"
    )
    assert any(node.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tooltip") for node in hyperlinks)


def test_docx_screentip_max_255(tmp_path: Path):
    from docx import Document

    case = _setup_cite_case(tmp_path)
    long_body = "Mot " + ("long " * 80) + "0,612 fin."
    extract = case / "extracts" / "ECSS-M-ST-10-01C15November2008.pdf.md"
    extract.write_text(
        "<!-- page:12 method:native -->\n\n" + long_body + "\n",
        encoding="utf-8",
    )
    md = case / "output" / "one.md"
    md.write_text("Valeur 0,612 [../extracts/ECSS-M-ST-10-01C15November2008.pdf.md#page:12].\n", encoding="utf-8")
    out = case / "output" / "one.docx"
    assert write("docx", ["--in", str(md), "--out", str(out)], case).returncode == 0
    document = Document(str(out))
    hyperlinks = document.part.element.body.findall(
        ".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}hyperlink"
    )
    tips = [
        node.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tooltip")
        for node in hyperlinks
    ]
    tips = [t for t in tips if t]
    assert tips and all(len(t) <= 255 for t in tips)


def test_docx_sources_table_path_is_plain_text(tmp_path: Path):
    from docx import Document

    case = _setup_cite_case(tmp_path)
    md = case / "output" / "chiffres.md"
    out = case / "output" / "chiffres.docx"
    assert write("docx", ["--in", str(md), "--out", str(out)], case).returncode == 0
    document = Document(str(out))
    cite_links = _hyperlink_count(document)
    assert 2 <= cite_links <= 3
    sources_table = next(
        table
        for table in document.tables
        if table.cell(0, 0).text.strip() == "N°"
    )
    headers = [cell.text for cell in sources_table.rows[0].cells]
    assert headers == [
        "N°", "Document", "Titre / édition / date", "Page", "Méthode", "Statut", "Chemin",
    ]
    path_cell = sources_table.cell(1, headers.index("Chemin")).text
    assert "extracts/" in path_cell
    rels = document.part.rels
    targets = [
        rels[r_id].target_ref.replace("\\", "/")
        for r_id in rels
        if rels[r_id].reltype.endswith("/hyperlink")
    ]
    assert not any(target.endswith(".md") for target in targets)


def test_docx_sources_title_from_pdf_metadata(tmp_path: Path):
    from docx import Document
    import pymupdf

    case = _setup_cite_case(tmp_path)
    pdf = case / "sources" / "ECSS-M-ST-10-01C15November2008.pdf"
    doc = pymupdf.open(str(pdf))
    doc.set_metadata({"title": "Titre PDF fixture"})
    doc.saveIncr()
    doc.close()
    md = case / "output" / "chiffres.md"
    out = case / "output" / "chiffres.docx"
    assert write("docx", ["--in", str(md), "--out", str(out)], case).returncode == 0
    document = Document(str(out))
    table = document.tables[-1]
    assert "Titre PDF fixture" in table.cell(1, 2).text


def test_docx_adjacent_citations_keep_brackets(tmp_path: Path):
    from docx import Document

    case = _setup_cite_case(tmp_path)
    md = case / "output" / "pair.md"
    md.write_text(
        "Paire [../extracts/ECSS-M-ST-10-01C15November2008.pdf.md#page:12]"
        "[../extracts/spec_courte.pdf.md#page:1].\n",
        encoding="utf-8",
    )
    out = case / "output" / "pair.docx"
    assert write("docx", ["--in", str(md), "--out", str(out)], case).returncode == 0
    document = Document(str(out))
    text = document.paragraphs[0].text
    assert "[1 p.12]" in text and "[2 p.1]" in text


def test_docx_cite_style_chemin_keeps_old_label(tmp_path: Path):
    from docx import Document

    case = _setup_cite_case(tmp_path)
    md = case / "output" / "chiffres.md"
    out = case / "output" / "chiffres.docx"
    assert (
        write(
            "docx",
            ["--in", str(md), "--out", str(out), "--cite-style", "chemin"],
            case,
        ).returncode
        == 0
    )
    document = Document(str(out))
    text = "\n".join(p.text for p in document.paragraphs)
    assert "[1 p.12]" not in text
    assert "../extracts/ECSS-M-ST-10-01C15November2008.pdf.md#page:12" in text


def _bracket_citation_note(case: Path) -> Path:
    (case / "analysis").mkdir(exist_ok=True)
    (case / "analysis" / "calc.py").write_text("print(1)\n", encoding="utf-8")
    md = case / "output" / "brackets.md"
    md.write_text(
        "Calcul 3,5 [../analysis/calc.py#calcul] puis [../extracts/spec_courte.pdf.md#page:1].\n\n"
        "Legacy [../../extracts/spec_courte.pdf.md#page:1] fin.\n",
        encoding="utf-8",
    )
    return md


def test_docx_chemin_preserves_bracketed_citation_text(tmp_path: Path):
    from docx import Document

    case = _setup_cite_case(tmp_path)
    md = _bracket_citation_note(case)
    out = case / "output" / "brackets.docx"
    assert (
        write(
            "docx",
            ["--in", str(md), "--out", str(out), "--cite-style", "chemin"],
            case,
        ).returncode
        == 0
    )
    document = Document(str(out))
    expected = [line for line in md.read_text(encoding="utf-8").splitlines() if line.strip()]
    got = [p.text for p in document.paragraphs if p.text.strip()]
    assert got == expected


def test_docx_numero_keeps_brackets_on_calcul_and_legacy(tmp_path: Path):
    from docx import Document

    case = _setup_cite_case(tmp_path)
    md = _bracket_citation_note(case)
    out = case / "output" / "brackets.docx"
    assert write("docx", ["--in", str(md), "--out", str(out)], case).returncode == 0
    document = Document(str(out))
    joined = "\n".join(p.text for p in document.paragraphs)
    assert "[../analysis/calc.py#calcul]" in joined
    assert "[../../extracts/spec_courte.pdf.md#page:1]" in joined


def test_docx_no_links_keeps_old_label(tmp_path: Path):
    from docx import Document

    case = _setup_cite_case(tmp_path)
    md = case / "output" / "chiffres.md"
    out = case / "output" / "chiffres.docx"
    assert write("docx", ["--in", str(md), "--out", str(out), "--no-links"], case).returncode == 0
    document = Document(str(out))
    assert _hyperlink_count(document) == 0
    text = "\n".join(p.text for p in document.paragraphs)
    assert "[1 p.12]" not in text


def _numero_long_name_pdf_case(tmp_path: Path) -> tuple[Path, Path, str]:
    for name in ("sources", "extracts", "output", "analysis"):
        (tmp_path / name).mkdir()
    long_name = "W" * 90 + ".pdf"
    names = {
        "ECSS_A.pdf": 4,
        "ECSS_B.pdf": 5,
        "ECSS-E-ST-10C-Rev.1(15February2017).pdf": 7,
        long_name: 9,
    }
    for filename in names:
        _touch_pdf(tmp_path / "sources" / filename)
    prefix = "Phrase d'introduction assez longue pour couper la citation. " * 4
    md = tmp_path / "output" / "note.md"
    md.write_text(
        "# Note\n\n"
        "Paire [../extracts/ECSS_A.pdf.md#page:4][../extracts/ECSS_B.pdf.md#page:5].\n\n"
        "Parentheses [../extracts/ECSS-E-ST-10C-Rev.1(15February2017).pdf.md#page:7].\n\n"
        f"{prefix}[../extracts/{long_name}.md#page:9].\n",
        encoding="utf-8",
    )
    out = tmp_path / "output" / "note.pdf"
    return md, out, long_name


def _numero_long_name_gotor_set(long_name: str) -> set[tuple[str, int]]:
    return {
        ("../sources/ECSS_A.pdf", 3),
        ("../sources/ECSS_B.pdf", 4),
        ("../sources/ECSS-E-ST-10C-Rev.1(15February2017).pdf", 6),
        (f"../sources/{long_name}", 8),
    }


def test_pdf_sources_table_keeps_columns_with_long_document_name(tmp_path: Path):
    import pymupdf

    _md, out, long_name = _numero_long_name_pdf_case(tmp_path)
    result = write("pdf", ["--in", str(_md), "--out", str(out)], tmp_path)
    assert result.returncode == 0, result.stderr
    document = pymupdf.open(str(out))
    try:
        text = "\n".join(page.get_text() for page in document)
        links = [link for page in document for link in page.get_links()]
    finally:
        document.close()
    flat = text.replace("\n", " ")
    for heading in ("N°", "Document", "Page", "Méthode", "Statut", "Chemin"):
        assert heading in flat, heading
    assert "extracts/ECSS_A.pdf.md" in text
    gotor = [link for link in links if link.get("kind") == pymupdf.LINK_GOTOR]
    found = {(link["file"].replace("\\", "/"), link["page"]) for link in gotor}
    assert found == _numero_long_name_gotor_set(long_name)


def test_pdf_citation_links_numero_style(tmp_path: Path):
    import pymupdf

    md, out, long_name = _numero_long_name_pdf_case(tmp_path)
    result = write("pdf", ["--in", str(md), "--out", str(out)], tmp_path)
    assert result.returncode == 0, result.stderr
    document = pymupdf.open(str(out))
    try:
        text = "\n".join(page.get_text() for page in document)
        links = [link for page in document for link in page.get_links()]
    finally:
        document.close()
    assert "[1 p.4]" in text and "[2 p.5]" in text
    assert "extracts/ECSS_A.pdf.md" in text
    gotor = [link for link in links if link.get("kind") == pymupdf.LINK_GOTOR]
    found = {(link["file"].replace("\\", "/"), link["page"]) for link in gotor}
    assert found == _numero_long_name_gotor_set(long_name)


def test_pdf_sources_table_adds_no_link(tmp_path: Path):
    import pymupdf

    case = _setup_cite_case(tmp_path)
    md = case / "output" / "chiffres.md"
    out = case / "output" / "chiffres.pdf"
    assert write("pdf", ["--in", str(md), "--out", str(out)], case).returncode == 0
    document = pymupdf.open(str(out))
    try:
        gotor = [
            link
            for page in document
            for link in page.get_links()
            if link.get("kind") == pymupdf.LINK_GOTOR
        ]
        text = "\n".join(page.get_text() for page in document)
    finally:
        document.close()
    assert "Sources" in text
    assert len(gotor) == 3


def test_pdf_cite_style_chemin_keeps_old_text(tmp_path: Path):
    import pymupdf

    case = _setup_cite_case(tmp_path)
    md = case / "output" / "chiffres.md"
    out = case / "output" / "chiffres.pdf"
    assert (
        write(
            "pdf",
            ["--in", str(md), "--out", str(out), "--cite-style", "chemin"],
            case,
        ).returncode
        == 0
    )
    document = pymupdf.open(str(out))
    try:
        text = "\n".join(page.get_text() for page in document)
    finally:
        document.close()
    assert "[1 p.12]" not in text
    assert "ECSS-M-ST-10-01C15November2008.pdf.md#page:12" in text.replace(" ", "")


def test_write_office_reprise_keeps_path_rendering(tmp_path: Path):
    import pymupdf
    from docx import Document

    case = _setup_cite_case(tmp_path)
    for rel in ("output/reprise/suivi.md", "output/REPRISE.md"):
        md = case / rel
        docx_out = case / (rel.replace(".md", ".docx"))
        pdf_out = case / (rel.replace(".md", ".pdf"))
        assert write("docx", ["--in", str(md), "--out", str(docx_out)], case).returncode == 0
        assert write("pdf", ["--in", str(md), "--out", str(pdf_out)], case).returncode == 0
        document = Document(str(docx_out))
        assert "[1 p." not in "\n".join(p.text for p in document.paragraphs)
        assert "Sources" not in "\n".join(p.text for p in document.paragraphs)
        pdf = pymupdf.open(str(pdf_out))
        try:
            text = "\n".join(page.get_text() for page in pdf)
        finally:
            pdf.close()
        assert "[1 p." not in text
        assert "Sources" not in text


def _methods_note(case: Path, *, with_block: bool = False) -> Path:
    md = case / "output" / "methodes.md"
    md.write_text(
        "# Note\n\n"
        "Ratio 0.612 [../extracts/ECSS-M-ST-10-01C15November2008.pdf.md#page:12].\n\n"
        "Vue [../extracts/ECSS-M-ST-10-01C15November2008.pdf.md#page:14].\n",
        encoding="utf-8",
    )
    if with_block:
        assert run_script(
            "sources_table.py", ["--file", "output/methodes.md", "--root", ".", "--write"], case
        ).returncode == 0
    return md


def test_docx_sources_rows_method_status_legend_and_asterisk(tmp_path: Path):
    from docx import Document

    case = _setup_cite_case(tmp_path)
    md = _methods_note(case)
    out = case / "output" / "methodes.docx"
    assert write("docx", ["--in", str(md), "--out", str(out)], case).returncode == 0
    document = Document(str(out))
    text = "\n".join(p.text for p in document.paragraphs)
    assert "[1 p.12]" in text and "[1 p.14*]" in text
    assert "[1 p.12*]" not in text
    table = next(t for t in document.tables if t.cell(0, 0).text.strip() == "N°")
    rows = [[cell.text for cell in row.cells] for row in table.rows[1:]]
    assert [(r[0], r[3], r[4], r[5]) for r in rows] == [
        ("1", "12", "native", "fiable"),
        ("1", "14", "vlm", "à confirmer"),
    ]
    assert rows[0][6].endswith("ECSS-M-ST-10-01C15November2008.pdf.md")
    assert rows[1][6] == ""
    assert "Légende" in text
    assert "native : texte lu directement dans le PDF, fiable" in text
    assert "vlm : page lue par un modèle de vision, à confirmer sur la source" in text
    assert "* après un numéro de citation" in text
    assert "Traçabilité" not in text


def test_pdf_sources_rows_method_status_legend_and_asterisk(tmp_path: Path):
    import pymupdf

    case = _setup_cite_case(tmp_path)
    md = _methods_note(case)
    out = case / "output" / "methodes.pdf"
    assert write("pdf", ["--in", str(md), "--out", str(out)], case).returncode == 0
    document = pymupdf.open(str(out))
    try:
        flat = " ".join(page.get_text() for page in document).replace("\n", " ")
    finally:
        document.close()
    flat = flat.replace("\ufb01", "fi")  # ligature fi du PDF
    assert "[1 p.12]" in flat and "[1 p.14*]" in flat
    for needle in ("Méthode", "Statut", "à confirmer", "Légende", "modèle de vision", "* après un numéro"):
        assert needle in flat, needle
    assert "Traçabilité" not in flat


def test_export_ignores_generated_sources_block_and_keeps_markdown(tmp_path: Path):
    import pymupdf
    from docx import Document

    case = _setup_cite_case(tmp_path)
    md = _methods_note(case, with_block=True)
    before = md.read_bytes()
    assert b"agent-lab:sources debut" in before
    docx_out = case / "output" / "methodes.docx"
    pdf_out = case / "output" / "methodes.pdf"
    assert write("docx", ["--in", str(md), "--out", str(docx_out), "--trace"], case).returncode == 0
    assert write("pdf", ["--in", str(md), "--out", str(pdf_out), "--trace"], case).returncode == 0
    assert md.read_bytes() == before
    document = Document(str(docx_out))
    text = "\n".join(p.text for p in document.paragraphs)
    cells = "\n".join(c.text for t in document.tables for r in t.rows for c in r.cells)
    assert "Sources et méthodes d'extraction" not in text + cells
    assert "agent-lab:sources" not in text + cells
    assert sum(1 for t in document.tables if t.cell(0, 0).text.strip() == "N°") == 1
    pdf = pymupdf.open(str(pdf_out))
    try:
        flat = " ".join(page.get_text() for page in pdf)
    finally:
        pdf.close()
    assert "Sources et méthodes d" not in flat
    assert "Traçabilité" in text and "Traçabilité" in flat


def test_trace_annex_lists_document_trace(tmp_path: Path):
    import hashlib
    import json as _json

    from docx import Document

    case = _setup_cite_case(tmp_path)
    source = case / "sources" / "ECSS-M-ST-10-01C15November2008.pdf"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    (case / "extracts" / "ECSS-M-ST-10-01C15November2008.pdf.meta.json").write_text(
        _json.dumps(
            {
                "source": "ECSS-M-ST-10-01C15November2008.pdf",
                "sha256": digest,
                "extracted_at": "2026-10-30T10:00:00+01:00",
                "extractor": "extract.py 2.0.1",
            }
        ),
        encoding="utf-8",
    )
    md = _methods_note(case)
    out = case / "output" / "methodes.docx"
    assert write("docx", ["--in", str(md), "--out", str(out), "--trace"], case).returncode == 0
    text = "\n".join(p.text for p in Document(str(out)).paragraphs)
    assert "Traçabilité" in text
    assert f"source sha {digest[:8]}, extrait le 2026-10-30, extract.py 2.0.1" in text
    assert "Pages citées par méthode : native 1, vlm 1" in text
    assert "Citations non résolues : aucune" in text
