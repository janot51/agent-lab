"""Carte de projet : roles, ancrage, canonique intact, pas de nom de projet reel."""
from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import pytest

from conftest import HOME, run_script


def build(tmp_path: Path) -> tuple[Path, Path]:
    project = tmp_path / "labo"
    case = project / "activites" / "campagne"
    for folder in (
        project / "reference" / "_bak",
        project / "sujets" / "i2c" / "output",
        project / "pilotage",
        project / "secret",
        case / "sources",
        case / "extracts",
        case / "output",
        case / "analysis",
    ):
        folder.mkdir(parents=True)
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
    (project / "reference" / "bus.txt").write_text(
        "Lien I2C entre cartes\nAdresse 0x42.\n",
        encoding="utf-8",
    )
    (project / "reference" / "_bak" / "secret.txt").write_text(
        "secret a ignorer\n",
        encoding="utf-8",
    )
    (project / "sujets" / "i2c" / "NOTES.md").write_text(
        "<!-- page:1 method:text -->\n\nTenue 3,2 V.\n",
        encoding="utf-8",
    )
    (project / "pilotage" / "contrat.txt").write_text(
        "Jalon contractuel.\n",
        encoding="utf-8",
    )
    (project / "secret" / "hors.txt").write_text("hors role\n", encoding="utf-8")
    (case / "NOTES.md").write_text("# Campagne\n", encoding="utf-8")
    pdf = project / "reference" / "long.pdf"
    doc = pymupdf.open()
    for index in range(9):
        page = doc.new_page()
        page.insert_text(
            (72, 72),
            f"feuille {index + 1} contient assez de texte natif pour l'extrait.",
            fontname="helv",
            fontsize=12,
        )
    doc.save(pdf)
    doc.close()
    return project, case


def carte(case: Path, *args: str):
    return run_script("carte.py", ["--root", ".", *args], case)


def test_search_orders_reference_and_skips_noise(tmp_path: Path):
    _project, case = build(tmp_path)
    result = carte(case, "search", "--query", "i2c")
    assert result.returncode == 0, result.stderr
    text = result.stdout
    assert text.index("## reference") < text.index("## sujets")
    assert "sujets/i2c/NOTES.md (notes, conclusion datee)" in text
    assert "_bak" not in text
    assert "pilotage" not in text
    secret = carte(case, "search", "--query", "secret")
    assert secret.returncode == 0, secret.stderr
    assert "Aucun hit" in secret.stdout
    assert "_bak" not in secret.stdout
    contrat = carte(case, "search", "--query", "jalon")
    assert "Aucun hit" in contrat.stdout
    pilotage = carte(case, "search", "--query", "jalon", "--focus", "pilotage")
    assert "pilotage/contrat.txt" in pilotage.stdout


def test_search_finds_words_inside_an_extract(tmp_path: Path):
    """Un mot au milieu d'un extrait est un hit. Le frontmatter ne l'est pas.
    Trois mots dont un absent : le mot rare dans l'extrait passe devant un
    fichier qui n'en partage qu'un."""
    project, case = build(tmp_path)
    extract = project / "sujets" / "i2c" / "extracts" / "fpga.pdf.md"
    extract.parent.mkdir(parents=True)
    extract.write_text(
        "---\n"
        "source: sources/fpga.pdf\n"
        "produced_by: agent-lab/extract.py@1.0.0\n"
        "marque: zzzunique\n"
        "---\n\n"
        "# Lien I2C\n\n"
        "<!-- page:4 method:native -->\n\n"
        "Le processeur GR740 parle SpaceWire vers le FPGA.\n",
        encoding="utf-8",
    )
    decoy = project / "sujets" / "i2c" / "fpga-seulement.txt"
    decoy.write_text("Rien sur le processeur.\n", encoding="utf-8")

    one = carte(case, "search", "--query", "GR740")
    assert one.returncode == 0, one.stderr
    assert "sujets/i2c/extracts/fpga.pdf.md (extrait) — Lien I2C" in one.stdout

    hidden = carte(case, "search", "--query", "zzzunique")
    assert "Aucun hit" in hidden.stdout

    broad = carte(case, "search", "--query", "GR740 processeur spacewire zzzzzz")
    assert broad.returncode == 0, broad.stderr
    assert "fpga.pdf.md" in broad.stdout
    assert broad.stdout.index("fpga.pdf.md") < broad.stdout.index("fpga-seulement.txt")


