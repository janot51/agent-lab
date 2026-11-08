"""scripts/suggest.py — pistes heuristiques fin d'ingest."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from conftest import HOME, run_script


def load_suggest():
    spec = importlib.util.spec_from_file_location("suggest_mod", HOME / "scripts" / "suggest.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def case_dirs(tmp_path: Path) -> Path:
    case = tmp_path / "affaire"
    for name in ("sources", "extracts", "output", "analysis"):
        (case / name).mkdir(parents=True)
    return case


def write_extract(
    case: Path,
    rel: str,
    body: str,
    extracted_at: str,
    source_name: str | None = None,
) -> Path:
    md = case / rel
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_text(body, encoding="utf-8")
    stem = rel.removeprefix("extracts/").removesuffix(".md")
    src_name = source_name or f"{stem}.txt"
    src = case / "sources" / src_name
    src.parent.mkdir(parents=True, exist_ok=True)
    payload = f"payload-{rel}-{src_name}".encode()
    src.write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    meta = md.with_name(md.name.replace(".md", ".meta.json"))
    meta.write_text(
        json.dumps(
            {
                "source": src_name,
                "sha256": digest,
                "extracted_at": extracted_at,
            }
        ),
        encoding="utf-8",
    )
    return md


def test_build_query_quotes_each_term():
    mod = load_suggest()
    assert mod.build_query(["req-77", "alim"]) == '"req-77" OR "alim"'
    assert mod.build_query(['ab"cd']) == '"abcd"'


def test_collect_terms_filters_noise():
    mod = load_suggest()
    body = "2.5 12-05 REQ-77,\n<!-- page:1 method:native -->\n\n"
    terms = mod.collect_terms(body)
    assert terms == ["req-77"]


def test_collect_terms_ignores_yaml_frontmatter():
    mod = load_suggest()
    body = (
        "---\n"
        "extracted_at: 2026-10-23T15:00:00Z\n"
        "source: s1.txt\n"
        "---\n"
        "<!-- page:1 method:native -->\n\n"
        "REQ-88A1 alimentation stable\n"
    )
    terms = mod.collect_terms(body)
    assert "req-88a1" in terms
    assert "s1.txt" not in terms
    assert not any("2026-10-23" in t for t in terms)


def link_outside_extract(case: Path, filename: str, body: str) -> str:
    """Chemin extracts/... dont resolve() sort du dossier.

    Lien fichier quand le processus peut le créer. Sous Windows sans ce
    privilège, jonction de répertoire : Path.resolve la suit aussi.
    """
    outside = case.parent / "outside"
    outside.mkdir(exist_ok=True)
    target = outside / filename
    target.write_text(body, encoding="utf-8")
    link = case / "extracts" / filename
    try:
        link.symlink_to(target)
    except OSError as exc:
        if os.name != "nt":
            pytest.skip(f"lien symbolique refusé : {exc}")
        junction = case / "extracts" / "hors"
        made = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(junction), str(outside)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if made.returncode != 0 or not junction.exists():
            detail = (made.stderr or made.stdout or str(exc)).strip()
            pytest.skip(f"lien symbolique refusé et jonction impossible : {detail}")
        return f"extracts/hors/{filename}"
    return f"extracts/{filename}"


def test_hit_in_current_case_rejects_symlink_outside_extracts(tmp_path: Path):
    mod = load_suggest()
    case = case_dirs(tmp_path)
    rel = link_outside_extract(
        case, "escape.md", "<!-- page:1 method:native -->\n\nx\n"
    )
    assert not mod.hit_in_current_case(case, f"{rel}#page:1")


def test_folder_new_limits_to_five_recent_md(tmp_path: Path):
    case = case_dirs(tmp_path)
    (case / "extracts" / "lot").mkdir(parents=True)
    for idx in range(8):
        write_extract(
            case,
            f"extracts/lot/f{idx}.md",
            f"<!-- page:1 method:native -->\n\nID-{idx}9Z needlewordzz\n",
            f"2026-01-{idx + 1:02d}T00:00:00Z",
        )
    mod = load_suggest()
    picked = mod.expand_raw(case, "extracts/lot")
    assert len(picked) == 5
    assert {p.name for p in picked} == {f"f{i}.md" for i in range(3, 8)}
    out = run_script("suggest.py", ["--root", ".", "--new", "extracts/lot"], case)
    assert out.returncode == 0
    piste_lines = [ln for ln in out.stdout.splitlines() if ln.startswith("[ ]")]
    assert len(piste_lines) == 5
    piste_names = {ln.split(". ", 1)[1].split(" :", 1)[0] for ln in piste_lines}
    assert piste_names == {f"f{i}.md" for i in range(3, 8)}
    for ln in piste_lines:
        terms_part = ln.split(" : ", 1)[1].split(" → ", 1)[0]
        for idx in range(3, 8):
            if f"f{idx}.md" in ln:
                assert f"id-{idx}9z" in terms_part
        for idx in range(3):
            assert f"id-{idx}9z" not in terms_part
    for idx in range(3):
        assert f"f{idx}.md" not in piste_names


def test_new_symlink_outside_extracts_is_ignored(tmp_path: Path):
    case = case_dirs(tmp_path)
    rel = link_outside_extract(
        case,
        "via-link.md",
        "<!-- page:1 method:native -->\n\nREQ-91B2 alimentation\n",
    )
    out = run_script(
        "suggest.py",
        ["--root", ".", "--new", rel],
        case,
    )
    assert out.returncode == 0
    assert "REQ-91B2" not in out.stdout
    assert Path(rel).name not in out.stdout or "0 piste(s)" in out.stdout


def test_collect_terms_identifiers_then_long_words():
    mod = load_suggest()
    body = "REQ-42A9 foo <!-- page:1 method:native -->\n\nabcdefghijklmnop token"
    terms = mod.collect_terms(body)
    assert terms[0] == "req-42a9"
    assert len(terms) <= 6


def test_bad_path_exits_2(tmp_path: Path):
    case = case_dirs(tmp_path)
    for arg in ("../evil.md", "/tmp/abs.md", "extracts/../x.md", "output/x.md"):
        bad = run_script("suggest.py", ["--root", ".", "--new", arg], case)
        assert bad.returncode == 2


def test_hit_in_current_case_rejects_traversal_and_absolute(tmp_path: Path):
    mod = load_suggest()
    case = case_dirs(tmp_path)
    write_extract(
        case,
        "extracts/a.md",
        "<!-- page:1 method:native -->\n\nx\n",
        "2026-01-01T00:00:00Z",
    )
    assert not mod.hit_in_current_case(case, "../x.md#page:1")
    assert not mod.hit_in_current_case(case, "/etc/passwd#page:1")
    assert not mod.hit_in_current_case(case, "extracts/missing.md#page:1")
    assert mod.hit_in_current_case(case, "extracts/a.md#page:1")


def test_suggest_maps_sources_and_folders(tmp_path: Path):
    case = case_dirs(tmp_path)
    write_extract(
        case,
        "extracts/a.txt.md",
        "<!-- page:1 method:native -->\n\nREF-88A1 needlewordzz\n",
        "2026-03-01T00:00:00Z",
        source_name="a.txt",
    )
    write_extract(
        case,
        "extracts/b.txt.md",
        "<!-- page:1 method:native -->\n\nREF-88A1 needlewordzz copie\n",
        "2026-02-01T00:00:00Z",
        source_name="b.txt",
    )
    out = run_script(
        "suggest.py",
        ["--root", ".", "--new", "sources/a.txt", "--max-items", "4"],
        case,
    )
    assert out.returncode == 0
    assert "b.txt.md" in out.stdout
    sub = case / "extracts" / "lot"
    sub.mkdir()
    write_extract(
        case,
        "extracts/lot/one.md",
        "<!-- page:1 method:native -->\n\nREF-55B8 needlewordzz\n",
        "2026-03-01T00:00:00Z",
    )
    folder = run_script("suggest.py", ["--root", ".", "--new", "extracts/lot"], case)
    assert folder.returncode == 0
    missing = run_script(
        "suggest.py", ["--root", ".", "--new", "extracts/absent.md"], case
    )
    assert missing.returncode == 0


def test_default_picks_five_recent_excluding_mail_wiki_projet(tmp_path: Path):
    case = case_dirs(tmp_path)
    write_extract(case, "extracts/mail/a.md", "x", "2029-01-01T00:00:00Z")
    write_extract(case, "extracts/wiki/b.md", "x", "2028-01-01T00:00:00Z")
    write_extract(case, "extracts/projet/c.md", "x", "2027-01-01T00:00:00Z")
    for idx, day in enumerate(range(1, 8)):
        write_extract(
            case,
            f"extracts/doc{idx}.md",
            f"<!-- page:1 method:native -->\n\nID-{idx}0A needleword{idx}\n",
            f"2026-01-{day:02d}T00:00:00Z",
        )
    out = run_script("suggest.py", ["--root", "."], case)
    assert out.returncode == 0
    assert "extracts/mail/" not in out.stdout


def test_unavailable_when_localappdata_is_file(tmp_path: Path, monkeypatch):
    case = case_dirs(tmp_path)
    lad = tmp_path / "not-a-dir"
    lad.write_text("x", encoding="utf-8")
    out = run_script(
        "suggest.py",
        ["--root", "."],
        case,
        env={"LOCALAPPDATA": str(lad)},
    )
    assert out.returncode == 0
    assert out.stdout.strip() == "pistes indisponibles"


def test_no_piste_message(tmp_path: Path):
    case = case_dirs(tmp_path)
    write_extract(
        case,
        "extracts/lone.md",
        "<!-- page:1 method:native -->\n\nsans identifiant ni mot long\n",
        "2026-01-01T00:00:00Z",
    )
    out = run_script("suggest.py", ["--root", ".", "--new", "extracts/lone.md"], case)
    assert out.returncode == 0
    assert "Aucune piste trouvée." in out.stdout


def test_output_format_one_line_per_piste(tmp_path: Path):
    case = case_dirs(tmp_path)
    write_extract(
        case,
        "extracts/a.txt.md",
        "<!-- page:1 method:native -->\n\nREQ-77, alimentation stable\n",
        "2026-02-01T00:00:00Z",
        source_name="a.txt",
    )
    write_extract(
        case,
        "extracts/b.txt.md",
        "<!-- page:1 method:native -->\n\nREQ-77, alimentation stable aussi\n",
        "2026-01-01T00:00:00Z",
        source_name="b.txt",
    )
    out = run_script(
        "suggest.py",
        ["--root", ".", "--new", "extracts/a.txt.md"],
        case,
    )
    assert out.returncode == 0
    assert "[ ] 1." in out.stdout
    assert " → " in out.stdout
    assert "[extracts/b.txt.md#page:1]" in out.stdout


def test_suggest_links_two_extracts_sharing_identifier(tmp_path: Path):
    case = case_dirs(tmp_path)
    write_extract(
        case,
        "extracts/a.txt.md",
        "<!-- page:1 method:native -->\n\nREQ-77, alim stable\n",
        "2026-02-01T00:00:00Z",
        source_name="a.txt",
    )
    write_extract(
        case,
        "extracts/b.txt.md",
        "<!-- page:1 method:native -->\n\nREQ-77, alim stable copie\n",
        "2026-01-01T00:00:00Z",
        source_name="b.txt",
    )
    out = run_script(
        "suggest.py",
        ["--root", ".", "--new", "extracts/a.txt.md"],
        case,
    )
    assert out.returncode == 0
    assert "[extracts/b.txt.md#page:1]" in out.stdout


def test_suggest_ignores_hits_of_another_case(tmp_path: Path, monkeypatch):
    project = tmp_path / "labo"
    case_a = project / "activites" / "a"
    case_b = project / "activites" / "b"
    for case in (case_a, case_b):
        for name in ("sources", "extracts", "output", "analysis"):
            (case / name).mkdir(parents=True)
    (project / "projet.json").write_text(
        json.dumps({"roles": {"activites": ["activites"]}}),
        encoding="utf-8",
    )
    write_extract(
        case_b,
        "extracts/only_b.txt.md",
        "<!-- page:1 method:native -->\n\nREQ-77, alim\n",
        "2026-01-01T00:00:00Z",
        source_name="only_b.txt",
    )
    write_extract(
        case_a,
        "extracts/a.txt.md",
        "<!-- page:1 method:native -->\n\nREQ-77, alim\n",
        "2026-02-01T00:00:00Z",
        source_name="a.txt",
    )
    lad = tmp_path / "lad"
    run_script(
        "carte.py",
        ["--root", ".", "fts", "--rebuild"],
        case_b,
        env={"LOCALAPPDATA": str(lad)},
    )
    out = run_script(
        "suggest.py",
        ["--root", ".", "--new", "extracts/a.txt.md"],
        case_a,
        env={"LOCALAPPDATA": str(lad)},
    )
    assert out.returncode == 0
    assert "only_b" not in out.stdout


def test_suggest_finds_hits_on_a_real_extract_py_output(tmp_path: Path):
    pymupdf = pytest.importorskip("pymupdf")
    case = case_dirs(tmp_path)
    for name, token in (("a.pdf", "REQ-88Z1"), ("b.pdf", "REQ-88Z1")):
        pdf = case / "sources" / name
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text(
            (72, 72),
            f"{token} contient assez de texte natif pour l extrait.",
            fontname="helv",
            fontsize=12,
        )
        doc.save(pdf)
        doc.close()
    run_script("extract.py", ["--in", "sources", "--out", "extracts", "--root", "."], case)
    out = run_script(
        "suggest.py",
        ["--root", ".", "--new", "extracts/a.pdf.md"],
        case,
    )
    assert out.returncode == 0
    assert "b.pdf.md" in out.stdout


def test_suggest_code_does_not_name_a_real_project():
    text = (HOME / "scripts" / "suggest.py").read_text(encoding="utf-8")
    assert "XIFU" not in text
    assert "Athena" not in text


def test_at_most_three_citations_per_piste(tmp_path: Path):
    case = case_dirs(tmp_path)
    write_extract(
        case,
        "extracts/new.md",
        "<!-- page:1 method:native -->\n\nREQ-99A1 alimentation\n",
        "2026-03-01T00:00:00Z",
        source_name="new.txt",
    )
    for idx in range(5):
        write_extract(
            case,
            f"extracts/hit{idx}.md",
            f"<!-- page:1 method:native -->\n\nREQ-99A1 alimentation {idx}\n",
            f"2026-01-{idx+1:02d}T00:00:00Z",
            source_name=f"hit{idx}.txt",
        )
    out = run_script(
        "suggest.py",
        ["--root", ".", "--new", "extracts/new.md"],
        case,
    )
    line = [ln for ln in out.stdout.splitlines() if ln.startswith("[ ]")][0]
    assert line.count("[extracts/") <= 3


def test_vlm_hit_marked_a_confirmer(tmp_path: Path):
    case = case_dirs(tmp_path)
    write_extract(
        case,
        "extracts/a.md",
        "<!-- page:1 method:native -->\n\nREQ-44C2 alimentation\n",
        "2026-02-01T00:00:00Z",
    )
    (case / "extracts" / "vlm.md").write_text(
        "<!-- page:1 method:vlm -->\n\nREQ-44C2 alimentation vlm\n",
        encoding="utf-8",
    )
    out = run_script("suggest.py", ["--root", ".", "--new", "extracts/a.md"], case)
    assert "à confirmer" in out.stdout


def test_unavailable_when_fts_rebuild_fails(tmp_path: Path, capsys):
    case = case_dirs(tmp_path)
    mod = load_suggest()
    with patch.object(mod, "run_carte", return_value=None):
        code = mod.main(["--root", str(case)])
    assert code == 0
    assert "pistes indisponibles" in capsys.readouterr().out


def test_output_header_counts_pistes(tmp_path: Path):
    case = case_dirs(tmp_path)
    write_extract(
        case,
        "extracts/a.md",
        "<!-- page:1 method:native -->\n\nREF-11X2 needlewordone\n",
        "2026-02-01T00:00:00Z",
    )
    write_extract(
        case,
        "extracts/b.md",
        "<!-- page:1 method:native -->\n\nREF-11X2 needlewordone copie\n",
        "2026-01-01T00:00:00Z",
    )
    out = run_script("suggest.py", ["--root", ".", "--new", "extracts/a.md"], case)
    assert out.returncode == 0
    assert "PISTES (heuristique, à vérifier)" in out.stdout
    assert "1 piste(s)" in out.stdout


def test_suggest_emits_at_most_eight_pistes(tmp_path: Path):
    case = case_dirs(tmp_path)
    write_extract(
        case,
        "extracts/hub.md",
        "<!-- page:1 method:native -->\n\nREQ-77A1 alimentation stable\n",
        "2026-01-01T00:00:00Z",
    )
    for idx in range(10):
        write_extract(
            case,
            f"extracts/new{idx}.md",
            "<!-- page:1 method:native -->\n\nREQ-77A1 alimentation stable\n",
            f"2026-02-{idx + 1:02d}T00:00:00Z",
        )
    paths = [f"extracts/new{idx}.md" for idx in range(10)]
    out = run_script("suggest.py", ["--root", ".", "--new", *paths], case)
    assert out.returncode == 0
    lines = [ln for ln in out.stdout.splitlines() if ln.startswith("[ ]")]
    assert len(lines) == 8
    assert "8 piste(s)" in out.stdout


def _case_file_snapshot(case: Path) -> dict[str, float]:
    snap: dict[str, float] = {}
    for path in case.rglob("*"):
        if path.is_file():
            snap[path.relative_to(case).as_posix()] = path.stat().st_mtime_ns
    return snap


def test_suggest_leaves_case_tree_unchanged(tmp_path: Path):
    case = case_dirs(tmp_path)
    write_extract(
        case,
        "extracts/a.md",
        "<!-- page:1 method:native -->\n\nREQ-66D3 alimentation\n",
        "2026-02-01T00:00:00Z",
    )
    write_extract(
        case,
        "extracts/b.md",
        "<!-- page:1 method:native -->\n\nREQ-66D3 alimentation copie\n",
        "2026-01-01T00:00:00Z",
    )
    before = _case_file_snapshot(case)
    run_script("suggest.py", ["--root", ".", "--new", "extracts/a.md"], case)
    after = _case_file_snapshot(case)
    assert before == after


def test_suggest_new_extract_not_in_its_own_pistes(tmp_path: Path):
    case = case_dirs(tmp_path)
    write_extract(
        case,
        "extracts/a.txt.md",
        "<!-- page:1 method:native -->\n\nREQ-55E4 alimentation\n",
        "2026-02-01T00:00:00Z",
        source_name="a.txt",
    )
    write_extract(
        case,
        "extracts/b.txt.md",
        "<!-- page:1 method:native -->\n\nREQ-55E4 alimentation copie\n",
        "2026-01-01T00:00:00Z",
        source_name="b.txt",
    )
    out = run_script(
        "suggest.py",
        ["--root", ".", "--new", "extracts/a.txt.md"],
        case,
    )
    assert "[extracts/a.txt.md" not in out.stdout
    assert "b.txt.md" in out.stdout


def test_suggest_output_has_no_invented_citation(tmp_path: Path):
    case = case_dirs(tmp_path)
    write_extract(
        case,
        "extracts/a.txt.md",
        "<!-- page:1 method:native -->\n\nREQ-44F5 alimentation\n",
        "2026-02-01T00:00:00Z",
        source_name="a.txt",
    )
    write_extract(
        case,
        "extracts/b.txt.md",
        "<!-- page:1 method:native -->\n\nREQ-44F5 alimentation copie\n",
        "2026-01-01T00:00:00Z",
        source_name="b.txt",
    )
    out = run_script(
        "suggest.py",
        ["--root", ".", "--new", "extracts/a.txt.md"],
        case,
    )
    cites = re.findall(r"\[(extracts/[^\]]+)\]", out.stdout)
    assert cites
    fts = run_script(
        "carte.py",
        ["--root", ".", "fts", "--query", '"req-44f5"', "--limit", "12"],
        case,
    )
    assert fts.returncode == 0
    for cite in cites:
        path = cite.split("#", 1)[0]
        assert path in fts.stdout


def test_suggest_deterministic_output(tmp_path: Path):
    case = case_dirs(tmp_path)
    write_extract(
        case,
        "extracts/a.txt.md",
        "<!-- page:1 method:native -->\n\nREQ-33B2 alimentation\n",
        "2026-02-01T00:00:00Z",
        source_name="a.txt",
    )
    write_extract(
        case,
        "extracts/b.txt.md",
        "<!-- page:1 method:native -->\n\nREQ-33B2 alimentation copie\n",
        "2026-01-01T00:00:00Z",
        source_name="b.txt",
    )
    a = run_script(
        "suggest.py",
        ["--root", ".", "--new", "extracts/a.txt.md"],
        case,
    )
    b = run_script(
        "suggest.py",
        ["--root", ".", "--new", "extracts/a.txt.md"],
        case,
    )
    assert a.stdout == b.stdout


def test_fts_line_ignores_hits_from_other_cases():
    """PR19 : un hit d'une autre affaire n'a pas de crochets, suggest ne le prend pas."""
    mod = load_suggest()
    assert mod.FTS_LINE.match("- [extracts/a.md#page:2] method:native")
    assert mod.FTS_LINE.match("- [extracts/a.md#page:2] method:vlm (a confirmer)")
    other = "- (autre affaire : activites/b) extracts/m.md p.1 method:native — a confirmer, carte_stage pour citer"
    assert not mod.FTS_LINE.match(other)
    assert not mod.SEARCH_LINE.match(other)
