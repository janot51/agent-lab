"""Tests de production de livrables. On verifie le CONTENU du binaire produit,
pas seulement qu'un fichier existe."""
from __future__ import annotations

import json
from pathlib import Path

from conftest import HOME, run_script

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