def test_stage_keeps_canonical_and_skips_second_pass(tmp_path: Path):
    project, case = build(tmp_path)
    canonical = project / "reference" / "bus.txt"
    before = canonical.read_bytes()
    first = carte(case, "stage", "--path", "reference/bus.txt")
    assert first.returncode == 0, first.stderr
    assert "ancre :" in first.stdout
    assert canonical.read_bytes() == before
    assert not (case / "sources" / "bus.txt").exists()
    snapshot = case / "extracts" / "projet" / "reference" / "bus.txt.md"
    assert snapshot.is_file()
    assert "0x42" in snapshot.read_text(encoding="utf-8")
    staged_at = json.loads(
        (case / "extracts" / "projet" / "reference" / "bus.txt.meta.json").read_text(
            encoding="utf-8"
        )
    )["staged_at"]
    body = snapshot.read_bytes()
    second = carte(case, "stage", "--path", "reference/bus.txt")
    assert second.returncode == 0, second.stderr
    assert "deja ancre" in second.stdout
    assert snapshot.read_bytes() == body
    assert (
        json.loads(
            (case / "extracts" / "projet" / "reference" / "bus.txt.meta.json").read_text(
                encoding="utf-8"
            )
        )["staged_at"]
        == staged_at
    )


def test_long_pdf_requires_pages_and_stages_the_chosen_ones(tmp_path: Path):
    project, case = build(tmp_path)
    canonical = project / "reference" / "long.pdf"
    before = canonical.read_bytes()
    refused = carte(case, "stage", "--path", "reference/long.pdf")
    assert refused.returncode == 2
    assert "plafond" in refused.stderr
    assert canonical.read_bytes() == before
    staged = carte(case, "stage", "--path", "reference/long.pdf", "--pages", "1")
    assert staged.returncode == 0, staged.stderr
    assert canonical.read_bytes() == before
    text = (case / "extracts" / "projet" / "reference" / "long.pdf.md").read_text(
        encoding="utf-8"
    )
    assert "<!-- page:1 " in text
    assert "<!-- page:9 " not in text
    assert "feuille 1 contient" in text
    assert "feuille 9 contient" not in text


def test_stage_all_keeps_the_whole_long_pdf(tmp_path: Path):
    project, case = build(tmp_path)
    canonical = project / "reference" / "long.pdf"
    before = canonical.read_bytes()
    span = carte(case, "stage", "--path", "reference/long.pdf", "--pages", "1-9")
    assert span.returncode == 2
    assert "plafond" in span.stderr
    entire = carte(case, "stage", "--path", "reference/long.pdf", "--pages", "all")
    assert entire.returncode == 0, entire.stderr
    assert canonical.read_bytes() == before
    text = (case / "extracts" / "projet" / "reference" / "long.pdf.md").read_text(
        encoding="utf-8"
    )
    assert "pages: all" in text
    assert "<!-- page:1 " in text
    assert "<!-- page:9 " in text
    again = carte(case, "stage", "--path", "reference/long.pdf", "--pages", "tout")
    assert again.returncode == 0, again.stderr
    assert "deja ancre" in again.stdout


def test_extract_of_a_case_source_updates_the_carte(tmp_path: Path):
    """Extraire une source de l'affaire enregistre ses mots, comme un ancrage.
    Sans projet.json, l'extraction reste valide."""
    _project, case = build(tmp_path)
    source = case / "sources" / "radio.txt"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("Le GR740 parle SpaceWire.\n", encoding="utf-8")
    extracted = run_script(
        "extract.py",
        ["--in", "sources", "--out", "extracts", "--root", ".", "--file", "radio.txt"],
        case,
    )
    assert extracted.returncode == 0, extracted.stderr
    found = carte(case, "search", "--query", "GR740")
    assert "activites/campagne/sources/radio.txt" in found.stdout

    alone = tmp_path / "seul"
    (alone / "sources").mkdir(parents=True)
    (alone / "sources" / "radio.txt").write_text("GR740\n", encoding="utf-8")
    bare = run_script(
        "extract.py",
        ["--in", "sources", "--out", "extracts", "--root", ".", "--file", "radio.txt"],
        alone,
    )
    assert bare.returncode == 0, bare.stderr


