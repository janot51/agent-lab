"""Carte et FTS v2 : portee par affaire, fraicheur, requetes, troncature, migration."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from pathlib import Path

import pytest

from conftest import run_script

CITE_RE = re.compile(r"^- \[([^\]]+)\] method:")


def make_case(case: Path) -> Path:
    for name in ("sources", "extracts", "output", "analysis"):
        (case / name).mkdir(parents=True, exist_ok=True)
    (case / "NOTES.md").write_text("# Affaire\n", encoding="utf-8")
    return case


def write_extract(case: Path, rel: str, body: str, source_name: str | None = None) -> Path:
    """Extrait + meta comme extract.py, sans dependre de pymupdf4llm."""
    md = case / rel
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_text(body, encoding="utf-8")
    stem = rel.removeprefix("extracts/").removesuffix(".md")
    src_name = source_name or f"{stem}.txt"
    src = case / "sources" / src_name
    src.parent.mkdir(parents=True, exist_ok=True)
    payload = f"payload-{rel}".encode()
    src.write_bytes(payload)
    meta = md.with_name(md.name[:-3] + ".meta.json")
    meta.write_text(
        json.dumps({"source": src_name, "sha256": hashlib.sha256(payload).hexdigest()}),
        encoding="utf-8",
    )
    return md


def page(n: int, text: str, method: str = "native", extra: str = "") -> str:
    return f"<!-- page:{n} method:{method}{extra} -->\n\n{text}\n\n"


@pytest.fixture()
def two_cases(tmp_path: Path):
    project = tmp_path / "labo"
    (project / "ref").mkdir(parents=True)
    (project / "sujets").mkdir()
    (project / "projet.json").write_text(
        json.dumps(
            {"roles": {"reference": ["ref"], "sujets": ["sujets"], "activites": ["activites"]}}
        ),
        encoding="utf-8",
    )
    a = make_case(project / "activites" / "a")
    b = make_case(project / "activites" / "b")
    return project, a, b


def fts(case: Path, *args: str):
    return run_script("carte.py", ["--root", ".", "fts", *args], case)


def carte(case: Path, *args: str):
    return run_script("carte.py", ["--root", ".", *args], case)


def cites(stdout: str) -> list[str]:
    return [m.group(1) for line in stdout.splitlines() if (m := CITE_RE.match(line))]


def test_fts_no_leak_from_other_case(two_cases):
    _project, a, b = two_cases
    write_extract(a, "extracts/spec.md", page(3, "motalpha dans la spec de A"))
    assert fts(a, "--query", "motalpha").returncode == 0
    out = fts(b, "--query", "motalpha")
    assert out.returncode == 0, out.stderr
    assert "[extracts/spec.md" not in out.stdout
    for cite in cites(out.stdout):
        assert (b / cite.split("#", 1)[0]).is_file()
    wide = fts(b, "--query", "motalpha", "--portee", "toutes")
    assert wide.returncode == 0, wide.stderr
    assert "autre affaire : activites/a" in wide.stdout
    assert "[extracts/spec.md" not in wide.stdout


def test_fts_indexes_second_case_when_db_nonempty(two_cases):
    _project, a, b = two_cases
    write_extract(a, "extracts/a.md", page(1, "motalpha"))
    assert fts(a, "--query", "motalpha").returncode == 0
    write_extract(b, "extracts/b.md", page(1, "motbeta"))
    out = fts(b, "--query", "motbeta")
    assert "[extracts/b.md#page:1]" in out.stdout, out.stdout + out.stderr


def test_fts_purges_deleted_extract(two_cases):
    project, a, _b = two_cases
    md = write_extract(a, "extracts/gone.md", page(1, "motgone"))
    assert "[extracts/gone.md#page:1]" in fts(a, "--query", "motgone").stdout
    md.unlink()
    md.with_name("gone.meta.json").unlink()
    out = fts(a, "--query", "motgone")
    assert "aucun hit" in out.stdout, out.stdout
    conn = sqlite3.connect(project / ".agent-lab" / "fts.sqlite")
    try:
        rows = conn.execute("SELECT count(*) FROM files WHERE path LIKE '%gone.md'").fetchone()
    finally:
        conn.close()
    assert rows[0] == 0


def test_fts_identifier_with_dash_unquoted(two_cases):
    _project, a, _b = two_cases
    write_extract(a, "extracts/req.md", page(2, "Exigence REQ-77 : tenue thermique du boitier."))
    for query in ("REQ-77", "thermique REQ-77", '"REQ-77"'):
        out = fts(a, "--query", query)
        assert "[extracts/req.md#page:2]" in out.stdout, (query, out.stdout, out.stderr)


def test_fts_last_word_of_sentence(two_cases):
    _project, a, _b = two_cases
    write_extract(a, "extracts/fin.md", page(1, "La tension reste stable."))
    out = fts(a, "--query", "stable")
    assert "[extracts/fin.md#page:1]" in out.stdout, out.stdout


def test_fts_reindexes_when_md_changes_but_not_source(two_cases):
    _project, a, _b = two_cases
    md = write_extract(a, "extracts/v.md", page(1, "ancienmot"))
    assert "[extracts/v.md#page:1]" in fts(a, "--query", "ancienmot").stdout
    md.write_text(page(1, "nouveaumot plus long"), encoding="utf-8")
    st = md.stat()
    os.utime(md, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    assert "[extracts/v.md#page:1]" in fts(a, "--query", "nouveaumot").stdout
    assert "aucun hit" in fts(a, "--query", "ancienmot").stdout


def test_fts_syntax_error_is_explicit(two_cases):
    _project, a, _b = two_cases
    write_extract(a, "extracts/x.md", page(1, "abc"))
    out = fts(a, "--query", "(abc")
    assert out.returncode == 2
    assert "requete FTS invalide" in out.stderr
    assert "aucun hit" not in out.stdout


def test_fts_vlm_disputed_marked(two_cases):
    _project, a, _b = two_cases
    write_extract(
        a, "extracts/x.md", page(2, "motdispute 12.5 V", extra=" vlm_disputed:12.5")
    )
    out = fts(a, "--query", "motdispute")
    assert "- [extracts/x.md#page:2] method:native (a confirmer)" in out.stdout.splitlines()
    assert "valeurs disputees : 12.5" in out.stdout


def test_fts_truncation_is_explicit(two_cases):
    _project, a, _b = two_cases
    body = "".join(page(n, f"zzmot page {n}") for n in range(1, 31))
    write_extract(a, "extracts/long.md", body)
    first = fts(a, "--query", "zzmot", "--limit", "5")
    assert "5 sur 30 resultats, 1 affaire. Suite : offset=5" in first.stdout, first.stdout
    second = fts(a, "--query", "zzmot", "--limit", "5", "--offset", "5")
    assert second.returncode == 0, second.stderr
    assert set(cites(first.stdout)).isdisjoint(cites(second.stdout))
    assert len(cites(second.stdout)) == 5


def test_carte_accent_insensitive(two_cases):
    project, a, _b = two_cases
    (project / "sujets" / "Écart thermique.txt").write_text("Écart de mesure\n", encoding="utf-8")
    out = carte(a, "search", "--query", "ecart")
    assert "sujets/Écart thermique.txt" in out.stdout, out.stdout + out.stderr


def test_carte_truncation_is_explicit(two_cases):
    project, a, _b = two_cases
    for i in range(12):
        (project / "sujets" / f"doc{i:02d}.txt").write_text(f"zzmot {i}\n", encoding="utf-8")
    first = carte(a, "search", "--query", "zzmot")
    assert "8 sur 12 resultats" in first.stdout, first.stdout
    assert "Suite : offset=8" in first.stdout
    second = carte(a, "search", "--query", "zzmot", "--offset", "8")
    listed = [line for line in second.stdout.splitlines() if line.startswith("- sujets/doc")]
    assert len(listed) == 4, second.stdout


def test_carte_partial_fallback_is_announced(two_cases):
    project, a, _b = two_cases
    (project / "sujets" / "bus.txt").write_text("Lien spacewire du bus\n", encoding="utf-8")
    full = carte(a, "search", "--query", "spacewire bus")
    assert "sujets/bus.txt" in full.stdout
    assert "resultats partiels" not in full.stdout
    partial = carte(a, "search", "--query", "spacewire zzzabsent")
    assert partial.returncode == 0, partial.stderr
    assert "aucun resultat avec tous les mots ; resultats partiels" in partial.stdout
    assert "sujets/bus.txt" in partial.stdout


def test_migration_v1_to_v2(two_cases):
    project, a, _b = two_cases
    pdf = project / "ref" / "norme.pdf"
    pdf.write_bytes(b"%PDF-1.4 faux")
    st = pdf.stat()
    agent = project / ".agent-lab"
    agent.mkdir()
    db = agent / "fts.sqlite"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE VIRTUAL TABLE pages USING fts5(path UNINDEXED, page UNINDEXED, "
        "method UNINDEXED, cite UNINDEXED, body, tokenize=\"unicode61 tokenchars '-_.'\")"
    )
    conn.execute("CREATE TABLE files (path TEXT PRIMARY KEY, sha256 TEXT)")
    conn.execute(
        "INSERT INTO pages VALUES ('extracts/fantome.md', 1, 'native', 'x', 'motfantome')"
    )
    conn.commit()
    conn.close()
    (agent / "carte.json").write_text(
        json.dumps(
            {
                "version": 1,
                "entries": {
                    "ref/norme.pdf": {
                        "path": "ref/norme.pdf",
                        "role": "reference",
                        "kind": "fichier",
                        "layer": "reference",
                        "description": "Norme",
                        "terms": "motmigre",
                        "mtime_ns": st.st_mtime_ns,
                        "size": st.st_size,
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    out = fts(a, "--query", "motfantome")
    assert "aucun hit" in out.stdout, out.stdout + out.stderr
    conn = sqlite3.connect(db)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
    finally:
        conn.close()
    found = carte(a, "search", "--query", "motmigre")
    assert "ref/norme.pdf" in found.stdout, found.stdout + found.stderr
    assert not (agent / "carte.json").exists()
    assert (agent / "carte.json.v1").is_file()


def load_carte():
    import importlib.util

    from conftest import HOME

    spec = importlib.util.spec_from_file_location("carte_mod", HOME / "scripts" / "carte.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_index_sources_refreshes_fts(two_cases):
    project, a, _b = two_cases
    md = write_extract(a, "extracts/doc.txt.md", page(1, "motindexe"), source_name="doc.txt")
    mod = load_carte()
    mod.index_sources(a, [(a / "sources" / "doc.txt", md)])
    conn = sqlite3.connect(project / ".agent-lab" / "fts.sqlite")
    try:
        rows = conn.execute(
            "SELECT affaire, path FROM pages WHERE pages MATCH 'motindexe'"
        ).fetchall()
    finally:
        conn.close()
    assert rows == [("activites/a", "activites/a/extracts/doc.txt.md")]


def test_carte_groups_hits_by_case(two_cases):
    _project, a, b = two_cases
    write_extract(a, "extracts/x.md", page(1, "# Titre\n\nzzgroupe dans A"))
    write_extract(b, "extracts/y.md", page(1, "# Titre\n\nzzgroupe dans B"))
    out = carte(a, "search", "--query", "zzgroupe")
    assert out.returncode == 0, out.stderr
    assert "affaire activites/a :" in out.stdout
    assert "affaire activites/b :" in out.stdout
    assert "- activites/a/extracts/x.md (extrait)" in out.stdout


def test_case_of_entry():
    mod = load_carte()
    assert mod.case_of_entry("activites/b/extracts/x.md") == "activites/b"
    assert mod.case_of_entry("sujets/i2c/NOTES.md") == "sujets/i2c"
    assert mod.case_of_entry("reference/bus.txt") == ""
    assert mod.case_of_entry("extracts/x.md") == ""


def test_build_fts_match_quotes_identifiers():
    mod = load_carte()
    assert mod.build_fts_match("REQ-77") == '"REQ-77"'
    assert mod.build_fts_match("thermique REQ-77.") == 'thermique "REQ-77"'
    assert mod.build_fts_match('"req-77" OR "alim"') == '"req-77" OR "alim"'
    assert mod.build_fts_match("stab* FPGA_TOP 5.2.1") == 'stab* "FPGA_TOP" "5.2.1"'
    assert mod.build_fts_match("ecart bus", prefix=True) == "ecart* bus*"


def test_fts_portee_toutes_finds_never_queried_case(two_cases):
    _project, a, b = two_cases
    write_extract(b, "extracts/jamais.md", page(4, "motjamais"))
    default = fts(a, "--query", "motjamais")
    assert "aucun hit" in default.stdout
    wide = fts(a, "--query", "motjamais", "--portee", "toutes")
    assert "(autre affaire : activites/b) activites/b/extracts/jamais.md p.4" in wide.stdout
    assert "[" not in wide.stdout.split("(autre affaire : activites/b)", 1)[1].splitlines()[0]


def load_mcp():
    import importlib.util
    import sys

    from conftest import HOME

    spec = importlib.util.spec_from_file_location("agent_lab_doc_pr19", HOME / "mcp" / "agent_lab_doc.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules["agent_lab_doc_pr19"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_mcp_carte_tools_expose_offset_and_portee(two_cases):
    _project, a, b = two_cases
    write_extract(b, "extracts/m.md", page(1, "motmcp"))
    mod = load_mcp()
    assert "ECHEC" in mod.carte_fts("motmcp", offset="-1", case_dir=str(a))
    assert "ECHEC" in mod.carte_fts("motmcp", portee="projet", case_dir=str(a))
    assert "ECHEC" in mod.carte_search("motmcp", offset="x", case_dir=str(a))
    wide = mod.carte_fts("motmcp", portee="toutes", case_dir=str(a))
    assert "autre affaire : activites/b" in wide
    page2 = mod.carte_search("motmcp", offset="8", case_dir=str(a))
    assert "ECHEC" not in page2
