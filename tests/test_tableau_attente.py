"""Tableau — note terminée avec point en attente."""
from __future__ import annotations

from pathlib import Path

from test_tableau import _write_reprise, make_case, make_project, tableau


def _write_reprise_attente(case: Path, nom: str, body: str) -> None:
    rep = case / "output" / "reprise"
    rep.mkdir(parents=True, exist_ok=True)
    (rep / f"{nom}.md").write_text(body, encoding="utf-8")


def test_tableau_termine_avec_point_en_attente(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/a")
    body = (
        f"Livrable : output/toto.md\nStatut : terminé\nSections :\n"
        "- [x] S1\n- [x] S2\n\nEn attente :\n"
        "- [ ] p (2026-10-24)\n- [x] q (2026-10-24)\n"
    )
    _write_reprise_attente(case, "toto", body)
    out = tableau(project).stdout
    assert "rédaction en cours : toto 2/2 (1 en attente)" in out


def test_tableau_termine_tout_coche_pas_en_redaction(tmp_path: Path):
    """Garde-fou (passe déjà) : terminé, sections et attente cochées."""
    project = make_project(tmp_path)
    case = make_case(project, "activites/a")
    body = (
        "Livrable : output/done.md\nStatut : terminé\nSections :\n"
        "- [x] S1\n\nEn attente :\n- [x] q (2026-10-24)\n"
    )
    _write_reprise_attente(case, "done", body)
    out = tableau(project).stdout
    if "rédaction" in out:
        assert "done" not in out.split("rédaction", 1)[1]


def test_tableau_bug_case_decochee(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/a")
    _write_reprise(case, "toto", 1, 2, statut="terminé")
    out = tableau(project).stdout
    assert "rédaction en cours : toto 1/2" in out
