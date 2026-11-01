"""Tableau de bord projet (scripts/tableau.py)."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

import pytest

from conftest import HOME, run_script


def make_project(tmp_path: Path, roles: dict | None = None) -> Path:
    project = tmp_path / "labo"
    project.mkdir(parents=True)
    payload = {"roles": roles or {"activites": ["activites"]}}
    (project / "projet.json").write_text(json.dumps(payload), encoding="utf-8")
    return project


def make_case(root: Path, rel: str) -> Path:
    case = root / rel
    for folder in ("sources", "extracts", "output", "analysis"):
        (case / folder).mkdir(parents=True, exist_ok=True)
    (case / "NOTES.md").write_text("# NOTES\n\n## Points ouverts\n\n", encoding="utf-8")
    return case


def tableau(cwd: Path, *args: str):
    return run_script("tableau.py", ["--root", ".", *args], cwd)


def test_tableau_lists_cases_at_any_depth(tmp_path: Path):
    project = make_project(tmp_path)
    make_case(project, "activites/a")
    deep = make_case(project, "a/b/c/d/e/f")
    (project / "pas_affaire").mkdir()
    make_case(project / "_bak", "archive")
    result = tableau(project)
    assert "activites/a" in result.stdout
    assert "a/b/c/d/e/f" in result.stdout
    assert "pas_affaire" not in result.stdout
    assert "_bak" not in result.stdout
    assert "sources/inner" not in result.stdout


def test_tableau_case_definition_matches_the_cli():
    cli = importlib.util.spec_from_file_location(
        "cli", HOME / "tools" / "agentlab_cli.py"
    )
    tab = importlib.util.spec_from_file_location("tab", HOME / "scripts" / "tableau.py")
    assert cli and cli.loader and tab and tab.loader
    cli_mod = importlib.util.module_from_spec(cli)
    tab_mod = importlib.util.module_from_spec(tab)
    cli.loader.exec_module(cli_mod)
    tab.loader.exec_module(tab_mod)
    assert tab_mod.CASE_DIRS == cli_mod.CASE_DIRS
    assert tab_mod.SCAN_IGNORE == cli_mod.SCAN_IGNORE


def test_tableau_skips_remote_paths():
    spec = importlib.util.spec_from_file_location("tab", HOME / "scripts" / "tableau.py")
    assert spec and spec.loader
    tab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tab)
    assert tab.is_remote_path(Path("//serveur/partage/x"))
    assert not tab.is_remote_path(Path("/tmp/local"))


def test_tableau_orders_by_last_activity(tmp_path: Path):
    project = make_project(tmp_path)
    older = make_case(project, "activites/alpha")
    newer = make_case(project, "activites/beta")
    (older / "output" / "t.md").write_text("x", encoding="utf-8")
    (newer / "output" / "t.md").write_text("x", encoding="utf-8")
    os.utime(older / "NOTES.md", (1_000_000_000, 1_000_000_000))
    os.utime(newer / "NOTES.md", (1_000_000_000, 1_000_000_000))
    os.utime(older / "output" / "t.md", (1_600_000_000, 1_600_000_000))
    os.utime(newer / "output" / "t.md", (1_700_000_000, 1_700_000_000))
    out = tableau(project).stdout
    assert out.index("| activites/beta |") < out.index("| activites/alpha |")


def test_tableau_notes_newer_than_output_ranks_higher(tmp_path: Path):
    project = make_project(tmp_path)
    low = make_case(project, "activites/low")
    high = make_case(project, "activites/high")
    (low / "output" / "t.md").write_text("x", encoding="utf-8")
    (high / "output" / "t.md").write_text("x", encoding="utf-8")
    os.utime(low / "NOTES.md", (1_000_000_000, 1_000_000_000))
    os.utime(high / "NOTES.md", (1_900_000_000, 1_900_000_000))
    os.utime(low / "output" / "t.md", (1_800_000_000, 1_800_000_000))
    os.utime(high / "output" / "t.md", (1_700_000_000, 1_700_000_000))
    out = tableau(project).stdout
    assert out.index("| activites/high |") < out.index("| activites/low |")


def test_tableau_quality_stale_scalar_does_not_crash(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/q")
    (case / "extracts" / "_quality.json").write_text(
        json.dumps({"stale": 5, "needs_ocr": ["b.pdf"]}),
        encoding="utf-8",
    )
    result = tableau(project)
    assert result.returncode == 0
    assert "ocr: b.pdf" in result.stdout
    assert "périmé:" not in result.stdout


def test_tableau_inventaire_non_extrait_with_other_alerts(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/m")
    (case / "sources" / "doc.pdf").write_bytes(b"%PDF")
    (case / "extracts" / "_quality.json").write_text("{not-json", encoding="utf-8")
    out = tableau(project).stdout
    assert "inventaire non extrait" in out
    assert "non extrait: doc.pdf" in out


def test_tableau_no_source_newer_alert_without_livrable(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/x")
    (case / "sources" / "doc.pdf").write_bytes(b"%PDF")
    os.utime(case / "sources" / "doc.pdf", (1_900_000_000, 1_900_000_000))
    out = tableau(project).stdout
    assert "source plus récente que le dernier livrable" not in out


def test_tableau_activity_date_uses_paris_timezone(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/tz")
    note = case / "output" / "note.md"
    note.write_text("# n\n", encoding="utf-8")
    os.utime(case / "NOTES.md", (1_000_000_000, 1_000_000_000))
    # 2026-01-01 23:30 UTC → 2026-01-02 en Europe/Paris (hiver UTC+1)
    os.utime(note, (1767319800, 1767319800))
    out = tableau(project).stdout
    assert "| activites/tz |" in out
    assert "| 2026-01-02 |" in out


def test_tableau_flags_sources_newer_than_last_output(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/x")
    (case / "output" / "note.md").write_text("# n\n", encoding="utf-8")
    os.utime(case / "output" / "note.md", (1_600_000_000, 1_600_000_000))
    (case / "sources" / "doc.pdf").write_bytes(b"%PDF")
    os.utime(case / "sources" / "doc.pdf", (1_700_000_000, 1_700_000_000))
    out = tableau(project).stdout
    assert "source plus récente que le dernier livrable" in out


def test_tableau_flags_stale_and_ocr_from_quality_json(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/q")
    (case / "extracts" / "_quality.json").write_text(
        json.dumps({"stale": ["a.pdf"], "needs_ocr": ["b.pdf"]}),
        encoding="utf-8",
    )
    out = tableau(project).stdout
    assert "périmé: a.pdf" in out
    assert "ocr: b.pdf" in out


def test_tableau_flags_sources_without_mirror(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/m")
    (case / "sources" / "doc.pdf").write_bytes(b"%PDF")
    out = tableau(project).stdout
    assert "non extrait: doc.pdf" in out


def test_tableau_counts_open_points(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/n")
    (case / "NOTES.md").write_text(
        "# NOTES\n\n## Points ouverts\n\n- Un point\n- Deux\n\n"
        "## Valeurs à confirmer\n\n- Valeur A\n",
        encoding="utf-8",
    )
    out = tableau(project).stdout
    assert "Points ouverts: 2" in out
    assert "Valeurs à confirmer: 1" in out


def test_tableau_says_citations_are_not_tracked(tmp_path: Path):
    project = make_project(tmp_path)
    make_case(project, "activites/a")
    out = tableau(project).stdout
    phrase = "Contrôle des citations : jamais lancé automatiquement, à lancer par /qa"
    assert phrase in out
    assert "vérifié" not in out.casefold() or "jamais lancé" in out


def test_tableau_writes_only_project_root(tmp_path: Path):
    project = make_project(tmp_path)
    make_case(project, "activites/a")
    assert tableau(project, "--write").returncode == 0
    assert (project / "TABLEAU.md").is_file()
    assert not list(project.rglob(".tableau-*"))


def test_tableau_refuses_target_under_sources(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/a")
    inside = case / "sources" / "nested"
    inside.mkdir(parents=True)
    result = tableau(inside, "--write")
    assert result.returncode == 2
    assert not (project / "TABLEAU.md").is_file()


def test_tableau_write_is_atomic(tmp_path: Path):
    project = make_project(tmp_path)
    make_case(project, "activites/a")
    assert tableau(project, "--write").returncode == 0
    assert list(project.glob(".tableau-*")) == []


def test_tableau_without_project(tmp_path: Path):
    case = make_case(tmp_path, "orpheline")
    result = tableau(case)
    assert result.returncode == 3
    assert "PROJET ABSENT — pas de tableau" in result.stderr


def test_tableau_is_deterministic(tmp_path: Path):
    project = make_project(tmp_path)
    make_case(project, "activites/a")
    a = tableau(project, "--now", "2026-01-01T00:00:00Z").stdout
    b = tableau(project, "--now", "2026-01-01T00:00:00Z").stdout
    assert a == b


def test_tableau_is_not_indexed_by_carte(tmp_path: Path):
    project = make_project(tmp_path)
    make_case(project, "activites/a")
    tableau(project, "--write", "--now", "2026-01-01T00:00:00Z")
    (project / "TABLEAU.md").write_text("motunique zorglub\n", encoding="utf-8")
    case = project / "activites" / "a"
    search = run_script("carte.py", ["--root", ".", "search", "--query", "zorglub"], case)
    assert "TABLEAU.md" not in search.stdout


def test_tableau_caps_at_fifty_cases(tmp_path: Path):
    project = make_project(tmp_path)
    for index in range(55):
        make_case(project, f"activites/c{index:02d}")
    result = tableau(project)
    assert result.returncode == 0
    assert "5 affaires de plus" in result.stdout
    rows = [ln for ln in result.stdout.splitlines() if ln.startswith("| activites/")]
    assert len(rows) == 50


@pytest.mark.xfail(strict=True, reason="PR19 : affaires recentes d'abord")
def test_tableau_keeps_most_recent_cases(tmp_path: Path):
    project = make_project(tmp_path)
    old = 1_600_000_000
    for index in range(55):
        case = make_case(project, f"activites/c{index:02d}")
        os.utime(case / "NOTES.md", (old + index, old + index))
    recent = make_case(project, "activites/zz-recente")
    os.utime(recent / "NOTES.md", (old + 10_000_000, old + 10_000_000))
    result = tableau(project)
    assert result.returncode == 0, result.stderr
    assert "activites/zz-recente" in result.stdout
    assert "6 affaires de plus" in result.stdout
    assert "| activites/c00 |" not in result.stdout


@pytest.mark.xfail(strict=True, reason="PR19 : filtres du tableau")
def test_tableau_filters_by_subfolder_and_year(tmp_path: Path):
    project = make_project(tmp_path)
    a = make_case(project, "activites/2025/a")
    b = make_case(project, "activites/2026/b")
    t2025 = 1_740_000_000  # 2025-02-19
    t2026 = 1_772_000_000  # 2026-02-25
    os.utime(a / "NOTES.md", (t2025, t2025))
    os.utime(b / "NOTES.md", (t2026, t2026))
    sub = tableau(project, "--sous-dossier", "activites/2026")
    assert "activites/2026/b" in sub.stdout and "activites/2025/a" not in sub.stdout
    year = tableau(project, "--annee", "2025")
    assert "activites/2025/a" in year.stdout and "activites/2026/b" not in year.stdout
    bad = tableau(project, "--annee", "25")
    assert bad.returncode == 2


def test_tableau_role_from_projet_json(tmp_path: Path):
    project = make_project(
        tmp_path,
        roles={"sujets": ["sujets"], "activites": ["activites"]},
    )
    make_case(project, "sujets/theme")
    out = tableau(project).stdout
    assert "| sujets/theme | sujets |" in out


def test_tableau_minimal_projet_json(tmp_path: Path):
    project = make_project(tmp_path, roles={})
    make_case(project, "dossier/affaire")
    result = tableau(project)
    assert result.returncode == 0
    assert "dossier/affaire" in result.stdout


def _write_reprise(case: Path, nom: str, k: int, n: int, statut: str = "en cours") -> Path:
    rep = case / "output" / "reprise"
    rep.mkdir(parents=True, exist_ok=True)
    lines = [
        f"Reprise — {nom}",
        f"Livrable : output/{nom}.md",
        f"Statut : {statut}",
        "Sections :",
    ]
    for i in range(n):
        mark = "x" if i < k else " "
        lines.append(f"- [{mark}] S{i + 1}")
    lines.append("Prochaine étape : suite")
    path = rep / f"{nom}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_tableau_reprise_is_not_a_livrable(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/a")
    (case / "output" / "note.md").write_text("# note\n", encoding="utf-8")
    _write_reprise(case, "note", 1, 4)
    (case / "output" / "REPRISE.md").write_text("legacy\n", encoding="utf-8")
    out = tableau(project).stdout
    row = next(ln for ln in out.splitlines() if ln.startswith("| activites/a |"))
    cols = [c.strip() for c in row.split("|")]
    assert cols[5] == "1"


def test_tableau_reprise_does_not_hide_source_alert(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/a")
    note = case / "output" / "note.md"
    note.write_text("# n\n", encoding="utf-8")
    src = case / "sources" / "doc.pdf"
    src.write_bytes(b"%PDF")
    rep = _write_reprise(case, "note", 1, 5)
    t_note = 1000.0
    t_src = 2000.0
    t_rep = 3000.0
    os.utime(note, (t_note, t_note))
    os.utime(src, (t_src, t_src))
    os.utime(rep, (t_rep, t_rep))
    out = tableau(project).stdout
    assert "source plus récente que le dernier livrable" in out


RICH_REPRISE_TABLEAU = """\
# Reprise — x

