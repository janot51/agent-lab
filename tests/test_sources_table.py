"""Tests sources_table.py : bloc Sources et methodes en fin de note."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from conftest import HOME, run_script

sys.path.insert(0, str(HOME / "scripts"))

from check_citations import check, citations_in  # noqa: E402
from cite_render import render_plan  # noqa: E402

BEGIN = "<!-- agent-lab:sources debut"
END = "<!-- agent-lab:sources fin -->"

NOTE = (
    "# Note\n\n"
    "## Contexte\n\n"
    "Gain 0,612 A/W [../extracts/spec.pdf.md#page:1].\n\n"
    "## Analyse\n\n"
    "Courant 1,2 mA [../extracts/spec.pdf.md#page:3] et 3,3 V [../extracts/spec.pdf.md#page:2].\n\n"
    "Vide [../extracts/scan.pdf.md#page:1], absente [../extracts/scan.pdf.md#page:7], "
    "manquant [../extracts/absent.pdf.md#page:2].\n\n"
    "Calcul 2 x 3 = 6 [../analysis/calc.py#calcul].\n\n"
    "## References externes\n\n"
    "- [W1] https://example.org/page, consulte le 2026-10-30\n"
)


def _case(tmp_path: Path, note: str = NOTE) -> Path:
    case = tmp_path / "affaire"
    for name in ("sources", "extracts", "output/reprise"):
        (case / name).mkdir(parents=True)
    (case / "extracts" / "spec.pdf.md").write_text(
        "<!-- page:1 method:native -->\n\nGain 0,612 A/W\n\n"
        "<!-- page:2 method:layout -->\n\nTension 3,3 V\n\n"
        "<!-- page:3 method:vlm vlm_disputed:1.2 -->\n\nCourant 1,2 mA\n",
        encoding="utf-8",
    )
    (case / "extracts" / "scan.pdf.md").write_text(
        "<!-- page:1 method:none -->\n\n*(page vide)*\n", encoding="utf-8"
    )
    (case / "sources" / "spec.pdf").write_bytes(b"%PDF-1.4 spec")
    (case / "extracts" / "spec.pdf.meta.json").write_text(
        json.dumps(
            {
                "source": "spec.pdf",
                "sha256": hashlib.sha256(b"%PDF-1.4 spec").hexdigest(),
                "extracted_at": "2026-10-30T10:00:00+01:00",
                "extractor": "extract.py 2.0.1",
            }
        ),
        encoding="utf-8",
    )
    (case / "output" / "note.md").write_text(note, encoding="utf-8", newline="")
    return case


def _run(case: Path, *extra: str, rel: str = "output/note.md"):
    return run_script("sources_table.py", ["--file", rel, "--root", ".", *extra], case)


def _block(text: str) -> list[str]:
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(BEGIN))
    end = lines.index(END)
    return lines[start : end + 1]


def test_block_lists_document_page_method_status(tmp_path: Path):
    case = _case(tmp_path)
    r = _run(case, "--write")
    assert r.returncode == 0, r.stderr
    block = "\n".join(_block((case / "output" / "note.md").read_text(encoding="utf-8")))
    assert "**Sources et méthodes d'extraction**" in block
    assert "| N° | Document | Page | Méthode | Statut |" in block
    assert "| 1 | spec | 1 | native | fiable |" in block
    assert "| 1 | spec | 2 | layout | fiable |" in block
    assert "| 1 | spec | 3 | vlm contesté | à confirmer |" in block
    assert "| 2 | scan | 1 | none | à confirmer |" in block
    assert "| 2 | scan | 7 | — | non résolu (page absente) |" in block
    assert "| 3 | absent | 2 | — | non résolu (fichier absent) |" in block
    assert "- vlm contesté : désaccord entre la lecture vision et le texte natif" in block
    assert "- native : texte lu directement dans le PDF, fiable" in block
    assert "python-docx" not in block  # legende limitee aux methodes utilisees
    assert "[1] spec : source sha " + hashlib.sha256(b"%PDF-1.4 spec").hexdigest()[:8] in block
    assert "extrait le 2026-10-30, extract.py 2.0.1" in block
    assert "[2] scan : métadonnées d'extraction absentes" in block
    assert "Pages citées par méthode : native 1, layout 1, vlm contesté 1, none 1" in block
    assert "[2] scan p.7 : page absente" in block
    assert "[3] absent p.2 : fichier absent" in block
    assert "Citations hors table (mail, calcul, annotation, texte, sans crochets) : 1" in block


def test_block_has_no_heading_nor_citation_token(tmp_path: Path):
    case = _case(tmp_path)
    assert _run(case, "--write").returncode == 0
    block = _block((case / "output" / "note.md").read_text(encoding="utf-8"))
    assert not any(line.startswith("#") for line in block)
    assert not any(citations_in(line) for line in block)


def test_block_goes_after_references_externes(tmp_path: Path):
    case = _case(tmp_path)
    assert _run(case, "--write").returncode == 0
    text = (case / "output" / "note.md").read_text(encoding="utf-8")
    assert text.index("## References externes") < text.index(BEGIN)
    assert text.endswith(END + "\n")
    assert text.startswith(NOTE.rstrip("\n") + "\n\n" + BEGIN)


def test_idempotent_byte_for_byte(tmp_path: Path):
    case = _case(tmp_path)
    note = case / "output" / "note.md"
    assert _run(case, "--write").returncode == 0
    first = hashlib.sha256(note.read_bytes()).hexdigest()
    r = _run(case, "--write")
    assert r.returncode == 0
    assert "inchange" in r.stdout
    assert hashlib.sha256(note.read_bytes()).hexdigest() == first


def test_block_regenerated_when_citations_change(tmp_path: Path):
    case = _case(tmp_path)
    note = case / "output" / "note.md"
    assert _run(case, "--write").returncode == 0
    text = note.read_text(encoding="utf-8")
    note.write_text(
        text.replace("## References externes", "Encore [../extracts/spec.pdf.md#page:2].\n\n## References externes"),
        encoding="utf-8",
    )
    r = _run(case, "--write")
    assert r.returncode == 0
    assert "AVERTISSEMENT" not in r.stdout
    after = note.read_text(encoding="utf-8")
    assert after.count(BEGIN) == 1
    assert after.index("Encore") < after.index("## References externes") < after.index(BEGIN)


def test_manual_edit_is_reported_then_overwritten(tmp_path: Path):
    case = _case(tmp_path)
    note = case / "output" / "note.md"
    assert _run(case, "--write").returncode == 0
    clean = note.read_bytes()
    note.write_text(
        note.read_text(encoding="utf-8").replace("| à confirmer |", "| fiable |"),
        encoding="utf-8",
    )
    r = _run(case, "--write")
    assert r.returncode == 0
    assert "AVERTISSEMENT : retouche manuelle du bloc Sources" in r.stdout
    assert note.read_bytes() == clean


def test_preview_does_not_write(tmp_path: Path):
    case = _case(tmp_path)
    note = case / "output" / "note.md"
    before = note.read_bytes()
    r = _run(case)
    assert r.returncode == 0
    assert r.stdout.lstrip().startswith(BEGIN)
    assert note.read_bytes() == before


def test_crlf_and_bom_preserved(tmp_path: Path):
    case = _case(tmp_path, note="\ufeff" + NOTE.replace("\n", "\r\n"))
    note = case / "output" / "note.md"
    assert _run(case, "--write").returncode == 0
    data = note.read_bytes()
    assert data.startswith(b"\xef\xbb\xbf")
    assert b"\n" not in data.replace(b"\r\n", b"")
    first = hashlib.sha256(data).hexdigest()
    assert _run(case, "--write").returncode == 0
    assert hashlib.sha256(note.read_bytes()).hexdigest() == first


def test_broken_markers_are_refused(tmp_path: Path):
    case = _case(tmp_path, note=NOTE + "\n<!-- agent-lab:sources debut -->\n| 1 | spec |\n")
    note = case / "output" / "note.md"
    before = note.read_bytes()
    r = _run(case, "--write")
    assert r.returncode == 5
    assert "incomplets" in r.stderr
    assert note.read_bytes() == before


def test_refuses_reprise_notes_and_outside_output(tmp_path: Path):
    case = _case(tmp_path)
    (case / "output" / "reprise" / "note.md").write_text("- [ ] a\n", encoding="utf-8")
    (case / "output" / "REPRISE.md").write_text("- [ ] a\n", encoding="utf-8")
    (case / "NOTES.md").write_text("# notes\n", encoding="utf-8")
    for rel in ("output/reprise/note.md", "output/REPRISE.md", "NOTES.md", "../x.md", "sources/a.md"):
        r = _run(case, "--write", rel=rel)
        assert r.returncode == 2, (rel, r.stdout, r.stderr)
    assert (case / "output" / "reprise" / "note.md").read_text(encoding="utf-8") == "- [ ] a\n"
    assert _run(case, "--write", rel="output/absent.md").returncode == 3


def test_stale_extract_is_listed(tmp_path: Path):
    case = _case(tmp_path)
    (case / "sources" / "spec.pdf").write_bytes(b"%PDF-1.4 spec v2")
    assert _run(case, "--write").returncode == 0
    block = "\n".join(_block((case / "output" / "note.md").read_text(encoding="utf-8")))
    assert "[1] spec : extrait périmé" in block


def test_check_and_numbering_unchanged_by_block(tmp_path: Path):
    case = _case(tmp_path)
    before_report, code, _ = check(case, "output/note.md")
    assert code == 0
    before_plan = render_plan(case / "output" / "note.md", case)
    assert _run(case, "--write").returncode == 0
    after_report, code, _ = check(case, "output/note.md")
    assert code == 0
    assert [f.as_dict() for f in after_report.findings] == [
        f.as_dict() for f in before_report.findings
    ]
    after_plan = render_plan(case / "output" / "note.md", case)
    assert after_plan["cites"] == before_plan["cites"]
    assert after_plan["source_pages"] == before_plan["source_pages"]


def test_note_without_page_citation(tmp_path: Path):
    case = _case(tmp_path, note="# Note\n\nRien de cite.\n")
    assert _run(case, "--write").returncode == 0
    block = "\n".join(_block((case / "output" / "note.md").read_text(encoding="utf-8")))
    assert "Aucune citation de page numérotée" in block
    assert "Citations non résolues : aucune" in block
