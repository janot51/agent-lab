"""scripts/reprise.py — lecture seule, format par note."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from conftest import HOME

PY = sys.executable


def run_reprise(case: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PY, str(HOME / "scripts" / "reprise.py"), "--root", str(case), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def make_case(tmp: Path) -> Path:
    case = tmp / "affaire"
    for d in ("sources", "extracts", "output", "analysis"):
        (case / d).mkdir(parents=True)
    (case / "NOTES.md").write_text("# NOTES\n", encoding="utf-8")
    return case


def write_livrable(case: Path, rel: str, sections: list[str]) -> Path:
    p = case / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    body = "\n\n".join(f"## {t}\n\ncontenu {t}" for t in sections)
    p.write_text(body + "\n", encoding="utf-8")
    return p


def write_reprise(
    case: Path,
    nom: str,
    livrable: str,
    sections: list[tuple[bool, str]],
    statut: str = "en cours",
    prochaine: str = "Section suivante",
    extra: str = "",
) -> Path:
    rep_dir = case / "output" / "reprise"
    rep_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        f"Reprise — {nom}",
        f"Livrable : {livrable}",
        f"Statut : {statut}",
        "Créée : 2026-10-01",
        "",
        "Sections :",
    ]
    for checked, title in sections:
        mark = "x" if checked else " "
        suffix = " (2026-10-02)" if checked else ""
        lines.append(f"- [{mark}] {title}{suffix}")
    lines.extend(
        [
            "",
            "Renvois NOTES.md :",
            "- Décisions du 2026-10-01",
            "",
            "Décisions de rédaction :",
            "- 2026-10-01 : plan test",
            "",
            "Sources à relire :",
            "- `extracts/doc.pdf.md` p. 12",
            "",
            f"Prochaine étape : {prochaine}",
            extra,
        ]
    )
    path = rep_dir / f"{nom}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_list_shows_in_progress_only(tmp_path: Path):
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
    out = run_reprise(case, "--list")
    assert out.returncode == 0
    text = out.stdout
    assert "Reprises en cours : 2" in text
    assert text.index("1. note-b") < text.index("2. note-a")
    assert "1/4 sections" in text
    assert "Prochaine étape : Finir" in text
    assert "note-c" not in text
    assert "terminé" not in text.lower() or "note-c" not in text


def test_list_caps_at_five(tmp_path: Path):
    case = make_case(tmp_path)
    base = 5000.0
    for i in range(7):
        nom = f"n{i}"
        write_livrable(case, f"output/{nom}.md", ["S1", "S2", "S3", "S4"])
        p = write_reprise(
            case,
            nom,
            f"output/{nom}.md",
            [(False, "S1"), (False, "S2"), (False, "S3"), (False, "S4")],
        )
        os.utime(p, (base + i, base + i))
    out = run_reprise(case, "--list")
    assert out.returncode == 0
    assert "Reprises en cours : 7" in out.stdout
    numbered = [ln for ln in out.stdout.splitlines() if ln[:2].isdigit() or ln.startswith("1.")]
    assert len([ln for ln in out.stdout.splitlines() if re_match_num(ln)]) == 5
    assert "… 2 autres : précise le nom." in out.stdout


def re_match_num(ln: str) -> bool:
    return len(ln) > 2 and ln[0].isdigit() and ln[1] == "."


def test_select_without_argument_one(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/only.md", ["A", "B", "C", "D"])
    write_reprise(
        case,
        "only",
        "output/only.md",
        [(False, "A"), (False, "B"), (False, "C"), (False, "D")],
    )
    out = run_reprise(case, "--select", "")
    assert out.returncode == 0
    assert out.stdout.strip().endswith("CHOIX : unique only")


def test_select_without_argument_many_asks(tmp_path: Path):
    case = make_case(tmp_path)
    for nom in ("aa", "bb"):
        write_livrable(case, f"output/{nom}.md", ["A", "B", "C", "D"])
        write_reprise(
            case,
            nom,
            f"output/{nom}.md",
            [(False, "A"), (False, "B"), (False, "C"), (False, "D")],
        )
    out = run_reprise(case, "--select", "")
    assert out.returncode == 0
    assert "CHOIX : question" in out.stdout
    assert "je reprends" not in out.stdout.casefold()


def test_select_exact_name_before_partial(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/note.md", ["A", "B", "C", "D"])
    write_livrable(case, "output/note-srr.md", ["A", "B", "C", "D"])
    write_reprise(
        case,
        "note",
        "output/note.md",
        [(False, "A"), (False, "B"), (False, "C"), (False, "D")],
    )
    write_reprise(
        case,
        "note-srr",
        "output/note-srr.md",
        [(False, "A"), (False, "B"), (False, "C"), (False, "D")],
    )
    out = run_reprise(case, "--select", "note")
    assert out.stdout.strip().endswith("CHOIX : unique note")
    out2 = run_reprise(case, "--select", "no")
    assert out2.stdout.strip().endswith("CHOIX : question")


def test_select_partial_name(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/note-srr.md", ["A", "B", "C", "D"])
    write_livrable(case, "output/note-pdr.md", ["A", "B", "C", "D"])
    write_reprise(
        case,
        "note-srr",
        "output/note-srr.md",
        [(False, "A"), (False, "B"), (False, "C"), (False, "D")],
    )
    write_reprise(
        case,
        "note-pdr",
        "output/note-pdr.md",
        [(False, "A"), (False, "B"), (False, "C"), (False, "D")],
    )
    out = run_reprise(case, "--select", "srr")
    assert out.stdout.strip().endswith("CHOIX : unique note-srr")
    out2 = run_reprise(case, "--select", "note")
    assert "CHOIX : question" in out2.stdout
    out3 = run_reprise(case, "--select", "zzz")
    assert out3.stdout.strip().endswith("CHOIX : aucune")


def test_select_none(tmp_path: Path):
    case = make_case(tmp_path)
    out = run_reprise(case, "--select", "")
    assert "Aucune reprise en cours." in out.stdout
    assert out.stdout.strip().endswith("CHOIX : aucune")


def test_legacy_migrated_ignores_reprise_md(tmp_path: Path):
    case = make_case(tmp_path)
    sections = ["A", "B", "C", "D"]
    write_livrable(case, "output/note.md", sections)
    (case / "output" / "REPRISE.md").write_text(
        "Livrable : output/note.md\nStatut : en cours\n",
        encoding="utf-8",
    )
    write_reprise(
        case,
        "note",
        "output/note.md",
        [(True, t) for t in sections],
    )
    listed = run_reprise(case, "--list")
    assert "Reprises en cours : 1" in listed.stdout
    assert "REPRISE.md" not in listed.stdout
    sel = run_reprise(case, "--select", "")
    assert sel.stdout.strip().endswith("CHOIX : unique note")
    chk = run_reprise(case, "--check", "note")
    assert "COHÉRENT" in chk.stdout


def test_legacy_reprise_listed(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/legacy-note.md", ["A", "B", "C", "D"])
    legacy = case / "output" / "REPRISE.md"
    legacy.write_text(
        "Livrable : output/legacy-note.md\nStatut : en cours\n",
        encoding="utf-8",
    )
    out = run_reprise(case, "--list")
    assert "ancien format : output/REPRISE.md" in out.stdout
    assert "output/reprise/legacy-note.md à créer" in out.stdout
    sel = run_reprise(case, "--select", "")
    assert sel.stdout.strip().endswith("CHOIX : unique legacy-note")


def test_check_coherent(tmp_path: Path):
    case = make_case(tmp_path)
    sections = ["A", "B", "C", "D"]
    write_livrable(case, "output/ok.md", sections)
    write_reprise(
        case,
        "ok",
        "output/ok.md",
        [(True, t) for t in sections],
    )
    out = run_reprise(case, "--check", "ok")
    assert "COHÉRENT" in out.stdout


def test_check_reports_gaps(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/gap.md", ["A", "B", "C", "D"])
    write_reprise(
        case,
        "gap",
        "output/gap.md",
        [(True, "A"), (False, "B"), (False, "C"), (False, "D")],
    )
    out = run_reprise(case, "--check", "gap")
    assert "ÉCART : section non cochée" in out.stdout

    case2 = make_case(tmp_path / "b")
    write_livrable(case2, "output/x.md", ["A", "B", "C", "D"])
    write_reprise(
        case2,
        "x",
        "output/x.md",
        [(True, "A"), (True, "B"), (True, "Z"), (True, "D")],
    )
    out2 = run_reprise(case2, "--check", "x")
    assert "ÉCART : titre absent du livrable" in out2.stdout

    case3 = make_case(tmp_path / "c")
    write_reprise(
        case3,
        "orphan",
        "output/missing.md",
        [(True, "A")],
    )
    out3 = run_reprise(case3, "--check", "orphan")
    assert "ÉCART : livrable absent" in out3.stdout

    case4 = make_case(tmp_path / "d")
    write_livrable(case4, "output/cite.md", ["A", "B", "C", "D"])
    write_reprise(
        case4,
        "cite",
        "output/cite.md",
        [(True, "A"), (True, "B"), (True, "C"), (True, "D")],
        extra="\n#page:12\n",
    )
    out4 = run_reprise(case4, "--check", "cite")
    assert "#page:" in out4.stdout or "ancre" in out4.stdout


def test_never_writes(tmp_path: Path):
    assert (HOME / "scripts" / "reprise.py").is_file()
    case = make_case(tmp_path)
    write_livrable(case, "output/w.md", ["A", "B", "C", "D"])
    write_reprise(
        case,
        "w",
        "output/w.md",
        [(False, "A"), (False, "B"), (False, "C"), (False, "D")],
    )

    def snap():
        return {
            p: p.stat().st_mtime_ns
            for p in case.rglob("*")
            if p.is_file()
        }

    before = snap()
    for args in (("--list",), ("--check", "w")):
        run_reprise(case, *args)
    after = snap()
    assert before == after
    run_reprise(case, "--select", "")
    palier = case / "output" / "reprise" / "w.palier"
    assert palier.is_file()
    assert palier.read_text(encoding="utf-8").strip() == "4"
    md_mtime = {
        p: p.stat().st_mtime_ns
        for p in case.rglob("*")
        if p.is_file() and p.suffix == ".md"
    }
    assert md_mtime == {p: n for p, n in before.items() if p.suffix == ".md"}


def test_bad_root_exits_2(tmp_path: Path):
    missing = run_reprise(tmp_path / "nope", "--list")
    assert missing.returncode == 2
    assert "invalid" in missing.stdout.casefold() or "invalide" in missing.stdout.casefold()
    partial = tmp_path / "partial"
    partial.mkdir()
    out = run_reprise(partial, "--list")
    assert out.returncode == 2


def test_dates_are_paris(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/tz.md", ["A", "B", "C", "D"])
    p = write_reprise(
        case,
        "tz",
        "output/tz.md",
        [(False, "A"), (False, "B"), (False, "C"), (False, "D")],
    )
    from datetime import datetime, timezone

    utc = datetime(2026, 10, 24, 22, 30, tzinfo=timezone.utc)
    os.utime(p, (utc.timestamp(), utc.timestamp()))
    out = run_reprise(case, "--list")
    assert "2026-10-25 00:30" in out.stdout


RICH_REPRISE_2 = """\
# Reprise — test-harnais-2

