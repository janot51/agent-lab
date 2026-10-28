"""Un fichier a la racine attend le mot range. L'outil ne le deplace pas."""
from __future__ import annotations

import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "mcp"))

import agent_lab_doc as mcp  # noqa: E402


def test_case_init_names_root_files_and_does_not_move(tmp_path: Path):
    case = tmp_path / "affaire"
    case.mkdir()
    pdf = case / "rapport.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    image = case / "schema.png"
    image.write_bytes(b"\x89PNG")

    text = mcp.case_init(case_dir=str(case), case_name="essai")

    assert pdf.is_file()
    assert image.is_file()
    assert not (case / "sources" / "rapport.pdf").exists()
    assert "A la racine, pour sources/ : rapport.pdf" in text
    assert "A la racine, pour sources/images/ : schema.png" in text
    assert "Tu ne copies pas ces fichiers" in text
    assert "Puis il ecrit : range." in text
    assert "Pas de doc_inventory dans ce tour." in text
    assert "feu vert" not in text
    assert "sans ton accord" not in text
    assert (case / "sources").is_dir()


def test_doc_inventory_on_empty_sources_waits_for_range(tmp_path: Path):
    case = tmp_path / "affaire"
    (case / "sources").mkdir(parents=True)
    pdf = case / "rapport.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    text = mcp.doc_inventory(case_dir=str(case))

    assert pdf.is_file()
    assert "Aucune source trouvee" in text
    assert "rapport.pdf" in text
    assert "Tu ne copies pas ces fichiers" in text
    assert "Puis il ecrit : range." in text
    assert "sans accord" not in text
    assert "relancer" not in text


def test_doc_inventory_names_files_left_at_root(tmp_path: Path):
    case = tmp_path / "affaire"
    (case / "sources").mkdir(parents=True)
    (case / "sources" / "note.txt").write_text("bonjour\n", encoding="utf-8")
    left = case / "laisse.pdf"
    left.write_bytes(b"%PDF-1.4")

    text = mcp.doc_inventory(case_dir=str(case))

    assert left.is_file()
    assert "note.txt" in text
    assert "Encore a la racine (hors inventaire, ne pas redemander) : laisse.pdf" in text
    assert "Puis il ecrit : range." not in text
    assert "Pas de doc_inventory dans ce tour." not in text


def test_clean_root_goes_straight_to_inventory(tmp_path: Path):
    case = tmp_path / "affaire"
    case.mkdir()

    text = mcp.case_init(case_dir=str(case))

    assert "Prochaine etape : doc_inventory." in text
    assert "ecris : range" not in text
