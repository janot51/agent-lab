"""Tableau de bord projet (scripts/tableau.py)."""
from __future__ import annotations

import json
from pathlib import Path

from conftest import run_script


def make_project(tmp_path: Path, name: str = "labo") -> Path:
    project = tmp_path / name
    project.mkdir(parents=True)
    (project / "projet.json").write_text(
        json.dumps(
            {
                "roles": {
                    "reference": ["reference"],
                    "sujets": ["sujets"],
                    "activites": ["activites"],
                    "pilotage": ["pilotage"],
                }
            }
        ),
        encoding="utf-8",
    )
    return project


def make_case(root: Path, rel: str) -> Path:
    case = root / rel
    for folder in ("sources", "extracts", "output", "analysis"):
        (case / folder).mkdir(parents=True, exist_ok=True)
    (case / "NOTES.md").write_text("# NOTES\n\n## Points ouverts\n\n", encoding="utf-8")
    return case


def tableau(cwd: Path, *args: str):
    return run_script("tableau.py", ["--root", ".", *args], cwd)


def test_no_project_exits_3(tmp_path: Path):
    case = make_case(tmp_path, "orpheline")
    result = tableau(case)
    assert result.returncode == 3
    assert "PROJET ABSENT — pas de tableau" in result.stderr


def test_stdout_without_write(tmp_path: Path):
    project = make_project(tmp_path)
    make_case(project, "activites/a")
    result = tableau(project)
    assert result.returncode == 0
    assert "# TABLEAU" in result.stdout
    assert not (project / "TABLEAU.md").is_file()


def test_write_creates_tableau_md(tmp_path: Path):
    project = make_project(tmp_path)
    make_case(project, "activites/a")
    result = tableau(project, "--write", "--now", "2026-06-15T10:00:00Z")
    assert result.returncode == 0
    text = (project / "TABLEAU.md").read_text(encoding="utf-8")
    assert text == result.stdout
    assert "Généré le 2026-06-15 12:00 (Europe/Paris)." in text


def test_citations_note_exact(tmp_path: Path):
    project = make_project(tmp_path)
    make_case(project, "activites/a")
    result = tableau(project)
    phrase = "Contrôle des citations : jamais lancé automatiquement, à lancer par /qa"
    assert phrase in result.stdout


def test_refuses_write_when_sources_in_path(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/a")
    inside = case / "sources" / "nested"
    inside.mkdir(parents=True)
    result = tableau(inside, "--write")
    assert result.returncode == 2
    assert "sources" in result.stderr.casefold()
    assert not (project / "TABLEAU.md").is_file()


def test_skips_nested_case(tmp_path: Path):
    project = make_project(tmp_path)
    outer = make_case(project, "activites/outer")
    make_case(outer / "sources", "inner")
    result = tableau(project)
    assert "### activites/outer" in result.stdout
    assert "### sources/inner" not in result.stdout


def test_caps_at_fifty_cases(tmp_path: Path):
    project = make_project(tmp_path)
    for index in range(55):
        make_case(project, f"activites/c{index:02d}")
    result = tableau(project)
    assert result.returncode == 0
    assert " / 55)" in result.stdout
    assert result.stdout.count("### activites/") == 50


def test_case_row_fields(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/campagne")
    (case / "sources" / "a.pdf").write_bytes(b"%PDF")
    (case / "output" / "note.md").write_text("# note\n", encoding="utf-8")
    (case / "NOTES.md").write_text(
        "# NOTES\n\n## Points ouverts\n\n- Relancer le fournisseur\n",
        encoding="utf-8",
    )
    result = tableau(project)
    block = result.stdout
    assert "- Rôle : activites" in block
    assert "- Activité : campagne" in block
    assert "- Sources : 1" in block
    assert "- Output : 1" in block
    assert "Relancer le fournisseur" in block
    assert "a.pdf" in block


def test_quality_alerts_from_json(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/q")
    (case / "extracts" / "_quality.json").write_text(
        json.dumps(
            {
                "needs_ocr": ["scan.pdf"],
                "stale": ["old.pdf"],
                "vlm_disputed": ["fig.pdf"],
                "numbers_pages_missing": ["a.pdf#2"],
            }
        ),
        encoding="utf-8",
    )
    result = tableau(project)
    assert "needs_ocr=1" in result.stdout
    assert "stale=1" in result.stdout
    assert "vlm_disputed=1" in result.stdout
    assert "numbers_pages_missing=1" in result.stdout


def test_missing_mirror_listed(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/m")
    (case / "sources" / "doc.pdf").write_bytes(b"%PDF")
    (case / "sources" / "ok.txt").write_text("x", encoding="utf-8")
    (case / "extracts" / "ok.txt.md").write_text("# ok\n", encoding="utf-8")
    result = tableau(project)
    assert "doc.pdf" in result.stdout
    assert "ok.txt" not in result.stdout.split("Miroirs manquants")[1].split("\n")[0]


def test_open_points_empty_placeholder(tmp_path: Path):
    project = make_project(tmp_path)
    make_case(project, "activites/vide")
    result = tableau(project)
    assert "- Points ouverts : —" in result.stdout


def test_atomic_write_leaves_no_temp_file(tmp_path: Path):
    project = make_project(tmp_path)
    make_case(project, "activites/a")
    result = tableau(project, "--write")
    assert result.returncode == 0
    leftovers = list(project.glob(".tableau-*"))
    assert leftovers == []


def test_list_cases_ignores_scan_ignore(tmp_path: Path):
    project = make_project(tmp_path)
    make_case(project, "activites/visible")
    make_case(project / "_old", "archive")
    result = tableau(project)
    assert "activites/visible" in result.stdout
    assert "_old" not in result.stdout


def test_role_from_projet_json(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "sujets/theme")
    result = tableau(project)
    assert "- Rôle : sujets" in result.stdout
