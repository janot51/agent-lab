"""Le controle de citations compare le nombre imprime, pas un ordre de grandeur."""
from __future__ import annotations

import json
from pathlib import Path

from conftest import HOME, run_script


def make_case(root: Path) -> Path:
    for name in ("sources", "extracts", "output", "analysis"):
        (root / name).mkdir(parents=True, exist_ok=True)
    (root / "NOTES.md").write_text("# NOTES\n", encoding="utf-8")
    return root


def write_extract(case: Path, rel: str, body: str) -> None:
    path = case / "extracts" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def check(case: Path, *extra: str) -> tuple[int, dict]:
    result = run_script(
        "check_citations.py",
        ["--file", "output/note.md", "--root", ".", "--json", *extra],
        case,
    )
    if result.returncode == 2 or not result.stdout.strip():
        return result.returncode, {"stderr": result.stderr, "findings": []}
    return result.returncode, json.loads(result.stdout)


def codes(report: dict, level: str | None = None) -> list[str]:
    return [
        f["code"]
        for f in report["findings"]
        if level is None or f["level"] == level
    ]


PAGE = """<!-- page:2 method:layout -->

| Lambda (nm) | R (A/W) |
|---|---|
| 905 | 0,612 |

Polarisation : 5 V. Courant 0,44 nA.
"""


