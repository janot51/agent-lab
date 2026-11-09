"""Le controle de citations compare le nombre imprime, pas un ordre de grandeur."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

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


def values_for(report: dict, code: str) -> set[str]:
    return {
        f["value"]
        for f in report["findings"]
        if f["code"] == code and f.get("value")
    }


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


def test_msg_md_number_is_a_warning_not_a_measurement(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(
        case,
        "note.msg.md",
        "# Mail\n\nCorps sans chiffre.\n",
    )
    (case / "output" / "note.md").write_text(
        "Tension 3,2 V [extracts/note.msg.md#mail].\n",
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
        "web": 0,
        "modele": 0,
    }
    text = run_script(
        "check_citations.py",
        ["--file", "output/note.md", "--root", "."],
        case,
    )
    assert text.returncode == 1
    assert (
        "lies=2/3  absents=1  sans_citation=0  pages_introuvables=0  "
        "web=0  modele=0  chiffres sans etiquette : 0"
    ) in text.stdout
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


def test_web_label_is_a_warning_a_confirmer(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Des instruments comparables publient 10 à 15 kg [W1].\n\n"
        "## Références externes\n"
        "W1. Article — A. Auteur — https://example.org/a — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    web = [f for f in report["findings"] if f["code"] == "WEB"]
    assert len(web) == 1
    assert values_for(report, "WEB") == {"15"}
    assert all(f["level"] == "warning" for f in web)
    assert "à confirmer" in web[0]["message"]


def test_web_label_without_number_is_still_listed(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Voir la litterature [W1].\n\n"
        "## Références externes\n"
        "W1. Article — https://example.org/a — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert codes(report) == ["WEB"]


def test_modele_label_is_a_warning_a_confirmer(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Ordre de grandeur usuel : 0,3 W/K [MODÈLE].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert codes(report) == ["MODELE"]
    assert "modèle" in report["findings"][0]["message"]


def test_modele_without_accent_is_accepted(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Ordre de grandeur usuel : 0,3 W/K [MODELE].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert codes(report) == ["MODELE"]


def test_undefined_web_reference_is_web_ref_violation(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Des instruments comparables publient 10 kg [W1].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert "WEB_REF" in codes(report, "violation")


def test_web_definition_without_url_or_date_is_web_ref_violation(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Des instruments comparables publient 10 kg [W1].\n\n"
        "## Références externes\n"
        "W1. Article sans URL ni date\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert codes(report, "violation").count("WEB_REF") == 1


def test_duplicate_web_definition_is_web_ref_violation(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Des instruments comparables publient 10 kg [W1].\n\n"
        "## Références externes\n"
        "W1. Premier — https://example.org/a — consulté le 2026-11-01\n"
        "W1. Doublon — https://example.org/b — consulté le 2026-11-02\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    dupes = [
        f for f in report["findings"]
        if f["code"] == "WEB_REF" and "deux fois" in f["message"]
    ]
    assert len(dupes) == 1


def test_references_externes_section_is_not_a_claim(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Masse 12,5 kg [W1].\n\n"
        "## Références externes\n"
        "W1. Article — https://example.org/a — consulté le 2026-11-01\n"
        "W2. Norme ECSS — https://example.org/n — consulté le 2026-10-15\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert "SANS_CITATION" not in codes(report, "violation")
    sans_in_section = [
        f
        for f in report["findings"]
        if f["code"] == "SANS_CITATION" and f["line"] >= 4
    ]
    assert sans_in_section == []


def test_unlabelled_number_still_fails_beside_web_lines(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Des instruments comparables publient 10 kg [W1].\n"
        "La temperature est de 25 °C.\n\n"
        "## Références externes\n"
        "W1. Article — https://example.org/a — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert "SANS_CITATION" in codes(report, "violation")


def test_unlabelled_numbers_are_counted_in_report(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Température 25 °C.\nCourant 0,44 nA.\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert report["binding"]["sans_citation"] == 2
    text = run_script(
        "check_citations.py",
        ["--file", "output/note.md", "--root", "."],
        case,
    )
    assert "chiffres sans etiquette : 2" in text.stdout


def test_ref_and_web_on_same_line_bind_separately(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(
        case,
        "spec_x/spec.md",
        "<!-- page:4 method:native -->\n\nMasse seche 12,5 kg.\n",
    )
    (case / "output" / "note.md").write_text(
        "La masse seche visee est de 12,5 kg [extracts/spec_x/spec.md#page:4]. "
        "Des instruments comparables publient 10 à 15 kg [W1].\n\n"
        "## Références externes\n"
        "W1. Article — https://example.org/a — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert values_for(report, "WEB") == {"15"}
    assert values_for(report, "OK") == {"12,5"}
    assert "ABSENT" not in codes(report, "violation")


def test_web_before_ref_does_not_bind_to_ref(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(
        case,
        "a.md",
        "<!-- page:4 method:native -->\n\nMasse seche 12,5 kg.\n",
    )
    (case / "output" / "note.md").write_text(
        "10 à 15 kg [W1], contre 12,5 kg [extracts/a.md#page:4].\n\n"
        "## Références externes\n"
        "W1. Article — https://example.org/a — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert "ABSENT" not in codes(report, "violation")
    assert values_for(report, "WEB") == {"15"}
    assert values_for(report, "OK") == {"12,5"}


def test_ref_before_web_number_is_web(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(
        case,
        "a.md",
        "<!-- page:4 method:native -->\n\nMasse seche 12,5 kg.\n",
    )
    (case / "output" / "note.md").write_text(
        "12,5 kg [extracts/a.md#page:4], contre 10 à 15 kg [W1].\n\n"
        "## Références externes\n"
        "W1. Article — https://example.org/a — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert values_for(report, "WEB") == {"15"}
    assert values_for(report, "OK") == {"12,5"}


def test_ref_only_range_unchanged(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(
        case,
        "a.md",
        "<!-- page:1 method:native -->\n\nMasse 15 kg.\n",
    )
    (case / "output" / "note.md").write_text(
        "10 à 15 kg [extracts/a.md#page:1].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert "ABSENT" not in codes(report, "violation")

    write_extract(
        case,
        "a.md",
        "<!-- page:1 method:native -->\n\nMarge 2 W.\n",
    )
    (case / "output" / "note.md").write_text(
        "La version 3 a 2 W [extracts/a.md#page:1].\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert "ABSENT" not in codes(report, "violation")


def test_ref_externes_head_then_unlabelled_mass(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "## Références externes\n"
        "W1. Article — https://example.org/a — consulté le 2026-11-01\n\n"
        "La masse est de 12 kg.\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert codes(report, "violation") == ["SANS_CITATION"]
    assert report["findings"][0]["value"] == "12"


def test_ref_externes_h3_inside_section_still_checked(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "## Références externes\n"
        "W1. Article — https://example.org/a — consulté le 2026-11-01\n\n"
        "### Analyse\n"
        "La masse est de 12 kg.\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert codes(report, "violation") == ["SANS_CITATION"]


def test_ref_externes_heading_in_fence_ignored(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "La masse est de 12 kg.\n\n"
        "```markdown\n"
        "## Références externes\n"
        "```\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert "SANS_CITATION" in codes(report, "violation")
    assert values_for(report, "SANS_CITATION") == {"12"}


def test_ref_externes_definition_with_ref_citation(tmp_path: Path):
    case = make_case(tmp_path)
    write_extract(
        case,
        "a.md",
        "<!-- page:1 method:native -->\n\nMasse 12 kg.\n",
    )
    (case / "output" / "note.md").write_text(
        "## Références externes\n"
        "W1. Masse 12 kg [extracts/a.md#page:1] — https://exemple.org — "
        "consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert codes(report, "violation") == ["WEB_REF"]


def test_cite_matchers_ignore_web_labels():
    from scripts.check_citations import (
        CITE_RE,
        CITE_RE_BRACKET,
        _CITE_MATCHERS,
    )

    samples = ["[W1]", "[W12]", "[MODÈLE]", "[MODELE]"]
    for sample in samples:
        line = f"texte {sample} fin"
        for pattern in _CITE_MATCHERS:
            assert not pattern.search(line), pattern.pattern
    assert not CITE_RE.search("[W1]")
    assert not CITE_RE_BRACKET.search("[W1]")


def test_web_label_is_not_a_ref_citation():
    from scripts.check_citations import citations_in

    assert citations_in("Des sources [W1] et [W12].") == []


def test_binding_counts_include_web_and_modele(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "10 kg [W1]. Ordre 0,3 W/K [MODÈLE].\n\n"
        "## Références externes\n"
        "W1. Article — https://example.org/a — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    binding = report["binding"]
    assert binding["web"] == 1
    assert binding["modele"] == 1


def test_mcp_reports_web_and_modele_codes():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "agent_lab_doc_citations_codes", HOME / "mcp" / "agent_lab_doc.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    tools = {tool.name: tool for tool in module.server._tool_manager.list_tools()}
    desc = tools["doc_check_citations"].description or ""
    assert "WEB" in desc
    assert "MODELE" in desc
    assert "WEB_REF" in desc


def test_ref_externes_definition_numbers_surface_as_web(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Contexte sans etiquette web.\n\n"
        "## Références externes\n"
        "W1. La masse est de 12 kg — https://example.org — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert values_for(report, "WEB") == {"12"}

    (case / "output" / "note.md").write_text(
        "Contexte sans etiquette web.\n\n"
        "## Références externes\n"
        "    W1. La masse est de 12 kg — https://example.org — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert values_for(report, "WEB") == {"12"}


def test_ref_externes_definition_without_numbers_no_valued_web(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Citation [W1] dans le corps.\n\n"
        "## Références externes\n"
        "W1. Article — https://example.org/a — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert values_for(report, "WEB") == set()


def test_ref_externes_definition_never_cited_in_body_is_web_ref(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Aucune etiquette web dans le corps.\n\n"
        "## Références externes\n"
        "W1. Article — https://example.org/a — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    uncited = [
        f
        for f in report["findings"]
        if f["code"] == "WEB_REF"
        and "jamais citee" in f["message"]
    ]
    assert len(uncited) == 1
    assert "W1" in uncited[0]["message"]
    assert uncited[0]["line"] == 4


@pytest.mark.parametrize(
    "url",
    (
        "http://127.0.0.1:23119/api/users/0/items/X",
        "http://localhost/x",
        "http://LOCALHOST:8080/x",
        "http://127.1/x",
        "http://127.5.6.7/x",
        "http://localhost./x",
        "http://foo.localhost/x",
        "http://[::1]/x",
        "http://[::]/x",
        "http://[0:0:0:0:0:0:0:1]/x",
        "http://[::ffff:127.0.0.1]/x",
        "http://0.0.0.0/x",
    ),
)
def test_web_definition_local_url_is_violation(tmp_path: Path, url: str):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        f"Texte [W1].\n\n## Références externes\n"
        f"W1. Titre — {url} — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    web_refs = [f for f in report["findings"] if f["code"] == "WEB_REF"]
    assert len(web_refs) == 1
    assert "URL locale" in web_refs[0]["message"]
    assert "pas une source verifiable" in web_refs[0]["message"]


def test_web_definition_invalid_url_is_violation(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Texte [W1].\n\n## Références externes\n"
        "W1. Titre — http://[x — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 1
    assert any(
        f["code"] == "WEB_REF"
        and "URL invalide" in f["message"]
        and "pas une source verifiable" in f["message"]
        for f in report["findings"]
    )


def test_public_host_starting_like_local_is_valid(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "x [W1] [W2] [W3].\n\n## Références externes\n"
        "W1. A — https://127.example.org/x — consulté le 2026-11-01\n"
        "W2. B — https://127.example.com/x — consulté le 2026-11-01\n"
        "W3. C — https://localhost.example.org/x — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert not any(
        f["code"] == "WEB_REF" and "URL locale" in f["message"]
        for f in report["findings"]
    )


def test_zotero_style_definition_is_valid(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "note.md").write_text(
        "Mesure [W1].\n\n## Références externes\n"
        "W1. Article — https://doi.org/10.1/x — "
        "zotero://select/library/items/ABCD1234 — consulté le 2026-11-01\n",
        encoding="utf-8",
    )
    code, report = check(case)
    assert code == 0
    assert not any(f["code"] == "WEB_REF" for f in report["findings"])