- Livrable : `output/test-harnais-2.md`
- Statut : en cours
- Renvois NOTES.md : « Décisions du 24/10/2026 »

## Sections

- [x] 1. Contexte (2026-10-24)
- [ ] 2. Hypothèses
- [ ] 3. Méthode
- [ ] 4. Résultats attendus
- [ ] 5. Suite

## Décisions de rédaction

Deuxième note de test du harnais : contenus fictifs, aucune valeur réelle.

## Prochaine étape

Pose la section 2.
"""

RICH_REPRISE_1 = """\
# Reprise — test-harnais-1

- Livrable : `output/test-harnais-1.md`
- Statut : en cours
- Renvois NOTES.md : « Décisions du 24/10/2026 »

## Sections

- [x] 1. Contexte (2026-10-24)
- [x] 2. Hypothèses
- [ ] 3. Méthode
- [ ] 4. Résultats attendus
- [ ] 5. Suite

## Décisions de rédaction

Première note de test du harnais : contenus fictifs, aucune valeur réelle.

## Prochaine étape

Pose la section 3.
"""

HARNais_SECTIONS = [
    "1. Contexte",
    "2. Hypothèses",
    "3. Méthode",
    "4. Résultats attendus",
    "5. Suite",
]


def write_rich_harnais_fixtures(case: Path, reprise2: str, reprise1: str) -> None:
    write_livrable(case, "output/test-harnais-1.md", HARNais_SECTIONS)
    write_livrable(case, "output/test-harnais-2.md", HARNais_SECTIONS)
    rep = case / "output" / "reprise"
    rep.mkdir(parents=True, exist_ok=True)
    (rep / "test-harnais-2.md").write_text(reprise2, encoding="utf-8")
    (rep / "test-harnais-1.md").write_text(reprise1, encoding="utf-8")


def load_reprise_module():
    import importlib.util

    name = "reprise_harnais_test"
    spec = importlib.util.spec_from_file_location(name, HOME / "scripts" / "reprise.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_rich_markdown_reprise_is_in_progress(tmp_path: Path):
    case = make_case(tmp_path)
    write_rich_harnais_fixtures(case, RICH_REPRISE_2, RICH_REPRISE_1)
    out = run_reprise(case, "--list")
    assert out.returncode == 0
    assert "Reprises en cours : 2" in out.stdout


def test_rich_markdown_select_asks(tmp_path: Path):
    case = make_case(tmp_path)
    write_rich_harnais_fixtures(case, RICH_REPRISE_2, RICH_REPRISE_1)
    out = run_reprise(case, "--select", "")
    assert "CHOIX : question" in out.stdout
    out2 = run_reprise(case, "--select", "test-harnais-2")
    assert out2.stdout.strip().endswith("CHOIX : unique test-harnais-2")


def test_rich_markdown_fields(tmp_path: Path):
    case = make_case(tmp_path)
    write_rich_harnais_fixtures(case, RICH_REPRISE_2, RICH_REPRISE_1)
    mod = load_reprise_module()
    items = {r.nom: r for r in mod.collect(case)}
    r = items["test-harnais-2"]
    assert r.livrable == "output/test-harnais-2.md"
    assert mod.fold(r.statut) == "en cours"
    assert r.prochaine == "Pose la section 2."
    assert len(r.sections) == 5
    assert sum(1 for c, _ in r.sections if c) == 1
    listed = run_reprise(case, "--list")
    assert "1/5 sections" in listed.stdout
    assert "Pose la section 2." in listed.stdout


def test_rich_markdown_check(tmp_path: Path):
    case = make_case(tmp_path)
    done = RICH_REPRISE_2.replace("- [ ]", "- [x]")
    write_rich_harnais_fixtures(case, done, RICH_REPRISE_1)
    out = run_reprise(case, "--check", "test-harnais-2")
    assert "COHÉRENT" in out.stdout