def test_stage_indexes_body_words_and_unstage_drops_them(tmp_path: Path):
    """Un PDF n'a pas de mots tant qu'il n'est pas ancre. Le second stage,
    meme deja ancre, recharge le catalogue. Le retrait les enleve."""
    project, case = build(tmp_path)
    before = carte(case, "search", "--query", "natif")
    assert "Aucun hit" in before.stdout
    staged = carte(case, "stage", "--path", "reference/long.pdf", "--pages", "all")
    assert staged.returncode == 0, staged.stderr
    found = carte(case, "search", "--query", "natif")
    assert "reference/long.pdf" in found.stdout
    cache = project / ".agent-lab" / "carte.json"
    data = json.loads(cache.read_text(encoding="utf-8"))
    data["entries"]["reference/long.pdf"]["terms"] = ""
    data["entries"]["reference/long.pdf"]["description"] = ""
    cache.write_text(json.dumps(data), encoding="utf-8")
    again = carte(case, "stage", "--path", "reference/long.pdf", "--pages", "all")
    assert "deja ancre" in again.stdout
    refound = carte(case, "search", "--query", "natif")
    assert "reference/long.pdf" in refound.stdout
    removed = carte(case, "unstage", "--path", "reference/long.pdf")
    assert removed.returncode == 0, removed.stderr
    gone = carte(case, "search", "--query", "natif")
    assert "Aucun hit" in gone.stdout


def test_changed_canonical_is_perime(tmp_path: Path):
    project, case = build(tmp_path)
    assert carte(case, "stage", "--path", "reference/bus.txt").returncode == 0
    canonical = project / "reference" / "bus.txt"
    canonical.write_text(canonical.read_text(encoding="utf-8") + "modifie\n", encoding="utf-8")
    lint = run_script("case_lint.py", ["--root", ".", "--json"], case)
    assert lint.returncode == 0, lint.stderr
    report = json.loads(lint.stdout)
    assert any(item["code"] == "PERIME" for item in report["findings"])


def test_jail_refuses_escape_and_foreign_role(tmp_path: Path):
    project, case = build(tmp_path)
    outside = tmp_path / "dehors.txt"
    outside.write_text("non\n", encoding="utf-8")
    escaped = carte(case, "get", "--path", "../dehors.txt")
    assert escaped.returncode == 5
    foreign = carte(case, "get", "--path", "secret/hors.txt")
    assert foreign.returncode == 5
    assert project.joinpath("secret", "hors.txt").read_text(encoding="utf-8") == "hors role\n"


def test_report_appends_to_subject_and_refuses_reference(tmp_path: Path):
    project, case = build(tmp_path)
    notes = project / "sujets" / "i2c" / "NOTES.md"
    before = notes.read_text(encoding="utf-8")
    added = carte(
        case,
        "report",
        "--target",
        "sujets/i2c/NOTES.md",
        "--sentence",
        "Le bus tient 3,2 V.",
    )
    assert added.returncode == 0, added.stderr
    after = notes.read_text(encoding="utf-8")
    assert after.startswith(before.strip())
    assert "### Rapport" in after
    assert "Le bus tient 3,2 V." in after
    assert after.index("Tenue") < after.index("Rapport")
    refused = carte(
        case,
        "report",
        "--target",
        "reference/bus.txt",
        "--sentence",
        "ne doit pas s'ecrire",
    )
    assert refused.returncode == 5
    assert "ne doit pas s'ecrire" not in (project / "reference" / "bus.txt").read_text(
        encoding="utf-8"
    )


def test_staged_conclusion_is_a_warning(tmp_path: Path):
    project, case = build(tmp_path)
    notes = project / "sujets" / "i2c" / "NOTES.md"
    before = notes.read_bytes()
    staged = carte(case, "stage", "--path", "sujets/i2c/NOTES.md")
    assert staged.returncode == 0, staged.stderr
    assert notes.read_bytes() == before
    (case / "output" / "note.md").write_text(
        "Tenue 3,2 V [extracts/projet/sujets/i2c/NOTES.md#page:1].\n",
        encoding="utf-8",
    )
    checked = run_script(
        "check_citations.py",
        ["--file", "output/note.md", "--root", ".", "--json"],
        case,
    )
    assert checked.returncode == 0, checked.stderr
    report = json.loads(checked.stdout)
    assert [item["code"] for item in report["findings"]] == ["CONCLUSION"]


