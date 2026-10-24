"""Valeurs de champs reprise : ne retirer que les marqueurs enveloppants."""
from __future__ import annotations

import os
from pathlib import Path

from test_reprise import make_case, run_reprise, write_livrable, write_reprise


def write_reprise_raw(case: Path, nom: str, body: str) -> Path:
    rep = case / "output" / "reprise"
    rep.mkdir(parents=True, exist_ok=True)
    path = rep / f"{nom}.md"
    path.write_text(body, encoding="utf-8")
    return path


def test_check_coherent_preserves_underscore_in_livrable_path(tmp_path: Path):
    case = make_case(tmp_path)
    sections = ["A", "B", "C", "D"]
    write_livrable(case, "output/note_srr.md", sections)
    write_reprise_raw(
        case,
        "note_srr",
        "\n".join(
            [
                "Reprise — note_srr",
                "Livrable : output/note_srr.md",
                "Statut : en cours",
                "",
                "Sections :",
                "- [x] A",
                "- [x] B",
                "- [x] C",
                "- [x] D",
                "",
                "Prochaine étape : fin",
            ]
        )
        + "\n",
    )
    out = run_reprise(case, "--check", "note_srr")
    assert out.returncode == 0
    assert "COHÉRENT" in out.stdout


def test_legacy_and_new_reprise_same_nom_single_list_entry(tmp_path: Path):
    case = make_case(tmp_path)
    sections = ["A", "B", "C", "D"]
    write_livrable(case, "output/note_srr.md", sections)
    (case / "output" / "REPRISE.md").write_text(
        "Livrable : output/note_srr.md\nStatut : en cours\n",
        encoding="utf-8",
    )
    write_reprise_raw(
        case,
        "note_srr",
        "\n".join(
            [
                "Livrable : output/note_srr.md",
                "Statut : en cours",
                "",
                "Sections :",
                "- [x] A",
                "- [x] B",
                "- [x] C",
                "- [x] D",
            ]
        )
        + "\n",
    )
    out = run_reprise(case, "--list")
    assert out.returncode == 0
    assert "Reprises en cours : 1" in out.stdout
    assert "REPRISE.md" not in out.stdout
    assert out.stdout.count("note_srr") == 1


def test_list_keeps_underscore_and_asterisk_in_prochaine_etape(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/p.md", ["A", "B", "C", "D"])
    prochaine = "relire section_2 *brouillon*"
    write_reprise(
        case,
        "p",
        "output/p.md",
        [(False, "A"), (False, "B"), (False, "C"), (False, "D")],
        prochaine=prochaine,
    )
    out = run_reprise(case, "--list")
    assert out.returncode == 0
    assert prochaine in out.stdout
