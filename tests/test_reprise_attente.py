"""Points « En attente » et règle unique en cours (reprise.py)."""
from __future__ import annotations

import json
import os
from pathlib import Path

from test_reprise import load_reprise_module, make_case, run_reprise, write_livrable, write_reprise

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "reprise_statut_cases.json"


def write_reprise_body(case: Path, nom: str, body: str) -> None:
    rep = case / "output" / "reprise"
    rep.mkdir(parents=True, exist_ok=True)
    (rep / f"{nom}.md").write_text(body, encoding="utf-8")


def mod():
    return load_reprise_module()


def test_shared_fixture_attente_python(tmp_path: Path):
    cases = json.loads(FIXTURE.read_text(encoding="utf-8"))
    m = mod()
    for row in cases:
        if "attente_ouverts" not in row:
            continue
        f = m.parse_fields_from_text(row["body"])
        ouverts = sum(1 for c, _ in f.attente if not c)
        assert ouverts == row["attente_ouverts"], row["id"]
        k = sum(1 for c, _ in f.sections if c)
        n = len(f.sections)
        assert f"{k}/{n}" == row["sections_kn"], row["id"]
        case = make_case(tmp_path / row["id"])
        write_reprise_body(case, "x", row["body"])
        r = m.collect(case)[0]
        assert m.in_progress(r) == row["en_cours"], row["id"]


def test_bug_note_terminee_case_decochee_listee(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A", "B"])
    write_reprise_body(
        case,
        "toto",
        "Statut : terminé\n\nSections :\n- [x] A (2026-10-01)\n- [ ] B\n",
    )
    out = run_reprise(case, "--list")
    assert "Reprises en cours : 1" in out.stdout
    assert "1. toto" in out.stdout


def test_list_affiche_points_en_attente(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/n.md", ["A", "B"])
    body = (
        "Statut : terminé\n\nSections :\n"
        "- [x] A (2026-10-01)\n- [x] B (2026-10-01)\n\n"
        "En attente :\n"
        "- [ ] Premier point ouvert (2026-10-24)\n"
        "- [ ] Deuxième point ouvert (2026-10-24)\n"
        "- [x] Point déjà traité (2026-10-24)\n"
    )
    write_reprise_body(case, "n", body)
    text = run_reprise(case, "--list").stdout
    assert "2/2 sections, 2 en attente" in text
    assert "   En attente A1 : Premier point ouvert" in text
    assert "   En attente A2 : Deuxième point ouvert" in text
    assert "Point déjà traité" not in text


def test_list_plafonne_points_en_attente(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/m.md", ["S"])
    lines = ["Statut : en cours\n\nSections :\n- [x] S\n\nEn attente :"]
    for i in range(7):
        lines.append(f"- [ ] point {i + 1} (2026-10-24)")
    write_reprise_body(case, "m", "\n".join(lines) + "\n")
    text = run_reprise(case, "--list").stdout
    for j in range(1, 6):
        assert f"   En attente A{j} :" in text
    assert "   … 2 autres en attente" in text


def test_list_sans_point_en_attente_inchangee(tmp_path: Path):
    """Garde-fou (passe déjà) : même jeu que test_list_shows_in_progress_only."""
    case = make_case(tmp_path)
    write_livrable(case, "output/note-a.md", ["A", "B", "C", "D"])
    write_livrable(case, "output/note-b.md", ["X", "Y", "Z", "W"])
    t0, t1, t2 = 1000.0, 2000.0, 3000.0
    p1 = write_reprise(
        case,
        "note-a",
        "output/note-a.md",
        [(True, "A"), (False, "B"), (False, "C"), (False, "D")],
        prochaine="Finir B",
    )
    p2 = write_reprise(
        case,
        "note-b",
        "output/note-b.md",
        [(True, "X"), (False, "Y"), (False, "Z"), (False, "W")],
        prochaine="Finir Y",
    )
    p3 = write_reprise(
        case,
        "note-c",
        "output/note-c.md",
        [(True, "S")],
        statut="terminé",
    )
    os.utime(p1, (t0, t0))
    os.utime(p2, (t1, t1))
    os.utime(p3, (t2, t2))
    text = run_reprise(case, "--list").stdout
    assert "en attente" not in text.lower()


def test_select_unique_avec_points(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    write_reprise_body(
        case,
        "toto",
        "Statut : terminé\n\nSections :\n- [x] A\n\nEn attente :\n- [ ] un point (2026-10-24)\n",
    )
    lines = run_reprise(case, "--select", "").stdout.strip().splitlines()
    assert any("En attente A1" in ln for ln in lines)
    assert lines[-1] == "CHOIX : unique toto"


def test_check_point_ouvert_ecart(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/x.md", ["A", "B"])
    write_reprise_body(
        case,
        "x",
        "Livrable : output/x.md\nStatut : en cours\n\nSections :\n- [x] A\n- [x] B\n\n"
        "En attente :\n- [ ] revoir la conclusion (2026-10-24)\n",
    )
    out = run_reprise(case, "--check", "x").stdout
    assert "ÉCART : point en attente non traité (revoir la conclusion)" in out
    assert "titre absent du livrable (revoir la conclusion)" not in out


def test_check_point_coche_coherent(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/x.md", ["A", "B"])
    write_reprise_body(
        case,
        "x",
        "Livrable : output/x.md\nStatut : en cours\n\nSections :\n- [x] A\n- [x] B\n\n"
        "En attente :\n- [x] revoir la conclusion (2026-10-24)\n",
    )
    out = run_reprise(case, "--check", "x").stdout
    assert "COHÉRENT" in out


def test_never_writes_attente(tmp_path: Path):
    from conftest import HOME

    assert (HOME / "scripts" / "reprise.py").is_file()
    case = make_case(tmp_path)
    write_livrable(case, "output/w.md", ["A"])
    write_reprise_body(
        case,
        "w",
        "Livrable : output/w.md\nStatut : en cours\n\nSections :\n- [ ] A\n\nEn attente :\n- [ ] p (2026-10-24)\n",
    )

    def snap():
        return {p: p.stat().st_mtime_ns for p in case.rglob("*") if p.is_file()}

    before = snap()
    for args in (("--list",), ("--check", "w")):
        run_reprise(case, *args)
    assert before == snap()
    run_reprise(case, "--select", "")
    palier = case / "output" / "reprise" / "w.palier"
    assert palier.is_file()
    assert palier.read_text(encoding="utf-8").strip() == "1"
    md_mtime = {
        p: p.stat().st_mtime_ns
        for p in case.rglob("*")
        if p.is_file() and p.suffix == ".md"
    }
    assert md_mtime == {p: n for p, n in before.items() if p.suffix == ".md"}