- Livrable : `output/x.md`
- Statut : en cours

## Sections

- [x] 1. Contexte (2026-10-24)
- [x] 2. Hypothèses
- [ ] 3. Méthode
- [ ] 4. Résultats attendus
- [ ] 5. Suite

## Prochaine étape

Suite.
"""


def test_tableau_rich_markdown_reprise_draft_alert(tmp_path: Path):
    from test_reprise import write_livrable

    project = make_project(tmp_path)
    case = make_case(project, "activites/a")
    write_livrable(
        case,
        "output/x.md",
        ["1. Contexte", "2. Hypothèses", "3. Méthode", "4. Résultats attendus", "5. Suite"],
    )
    rep = case / "output" / "reprise"
    rep.mkdir(parents=True, exist_ok=True)
    (rep / "x.md").write_text(RICH_REPRISE_TABLEAU, encoding="utf-8")
    out = tableau(project).stdout
    assert "rédaction en cours : x 2/5" in out


def test_tableau_flags_drafts_in_progress(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/a")
    _write_reprise(case, "a", 2, 5)
    _write_reprise(case, "b", 1, 3)
    _write_reprise(case, "done", 3, 3, statut="terminé")
    out = tableau(project).stdout
    assert "rédaction en cours : a 2/5, b 1/3" in out
    assert "done" not in out.split("rédaction")[1]


def test_tableau_drafts_cap(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/a")
    for i in range(5):
        _write_reprise(case, f"n{i}", 1, 4)
    out = tableau(project).stdout
    assert "rédaction en cours :" in out
    assert "+2" in out


def test_tableau_activity_counts_reprise(tmp_path: Path):
    from datetime import datetime, timezone

    project = make_project(tmp_path)
    case = make_case(project, "activites/a")
    note = case / "output" / "note.md"
    note.write_text("# n\n", encoding="utf-8")
    rep = _write_reprise(case, "note", 0, 4)
    old = datetime(2020, 1, 1, tzinfo=timezone.utc).timestamp()
    recent = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc).timestamp()
    os.utime(note, (old, old))
    os.utime(case / "NOTES.md", (old, old))
    os.utime(rep, (recent, recent))
    out = tableau(project).stdout
    row = [ln for ln in out.splitlines() if ln.startswith("| activites/a |")][0]
    assert "2026-06-15" in row


def test_tableau_unreadable_reprise_ignored(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/a")
    (case / "output" / "note.md").write_text("# n\n", encoding="utf-8")
    bad = case / "output" / "reprise" / "bad.md"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_bytes(b"\xff\xfe")
    locked = case / "output" / "reprise" / "x.md"
    locked.mkdir()
    result = tableau(project)
    assert result.returncode == 0


def test_tableau_non_utf8_notes_exits_2(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_case(project, "activites/b")
    (case / "NOTES.md").write_bytes(b"\xff\xfe")
    result = tableau(project)
    assert result.returncode == 2
