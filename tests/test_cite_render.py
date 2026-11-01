"""Tests cite_render : fixtures figees et numerotation des citations."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

from conftest import HOME, run_script

FIXTURE = HOME / "tests" / "fixtures" / "cite_render"


def _copy_fixture(tmp_path: Path) -> Path:
    dest = tmp_path / "affaire"
    shutil.copytree(FIXTURE, dest)
    return dest


def test_check_findings_frozen_on_fixtures(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from check_citations import check  # noqa: WPS433

    expected = json.loads((FIXTURE / "check_findings.json").read_text(encoding="utf-8"))
    for rel, want in expected.items():
        report, code, _msg = check(case, rel)
        assert code == 0, rel
        got = sorted(
            [f.as_dict() for f in report.findings],
            key=lambda x: (x["path"], x["line"], x["code"], x["value"]),
        )
        assert got == want, rel


def test_expected_json_lists_numbers_only():
    data = json.loads((FIXTURE / "expected.json").read_text(encoding="utf-8"))
    for rel, entry in data["notes"].items():
        assert isinstance(entry.get("js_scan"), bool), rel
        for cite in entry["cites"]:
            assert set(cite) == {"raw", "num", "key"}, rel
            assert cite["raw"].startswith("[") and cite["raw"].endswith("]"), rel


def test_numbers_match_expected_json(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import numbered_citations  # noqa: WPS433

    expected = json.loads((FIXTURE / "expected.json").read_text(encoding="utf-8"))
    for rel, entry in expected["notes"].items():
        text = (case / rel).read_text(encoding="utf-8")
        got = [
            {"raw": c["raw"], "num": c["num"], "key": c["key"]}
            for c in numbered_citations(text)
        ]
        assert got == entry["cites"], rel


def test_same_document_same_number_sources_and_extracts(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import numbered_citations  # noqa: WPS433

    text = (case / "output/chiffres.md").read_text(encoding="utf-8")
    nums = {c["raw"]: c["num"] for c in numbered_citations(text)}
    assert nums["[../extracts/ECSS-M-ST-10-01C15November2008.pdf.md#page:12]"] == 1
    assert nums["[../sources/ECSS-M-ST-10-01C15November2008.pdf#page:13]"] == 1


def test_mail_calcul_txt_not_numbered(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import numbered_citations  # noqa: WPS433

    text = (case / "output/mixte.md").read_text(encoding="utf-8")
    raws = {c["raw"] for c in numbered_citations(text)}
    assert "[../extracts/mail/fil.eml.md#mail]" not in raws
    assert "[../analysis/calc.py#calcul]" not in raws
    assert "[../extracts/note.txt.md#page:1]" not in raws


def test_fenced_and_front_matter_citations_ignored(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import numbered_citations  # noqa: WPS433

    text = (case / "output/mixte.md").read_text(encoding="utf-8")
    raws = [c["raw"] for c in numbered_citations(text)]
    assert raws.count("[../extracts/spec_courte.pdf.md#page:1]") == 1


def test_table_order_rows_then_cells(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import numbered_citations  # noqa: WPS433

    expected = json.loads((FIXTURE / "expected.json").read_text(encoding="utf-8"))
    text = (case / "output/tableau.md").read_text(encoding="utf-8")
    got = [{"raw": c["raw"], "num": c["num"]} for c in numbered_citations(text)]
    want = [{"raw": c["raw"], "num": c["num"]} for c in expected["notes"]["output/tableau.md"]["cites"]]
    assert got == want


def test_inline_code_numbering_gap_documented(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import numbered_citations  # noqa: WPS433

    text = (case / "output/code_inline.md").read_text(encoding="utf-8")
    raws = [c["raw"] for c in numbered_citations(text)]
    assert "[../extracts/spec_courte.pdf.md#page:1]" in raws
    assert raws.count("[../extracts/ECSS-M-ST-10-01C15November2008.pdf.md#page:12]") == 2


def test_case_insensitive_document_key(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import numbered_citations  # noqa: WPS433

    text = (case / "output/chiffres.md").read_text(encoding="utf-8")
    keys = {c["key"].lower() for c in numbered_citations(text)}
    assert len(keys) == 2


def test_bound_numbers_web_label_cuts_page_cite_binding():
    sys.path.insert(0, str(HOME / "scripts"))
    from check_citations import citations_in  # noqa: WPS433
    from cite_render import bound_numbers  # noqa: WPS433

    line = (
        "12,5 kg [../extracts/spec_courte.pdf.md#page:1] et "
        "10 kg [W1].\n"
    )
    cites = citations_in(line)
    bmap = bound_numbers(line, False, cites)
    spec = cites[0]
    nums = [raw for raw, _ in bmap.get(spec, [])]
    assert nums == ["12,5"]
    assert "10" not in nums


def test_bound_numbers_mixed_ref_web_line_does_not_bind_kg_to_ref():
    sys.path.insert(0, str(HOME / "scripts"))
    from check_citations import citations_in  # noqa: WPS433
    from cite_render import bound_numbers  # noqa: WPS433

    line = (
        "Masse [../extracts/spec_courte.pdf.md#page:1] : 10 kg [W1].\n"
    )
    cites = citations_in(line)
    bmap = bound_numbers(line, False, cites)
    spec = cites[0]
    nums = [raw for raw, _ in bmap.get(spec, [])]
    assert nums == []
    assert "10" not in nums


def test_bound_numbers_match_check_ok_findings(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from check_citations import check  # noqa: WPS433
    from cite_render import numbered_citations  # noqa: WPS433

    rel = "output/chiffres.md"
    report, code, _ = check(case, rel)
    assert code == 0
    text = (case / rel).read_text(encoding="utf-8")
    for cite in numbered_citations(text):
        nums = [raw for raw, _canon in cite["numbers"]]
        if not nums:
            continue
        line_ok = {
            f.value
            for f in report.findings
            if f.level == "ok" and f.line == cite["line"]
        }
        if not line_ok:
            continue
        assert any(n in line_ok for n in nums), cite


def test_spec_cite_has_empty_numbers_after_calcul_on_same_line(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import numbered_citations  # noqa: WPS433

    text = (
        "Calcul 3,5 [../analysis/calc.py#calcul] puis "
        "[../extracts/spec_courte.pdf.md#page:1].\n"
    )
    (case / "output" / "calc_line.md").write_text(text, encoding="utf-8")
    cites = numbered_citations(text)
    spec = next(c for c in cites if "spec_courte" in c["raw"])
    assert spec["numbers"] == []


def test_edition_of_ecss_date_tail():
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import edition_of  # noqa: WPS433

    assert (
        edition_of("extracts/ECSS-M-ST-10-01C15November2008.pdf.md")
        == "15 November 2008"
    )


def test_sources_row_label_keeps_ecss_prefix(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import render_plan  # noqa: WPS433

    plan = render_plan(case / "output/chiffres.md", case, with_title=False)
    row = next(s for s in plan["sources"] if s["num"] == 1)
    assert "ECSS-M-ST-10-01C" in row["label"]


def test_short_label_fallback(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import render_plan  # noqa: WPS433

    plan = render_plan(case / "output/mixte.md", case, with_title=False)
    labels = {row["label"] for row in plan["sources"]}
    assert any("0506" in label or "DRE" in label for label in labels)


def test_excerpt_highlights_cited_number_canon(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import render_plan  # noqa: WPS433

    plan = render_plan(case / "output/chiffres.md", case, with_title=False)
    excerpt = next(c["excerpt"] for c in plan["cites"] if c["page"] == 12)
    assert "‹" in excerpt and "›" in excerpt


def test_excerpt_prose_word_overlap(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import render_plan  # noqa: WPS433

    plan = render_plan(case / "output/prose.md", case, with_title=False)
    excerpt = plan["cites"][0]["excerpt"].lower()
    assert "review" in excerpt or "customer" in excerpt


def test_excerpt_vlm_page_a_confirmer(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import render_plan  # noqa: WPS433

    plan = render_plan(case / "output/mixte.md", case, with_title=False)
    vlm = next(c for c in plan["cites"] if c["page"] == 14)
    assert "à confirmer (vlm)" in vlm["a_confirmer"]


def test_excerpt_missing_page_is_empty(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import render_plan  # noqa: WPS433

    plan = render_plan(case / "output/mixte.md", case, with_title=False)
    missing = [c for c in plan["cites"] if c["page"] == 99]
    assert missing and all(not c["excerpt"] for c in missing)


def test_reprise_note_skipped(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import render_plan  # noqa: WPS433

    assert render_plan(case / "output/reprise/suivi.md", case)["skip"] is True
    assert render_plan(case / "output/REPRISE.md", case)["skip"] is True


def test_json_cli_output_shape(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    proc = run_script(
        "cite_render.py",
        ["--file", "output/chiffres.md", "--root", str(case), "--json"],
        case,
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert "skip" in data and "cites" in data and "sources" in data
    if data["cites"]:
        sample = data["cites"][0]
        for key in (
            "raw",
            "rank",
            "num",
            "key",
            "page",
            "label",
            "excerpt",
            "method",
            "a_confirmer",
            "office",
        ):
            assert key in sample


def test_json_cli_timing_reported(tmp_path: Path):
    case = tmp_path / "affaire"
    (case / "output").mkdir(parents=True)
    cites = []
    for index in range(200):
        cites.append(f"Mesure {index} [../extracts/spec_courte.pdf.md#page:1].")
    (case / "output" / "bulk.md").write_text("\n".join(cites), encoding="utf-8")
    (case / "extracts").mkdir()
    shutil.copy(
        FIXTURE / "extracts/spec_courte.pdf.md",
        case / "extracts/spec_courte.pdf.md",
    )
    proc = run_script(
        "cite_render.py",
        ["--file", "output/bulk.md", "--root", str(case), "--json"],
        case,
    )
    assert proc.returncode == 0
    assert "cite_render:" in proc.stderr


def test_markdown_sources_unchanged(tmp_path: Path):
    case = _copy_fixture(tmp_path)

    def digest_tree() -> dict[str, str]:
        out: dict[str, str] = {}
        for path in sorted(case.rglob("*.md")):
            rel = path.relative_to(case).as_posix()
            out[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
        return out

    before = digest_tree()
    run_script(
        "cite_render.py",
        ["--file", "output/chiffres.md", "--root", str(case), "--json"],
        case,
    )
    assert digest_tree() == before


def test_front_matter_citation_not_numbered_only_body(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import numbered_citations  # noqa: WPS433

    text = (
        "---\n"
        "cite: [../extracts/spec_courte.pdf.md#page:1]\n"
        "---\n\n"
        "Corps [../extracts/ECSS-M-ST-10-01C15November2008.pdf.md#page:12].\n"
    )
    raws = [c["raw"] for c in numbered_citations(text)]
    assert len(raws) == 1
    assert "ECSS-M-ST-10-01C15November2008" in raws[0]
    assert not any("spec_courte" in raw for raw in raws)


def test_case_insensitive_same_number_spec_courte(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import numbered_citations  # noqa: WPS433

    text = (
        "A [../extracts/Spec_Courte.pdf.md#page:1] et "
        "B [../sources/spec_courte.pdf#page:2].\n"
    )
    nums = [c["num"] for c in numbered_citations(text)]
    assert nums == [1, 1]


def test_write_office_export_leaves_markdown_sha256(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    import pymupdf

    for name in ("ECSS-M-ST-10-01C15November2008.pdf", "spec_courte.pdf"):
        pdf = case / "sources" / name
        pdf.parent.mkdir(parents=True, exist_ok=True)
        doc = pymupdf.open()
        doc.new_page()
        doc.save(pdf)
        doc.close()

    md = case / "output" / "chiffres.md"

    def digest_md() -> str:
        return hashlib.sha256(md.read_bytes()).hexdigest()

    before = digest_md()
    docx = case / "output" / "chiffres.docx"
    pdf = case / "output" / "chiffres.pdf"
    assert run_script("write_office.py", ["docx", "--in", str(md), "--out", str(docx)], case).returncode == 0
    assert run_script("write_office.py", ["pdf", "--in", str(md), "--out", str(pdf)], case).returncode == 0
    assert digest_md() == before


def test_citations_inside_generated_block_are_not_numbered():
    sys.path.insert(0, str(HOME / "scripts"))
    from cite_render import numbered_citations  # noqa: WPS433

    text = (
        "Corps 0,612 [../extracts/spec_courte.pdf.md#page:1].\n\n"
        "<!-- agent-lab:sources debut sha:0123456789ab -->\n"
        "| 9 | [../extracts/injection.pdf.md#page:1] | 1 | native | fiable |\n"
        "<!-- agent-lab:sources fin -->\n"
    )
    raws = [c["raw"] for c in numbered_citations(text)]
    assert raws == ["[../extracts/spec_courte.pdf.md#page:1]"]