def test_printed_number_matches_comma_or_dot(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(case, "datasheet.pdf.md", PAGE)
    (case / "output" / "note.md").write_text(
        "Responsivité 0.612 A/W [../extracts/datasheet.pdf.md#page:2].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert codes(report) == ["OK"]


def test_factor_1000_is_absent(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(case, "datasheet.pdf.md", PAGE)
    (case / "output" / "note.md").write_text(
        "Responsivité 612 A/W [extracts/datasheet.pdf.md#page:2].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert codes(report, "violation") == ["ABSENT"]


def test_si_conversion_after_the_citation_is_not_rechecked(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(case, "datasheet.pdf.md", PAGE)
    (case / "output" / "note.md").write_text(
        "Polarisation 5 V [extracts/datasheet.pdf.md#page:2] soit 5000 mV.\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert codes(report) == ["OK"]
    assert report["findings"][0]["value"] == "5"


def test_table_row_checks_every_number_before_the_citation(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(case, "datasheet.pdf.md", PAGE)
    (case / "output" / "note.md").write_text(
        "| 905 | 0,700 | [extracts/datasheet.pdf.md#page:2] |\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    absent = [f for f in report["findings"] if f["code"] == "ABSENT"]
    assert [f["value"] for f in absent] == ["0,700"]
    assert any(f["code"] == "OK" and f["value"] == "905" for f in report["findings"])


def test_two_citations_on_one_line(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(case, "datasheet.pdf.md", PAGE)
    (case / "output" / "note.md").write_text(
        "0,612 A/W [extracts/datasheet.pdf.md#page:2], "
        "courant 0,44 nA [sources/datasheet.pdf#page:2].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert codes(report) == ["OK", "OK"]


def test_missing_page_and_missing_file(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(case, "datasheet.pdf.md", PAGE)
    (case / "output" / "note.md").write_text(
        "0,612 A/W [extracts/datasheet.pdf.md#page:9].\n"
        "1,2 V [extracts/absent.pdf.md#page:1].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert codes(report, "violation") == ["PAGE", "FICHIER"]


def test_uncited_measurement_fails_but_a_year_does_not(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Essai du 12 septembre 2026.\nTempérature 25 °C.\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert codes(report, "violation") == ["SANS_CITATION"]
    assert report["findings"][0]["value"] == "25"


def test_vlm_match_is_a_warning_not_a_failure(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(
        case,
        "scan.pdf.md",
        "<!-- page:1 method:vlm vlm_disputed:1,97 -->\n\n1,97\n",
    )
    (case / "output" / "note.md").write_text(
        "NEP 1.97 pW/rtHz [extracts/scan.pdf.md#page:1].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert codes(report) == ["A_CONFIRMER"]


def test_wiki_match_is_memory_not_a_measurement(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(
        case,
        "wiki/ATHENA/1_proc.md",
        "<!-- page:1 method:native -->\n\nProcédure : 3,2 V.\n",
    )
    (case / "output" / "note.md").write_text(
        "Tension 3,2 V [extracts/wiki/ATHENA/1_proc.md#page:1].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert codes(report) == ["WIKI"]


def test_mail_number_is_a_warning_not_a_measurement(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(
        case,
        "mail/2026-09-27_carte-ep.md",
        "---\nlayer: memoire\n---\n\nPas de chiffre ici.\n",
    )
    (case / "output" / "note.md").write_text(
        "Tension 3,2 V [extracts/mail/2026-09-27_carte-ep.md#mail].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert codes(report) == ["MAIL"]


def test_missing_mail_extract_is_a_file_error(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "3,2 V [extracts/mail/absent.md#mail].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert codes(report) == ["FICHIER"]


SHEET = """<!-- page:1 method:calamine -->

| Voie | R (A/W) |
|---|---|
| 1 | 0,400 |
| 2 | 0,450 |
"""


def test_derived_mean_is_a_calcul_warning(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(case, "measures.xlsx.md", SHEET)
    (case / "analysis" / "moyenne_responsivite.py").write_text(
        "print('moyenne')\n", encoding="utf-8"
    )
    (case / "output" / "note.md").write_text(
        "| 0,400 | 0,450 | [../extracts/measures.xlsx.md#page:1] |\n"
        "Moyenne 0,425 A/W [../analysis/moyenne_responsivite.py#calcul].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert codes(report) == ["OK", "OK", "CALCUL"]
    assert report["binding"]["lies"] == 2
    assert report["binding"]["checked"] == 2


def test_derived_mean_cited_on_the_sheet_is_absent(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(case, "measures.xlsx.md", SHEET)
    (case / "output" / "note.md").write_text(
        "Moyenne 0,425 A/W [../extracts/measures.xlsx.md#page:1].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert codes(report) == ["ABSENT"]


def test_derived_mean_without_citation_fails(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Moyenne 0,425 A/W.\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert codes(report) == ["SANS_CITATION"]


def test_missing_analysis_script_is_a_file_error(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(case, "measures.xlsx.md", SHEET)
    (case / "output" / "note.md").write_text(
        "Moyenne 0,425 A/W [../analysis/moyenne_responsivite.py#calcul].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert codes(report) == ["FICHIER"]
    assert any(
        "script d'analyse" in f.get("message", "")
        for f in report["findings"]
    )


def test_analysis_path_escape_is_a_file_error(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "analysis" / "moyenne_responsivite.py").write_text(
        "print('moyenne')\n", encoding="utf-8"
    )
    (case / "output" / "note.md").write_text(
        "0,425 A/W [../analysis/../secrets.py#calcul].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert codes(report) == ["FICHIER"]


def test_table_ecss_identifiers_are_not_measurements(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "| ECSS-M-ST-10 | ECSS-E-ST-10-06 | Table F-1 |\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert report["findings"] == []


def test_table_isolated_integer_still_needs_citation(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text("| 10 |\n", encoding="utf-8")
    code, report = check(case)
    assert code == 1
    assert codes(report, "violation") == ["SANS_CITATION"]
    assert report["findings"][0]["value"] == "10"


def test_citation_without_number_is_sans_valeur_only(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(case, "spec.pdf.md", PAGE)
    (case / "output" / "note.md").write_text(
        "Contexte [extracts/spec.pdf.md#page:2].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert codes(report) == ["SANS_VALEUR"]


def test_refuses_a_draft_outside_output(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "extracts" / "note.md").write_text("0,612\n", encoding="utf-8")
    result = run_script(
        "check_citations.py",
        ["--file", "extracts/note.md", "--root", "."],
        case,
    )
    assert result.returncode == 2
    assert "output/" in result.stderr


def test_binding_rate_is_informative_and_verdict_stays_hard(tmp_path: Path):
    """Un ABSENT reste un échec même si la plupart des nombres sont liés."""
    case = make_case(tmp_path)
    write_extract(case, "datasheet.pdf.md", PAGE)
    (case / "output" / "note.md").write_text(
        "0.612 A/W [extracts/datasheet.pdf.md#page:2]. "
        "5 V [extracts/datasheet.pdf.md#page:2]. "
        "612 mA [extracts/datasheet.pdf.md#page:2].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert report["verdict"].startswith("A REPRENDRE")
    binding = report["binding"]
    assert binding == {
        "lies": 2,
        "checked": 3,
        "absents": 1,
        "sans_citation": 0,
        "pages_introuvables": 0,
    }
    text = run_script(
        "check_citations.py",
        ["--file", "output/note.md", "--root", "."],
        case,
    )
    assert text.returncode == 1
    assert "lies=2/3  absents=1  sans_citation=0  pages_introuvables=0" in text.stdout
    assert "A REPRENDRE" in text.stdout


def _write_meta(case: Path, rel_md: str, payload: dict) -> None:
    path = case / "extracts" / rel_md
    meta = path.with_name(path.name[:-3] + ".meta.json")
    meta.write_text(json.dumps(payload), encoding="utf-8")


def test_span_check_requires_meta_numbers(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(case, "datasheet.pdf.md", PAGE)
    (case / "output" / "note.md").write_text(
        "Responsivité 0.612 A/W [extracts/datasheet.pdf.md#page:2].\n",
        encoding="utf-8",
    )
    _write_meta(
        case,
        "datasheet.pdf.md",
        {
            "numbers": [
                {
                    "page": 2,
                    "text": "5",
                    "unit": "V",
                    "bbox": [10, 20, 30, 40],
                    "origin": "pdf",
                    "method": "native",
                }
            ]
        },
    )
    code, report = check(case)
    assert code == 1
    assert codes(report, "violation") == ["ABSENT"]
    assert "spans" in report["findings"][0]["message"]
    _write_meta(
        case,
        "datasheet.pdf.md",
        {
            "numbers": [
                {
                    "page": 2,
                    "text": "0,612",
                    "unit": None,
                    "bbox": [10, 20, 40, 32],
                    "origin": "pdf",
                    "method": "native",
                }
            ]
        },
    )
    code, report = check(case)
    assert code == 0
    assert codes(report) == ["OK"]


def test_old_extract_without_numbers_stays_text_only(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(case, "datasheet.pdf.md", PAGE)
    (case / "output" / "note.md").write_text(
        "Responsivité 0.612 A/W [extracts/datasheet.pdf.md#page:2].\n",
        encoding="utf-8",
    )
    _write_meta(case, "datasheet.pdf.md", {"sha256": "ancien", "needs_ocr": False})
    code, report = check(case)
    assert code == 0
    assert codes(report) == ["OK"]


def test_mcp_returns_the_machine_verdict(tmp_path: Path):
    import importlib.util

    case = make_case(tmp_path)
    write_extract(case, "datasheet.pdf.md", PAGE)
    (case / "output" / "note.md").write_text(
        "612 A/W [extracts/datasheet.pdf.md#page:2].\n",
        encoding="utf-8",
    )
    spec = importlib.util.spec_from_file_location(
        "agent_lab_doc_citations", HOME / "mcp" / "agent_lab_doc.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    text = module.doc_check_citations(file="output/note.md", case_dir=str(case))
    assert "[ABSENT]" in text
    assert "A REPRENDRE" in text


CNES_REL = (
    "projet/1.Référence/020. DD/"
    "XIFU-DD-40000-00820-CNES Is2 XIFU DJD Vol6 Command Control.pdf.md"
)
CNES_CITE = f"[../extracts/{CNES_REL}#page:65]"


def test_cnes_path_with_spaces_in_brackets_ok(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(
        case,
        CNES_REL,
        "<!-- page:65 method:native -->\n\nDebit SPW 5 V.\n",
    )
    (case / "output" / "note.md").write_text(
        f"Tension 5 V {CNES_CITE}.\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert "SANS_CITATION" not in codes(report)
    assert "ABSENT" not in codes(report, "violation")


def test_cnes_path_without_brackets_is_sans_citation(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(
        case,
        CNES_REL,
        "<!-- page:65 method:native -->\n\nTension 5 V.\n",
    )
    naked = f"../extracts/{CNES_REL}#page:65"
    (case / "output" / "note.md").write_text(
        f"Tension 5 V {naked}.\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert "SANS_CITATION" in codes(report, "violation")


def test_two_spaced_citations_on_one_line(tmp_path: Path):
    case = make_case(tmp_path)
    rel_a = CNES_REL
    rel_b = "projet/1.Référence/020. DD/XIFU DJD Vol6 Command Control.pdf.md"
    write_extract(
        case,
        rel_a,
        "<!-- page:65 method:native -->\n\nTension 5 V.\n",
    )
    write_extract(
        case,
        rel_b,
        "<!-- page:66 method:native -->\n\nCourant 0,44 nA.\n",
    )
    cite_a = f"[../extracts/{rel_a}#page:65]"
    cite_b = f"[../extracts/{rel_b}#page:66]"
    (case / "output" / "note.md").write_text(
        f"Tension 5 V {cite_a}, courant 0,44 nA {cite_b}.\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert codes(report).count("OK") == 2