def test_stage_lifts_the_batch_time_budget(tmp_path: Path, monkeypatch):
    """Un PDF que le lot couperait a 180 s part sans ce plafond."""
    import importlib.util

    _project, case = build(tmp_path)
    spec = importlib.util.spec_from_file_location(
        "carte_stage_budget", HOME / "scripts" / "carte.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    seen: dict[str, object] = {}
    real = module.subprocess.run

    def spy(cmd, **kwargs):
        seen["cmd"] = list(cmd)
        seen["timeout"] = kwargs.get("timeout")
        return real(cmd, **kwargs)

    monkeypatch.setattr(module.subprocess, "run", spy)
    text = module.stage(case, "reference/long.pdf", "all")
    assert "ancre :" in text
    assert "--allow-heavy" in seen["cmd"]
    assert seen["timeout"] == module.STAGE_EXTRACT_TIMEOUT_S
    assert seen["timeout"] > 180
    body = (case / "extracts" / "projet" / "reference" / "long.pdf.md").read_text(
        encoding="utf-8"
    )
    assert "<!-- page:9 " in body


def test_fts_finds_exact_identifier(tmp_path: Path, monkeypatch):
    case = tmp_path / "affaire"
    for name in ("sources", "extracts", "output", "analysis"):
        (case / name).mkdir(parents=True)
    source = case / "sources" / "spec.pdf"
    source.write_bytes(b"%PDF")
    body = (
        "<!-- page:3 method:native -->\n\n"
        "Exigence REQ-XIFU-123 sur la liaison.\n"
    )
    md = case / "extracts" / "spec.pdf.md"
    md.write_text(body, encoding="utf-8")
    meta = {
        "source": "sources/spec.pdf",
        "sha256": __import__("hashlib").sha256(source.read_bytes()).hexdigest(),
    }
    (case / "extracts" / "spec.pdf.meta.json").write_text(
        json.dumps(meta),
        encoding="utf-8",
    )
    result = carte(case, "fts", "--rebuild")
    assert result.returncode == 0, result.stderr
    hit = carte(case, "fts", "--query", '"REQ-XIFU-123"')
    assert hit.returncode == 0, hit.stderr
    assert "REQ-XIFU-123" in hit.stdout
    assert "[extracts/spec.pdf.md#page:3]" in hit.stdout
    assert "REQ-XIFU-123" in hit.stdout.split("method:", 1)[-1]


def test_fts_skips_stale_extract(tmp_path: Path):
    case = tmp_path / "affaire"
    for name in ("sources", "extracts", "output", "analysis"):
        (case / name).mkdir(parents=True)
    source = case / "sources" / "spec.pdf"
    source.write_bytes(b"new-bytes")
    md = case / "extracts" / "spec.pdf.md"
    md.write_text(
        "<!-- page:1 method:native -->\n\nREQ-STALE-999\n",
        encoding="utf-8",
    )
    meta = {"source": "sources/spec.pdf", "sha256": "deadbeef"}
    (case / "extracts" / "spec.pdf.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    carte(case, "fts", "--rebuild")
    hit = carte(case, "fts", '--query', '"REQ-STALE-999"')
    assert "aucun hit" in hit.stdout.casefold()


def test_fts_database_without_projet_json(tmp_path: Path, monkeypatch):
    case = tmp_path / "affaire"
    for name in ("sources", "extracts", "output", "analysis"):
        (case / name).mkdir(parents=True)
    local = tmp_path / "appdata"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    md = case / "extracts" / "a.pdf.md"
    md.write_text("<!-- page:1 method:native -->\n\nfoo\n", encoding="utf-8")
    (case / "extracts" / "a.pdf.meta.json").write_text(
        json.dumps({"source": "sources/a.pdf", "sha256": "x"}),
        encoding="utf-8",
    )
    (case / "sources" / "a.pdf").write_bytes(b"x")
    out = carte(case, "fts", "--rebuild")
    assert (local / "agent-lab" / "fts").is_dir()
    assert list((local / "agent-lab" / "fts").glob("*.sqlite"))


def test_fts_indexes_a_real_extract_from_extract_py(tmp_path: Path, monkeypatch):
    pymupdf = pytest.importorskip("pymupdf")
    case = tmp_path / "affaire"
    for name in ("sources", "extracts", "output", "analysis"):
        (case / name).mkdir(parents=True)
    pdf = case / "sources" / "spec.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "motunique fts77 contient assez de texte natif pour l extrait.",
        fontname="helv",
        fontsize=12,
    )
    doc.save(pdf)
    doc.close()
    ex = run_script("extract.py", ["--in", "sources", "--out", "extracts", "--root", "."], case)
    assert ex.returncode == 0, ex.stderr
    meta = json.loads((case / "extracts" / "spec.pdf.meta.json").read_text(encoding="utf-8"))
    assert meta["source"] == "spec.pdf"
    lad = tmp_path / "lad"
    monkeypatch.setenv("LOCALAPPDATA", str(lad))
    rebuild = run_script(
        "carte.py",
        ["--root", ".", "fts", "--rebuild"],
        case,
        env={"LOCALAPPDATA": str(lad)},
    )
    assert rebuild.returncode == 0, rebuild.stderr
    assert "0 extraits perimes" in rebuild.stdout or "0 extraits perimes ignores" in rebuild.stdout
    assert any(
        line.split()[0].isdigit() and int(line.split()[0]) >= 1
        for line in rebuild.stdout.splitlines()
        if "pages indexees" in line
    )


def test_extract_is_stale_accepts_both_forms_of_meta_source(tmp_path: Path):
    import importlib.util

    spec = importlib.util.spec_from_file_location("carte_mod", HOME / "scripts" / "carte.py")
    carte_mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(carte_mod)
    case = tmp_path / "c"
    (case / "sources").mkdir(parents=True)
    src = case / "sources" / "spec.pdf"
    src.write_bytes(b"payload")
    digest = carte_mod.sha256_file(src)
    meta = {"source": "spec.pdf", "sha256": digest}
    md = case / "extracts" / "x.md"
    md.parent.mkdir(parents=True)
    assert carte_mod.extract_is_stale(case, md, meta) is False
    meta2 = {"source": "sources/spec.pdf", "sha256": digest}
    assert carte_mod.extract_is_stale(case, md, meta2) is False


def test_extract_is_stale_still_detects_changes_in_both_forms(tmp_path: Path):
    import importlib.util

    spec = importlib.util.spec_from_file_location("carte_mod", HOME / "scripts" / "carte.py")
    carte_mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(carte_mod)
    case = tmp_path / "c"
    (case / "sources").mkdir(parents=True)
    src = case / "sources" / "spec.pdf"
    src.write_bytes(b"a")
    md = case / "extracts" / "x.md"
    md.parent.mkdir(parents=True)
    for rel in ("spec.pdf", "sources/spec.pdf"):
        assert carte_mod.extract_is_stale(case, md, {"source": rel, "sha256": "dead"}) is True
    assert carte_mod.extract_is_stale(case, md, {"source": "spec.pdf", "sha256": ""}) is False
    assert carte_mod.extract_is_stale(case, md, {"source": "missing.pdf", "sha256": "x"}) is True


def test_fts_query_rebuilds_an_empty_database(tmp_path: Path, monkeypatch):
    pymupdf = pytest.importorskip("pymupdf")
    case = tmp_path / "affaire"
    for name in ("sources", "extracts", "output", "analysis"):
        (case / name).mkdir(parents=True)
    lad = tmp_path / "lad"
    monkeypatch.setenv("LOCALAPPDATA", str(lad))
    empty = run_script(
        "carte.py",
        ["--root", ".", "fts", "--rebuild"],
        case,
        env={"LOCALAPPDATA": str(lad)},
    )
    assert empty.returncode == 0
    pdf = case / "sources" / "spec.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "videfix42 contient assez de texte natif pour l extrait.",
        fontname="helv",
        fontsize=12,
    )
    doc.save(pdf)
    doc.close()
    run_script("extract.py", ["--in", "sources", "--out", "extracts", "--root", "."], case)
    hit = run_script(
        "carte.py",
        ["--root", ".", "fts", "--query", "videfix42"],
        case,
        env={"LOCALAPPDATA": str(lad)},
    )
    assert hit.returncode == 0, hit.stderr
    assert "aucun hit" not in hit.stdout


