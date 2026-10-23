"""scripts/suggest.py — pistes heuristiques fin d'ingest."""
from __future__ import annotations

import hashlib
import importlib.util
import json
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


def write_extract(case: Path, rel: str, body: str, extracted_at: str) -> Path:
    md = case / rel
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_text(body, encoding="utf-8")
    stem = rel.removeprefix("extracts/").removesuffix(".md")
    src = case / "sources" / f"{stem}.pdf"
    src.parent.mkdir(parents=True, exist_ok=True)
    payload = f"payload-{rel}".encode()
    src.write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    meta = md.with_name(md.name.replace(".md", ".meta.json"))
    meta.write_text(
        json.dumps(
            {
                "source": src.relative_to(case / "sources").as_posix(),
                "sha256": digest,
                "extracted_at": extracted_at,
            }
        ),
        encoding="utf-8",
    )
    return md


def test_build_query_joins_or_and_strips_inner_quotes():
    mod = load_suggest()
    assert mod.build_query(['ab"cd', "term2"]) == '"abcd" OR "term2"'


def test_collect_terms_identifiers_then_long_words():
    mod = load_suggest()
    body = "REQ-42A9 foo <!-- page:1 method:native -->\n\nabcdefghijklmnop token"
    terms = mod.collect_terms(body)
    assert terms[0] == "req-42a9"
    assert any(len(t) >= 5 for t in terms)
    assert len(terms) <= 6


def test_collect_terms_skips_identifier_without_digit_and_letter():
    mod = load_suggest()
    body = "only-letters-here abcdefghijklmnopqrst"
    terms = mod.collect_terms(body)
    assert all("only-letters-here" != t or len(t) >= 5 for t in terms)
    assert not any(t == "only-letters-here" for t in terms)


def test_bad_path_exits_2(tmp_path: Path):
    case = case_dirs(tmp_path)
    bad = run_script("suggest.py", ["--root", ".", "--new", "../evil.md"], case)
    assert bad.returncode == 2
    outside = run_script("suggest.py", ["--root", ".", "--new", "output/x.md"], case)
    assert outside.returncode == 2


def test_sources_path_maps_to_extract_md(tmp_path: Path):
    case = case_dirs(tmp_path)
    write_extract(
        case,
        "extracts/spec.pdf.md",
        "<!-- page:1 method:native -->\n\nREF-99Z1 sharedneedleword\n",
        "2026-01-02T00:00:00Z",
    )
    write_extract(
        case,
        "extracts/other.pdf.md",
        "<!-- page:1 method:native -->\n\nREF-99Z1 sharedneedleword aussi\n",
        "2026-01-01T00:00:00Z",
    )
    out = run_script(
        "suggest.py",
        ["--root", ".", "--new", "sources/spec.pdf", "--max-items", "4"],
        case,
    )
    assert out.returncode == 0
    assert "PISTES" in out.stdout
    assert "extracts/other.pdf.md" in out.stdout
    assert "extracts/spec.pdf.md" not in out.stdout.split("extracts/other")[0]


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
    assert "extracts/wiki/" not in out.stdout
    assert "extracts/projet/" not in out.stdout


def test_unavailable_when_localappdata_is_file(tmp_path: Path, monkeypatch):
    case = case_dirs(tmp_path)
    lad = tmp_path / "not-a-dir"
    lad.write_text("x", encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(lad))
    out = run_script(
        "suggest.py",
        ["--root", "."],
        case,
        env={"LOCALAPPDATA": str(lad)},
    )
    assert out.returncode == 0
    assert out.stdout.strip() == "pistes indisponibles"


def test_unavailable_when_fts_rebuild_fails(tmp_path: Path):
    case = case_dirs(tmp_path)
    mod = load_suggest()
    with patch.object(mod, "run_carte", return_value=None):
        code = mod.main(["--root", str(case)])
    assert code == 0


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
    assert "piste(s)" in out.stdout


def test_folder_new_takes_md_files(tmp_path: Path):
    case = case_dirs(tmp_path)
    sub = case / "extracts" / "lot"
    sub.mkdir(parents=True)
    write_extract(
        case,
        "extracts/lot/one.md",
        "<!-- page:1 method:native -->\n\nREF-55B8 needlewordzz\n",
        "2026-03-01T00:00:00Z",
    )
    write_extract(
        case,
        "extracts/other.md",
        "<!-- page:1 method:native -->\n\nREF-55B8 needlewordzz\n",
        "2026-02-01T00:00:00Z",
    )
    out = run_script("suggest.py", ["--root", ".", "--new", "extracts/lot"], case)
    assert out.returncode == 0
    assert "extracts/other.md" in out.stdout
