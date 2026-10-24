"""Règle unique Statut : première étiquette, « en cours » exact (reprise.py + plugin)."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from conftest import HOME

from test_reprise import load_reprise_module, make_case, run_reprise


def write_reprise_body(case: Path, nom: str, body: str) -> None:
    rep = case / "output" / "reprise"
    rep.mkdir(parents=True, exist_ok=True)
    (rep / f"{nom}.md").write_text(body, encoding="utf-8")


def mod():
    return load_reprise_module()


def test_statut_terminé_puis_ligne_libre_en_cours_de_relecture(tmp_path: Path):
    case = make_case(tmp_path)
    write_reprise_body(
        case,
        "x",
        "Statut : terminé\n\nTexte libre.\n\n- Statut : en cours de relecture\n",
    )
    m = mod()
    r = m.collect(case)[0]
    assert not m.in_progress(r)
    assert m.fold(r.statut).startswith("termine")


def test_statut_terminé_puis_deuxième_étiquette_en_cours(tmp_path: Path):
    case = make_case(tmp_path)
    write_reprise_body(
        case,
        "x",
        "Statut : terminé\n\n- Statut : en cours\n",
    )
    m = mod()
    r = m.collect(case)[0]
    assert not m.in_progress(r)


def test_statut_bold_colon_en_cours(tmp_path: Path):
    case = make_case(tmp_path)
    write_reprise_body(case, "x", "- **Statut :** en cours\n")
    m = mod()
    assert m.in_progress(m.collect(case)[0])


def test_statut_bold_label_en_cours(tmp_path: Path):
    case = make_case(tmp_path)
    write_reprise_body(case, "x", "**Statut** : en cours\n")
    m = mod()
    assert m.in_progress(m.collect(case)[0])


def test_statut_en_cours_avec_suffixe_pas_en_cours(tmp_path: Path):
    case = make_case(tmp_path)
    write_reprise_body(case, "x", "Statut : en cours (section 3)\n")
    m = mod()
    assert not m.in_progress(m.collect(case)[0])


def test_list_excludes_false_statut(tmp_path: Path):
    case = make_case(tmp_path)
    write_reprise_body(case, "x", "Statut : terminé\n- Statut : en cours\n")
    out = run_reprise(case, "--list")
    assert "Reprises en cours : 0" in out.stdout