def test_fts_query_skips_rebuild_when_index_nonempty(tmp_path: Path, monkeypatch):
    pymupdf = pytest.importorskip("pymupdf")
    case = tmp_path / "affaire"
    for name in ("sources", "extracts", "output", "analysis"):
        (case / name).mkdir(parents=True)
    lad = tmp_path / "lad"
    monkeypatch.setenv("LOCALAPPDATA", str(lad))
    pdf = case / "sources" / "spec.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "stableindex99 contient assez de texte natif pour l extrait.",
        fontname="helv",
        fontsize=12,
    )
    doc.save(pdf)
    doc.close()
    run_script("extract.py", ["--in", "sources", "--out", "extracts", "--root", "."], case)
    run_script(
        "carte.py",
        ["--root", ".", "fts", "--rebuild"],
        case,
        env={"LOCALAPPDATA": str(lad)},
    )
    db = list((lad / "agent-lab" / "fts").glob("*.sqlite"))[0]
    before = db.stat().st_mtime_ns
    run_script(
        "carte.py",
        ["--root", ".", "fts", "--query", "stableindex99"],
        case,
        env={"LOCALAPPDATA": str(lad)},
    )
    assert db.stat().st_mtime_ns == before


def test_reprise_dir_is_not_indexed(tmp_path: Path):
    _project, case = build(tmp_path)
    (case / "output" / "reprise").mkdir(parents=True)
    (case / "output" / "reprise" / "note.md").write_text("zorglub reprise\n", encoding="utf-8")
    (case / "output" / "note.md").write_text("quokka livrable\n", encoding="utf-8")
    z = carte(case, "search", "--query", "zorglub")
    assert "output/reprise/" not in z.stdout
    q = carte(case, "search", "--query", "quokka")
    assert "output/note.md" in q.stdout


def test_reprise_md_is_not_indexed(tmp_path: Path):
    _project, case = build(tmp_path)
    (case / "output" / "REPRISE.md").write_text("zorglub reprise\n", encoding="utf-8")
    (case / "output" / "note.md").write_text("quokka livrable\n", encoding="utf-8")
    z = carte(case, "search", "--query", "zorglub")
    assert "REPRISE.md" not in z.stdout
    q = carte(case, "search", "--query", "quokka")
    assert "output/note.md" in q.stdout


def test_fts_indexes_msg_extract_without_page_anchor(tmp_path: Path, monkeypatch):
    case = tmp_path / "affaire"
    for name in ("sources", "extracts", "output", "analysis"):
        (case / name).mkdir(parents=True)
    token = "motuniqueftsmsg77"
    (case / "sources" / "note.msg").write_bytes(b"\x00")
    md = case / "extracts" / "note.msg.md"
    md.write_text(f"# Sujet\n\n{token} dans le corps.\n", encoding="utf-8")
    meta = {
        "source": "sources/note.msg",
        "sha256": "",
        "kind": "msg",
        "unit_name": "messages",
        "messages": 1,
    }
    md.with_name("note.msg.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    lad = tmp_path / "lad"
    monkeypatch.setenv("LOCALAPPDATA", str(lad))
    rebuild = run_script(
        "carte.py",
        ["--root", ".", "fts", "--rebuild"],
        case,
        env={"LOCALAPPDATA": str(lad)},
    )
    assert rebuild.returncode == 0, rebuild.stderr
    hit = run_script(
        "carte.py",
        ["--root", ".", "fts", "--query", token],
        case,
        env={"LOCALAPPDATA": str(lad)},
    )
    assert hit.returncode == 0, hit.stderr
    assert "#mail" in hit.stdout
    assert "#page:" not in hit.stdout


def test_code_does_not_name_a_real_project():
    for relative in ("scripts/carte.py", "skills/carte/SKILL.md"):
        text = (HOME / relative).read_text(encoding="utf-8")
        assert "XIFU" not in text
        assert "Athena" not in text
