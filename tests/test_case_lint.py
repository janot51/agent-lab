"""Tests du lint. La propriete a preserver n'est pas « interdire les .py », c'est
« interdire l'I/O documentaire tout en autorisant le calcul numerique »."""
from __future__ import annotations

import json
from pathlib import Path

from conftest import run_script


def make_case(root: Path) -> Path:
    for name in ("sources", "extracts", "output", "analysis"):
        (root / name).mkdir(parents=True, exist_ok=True)
    (root / "AGENTS.md").write_text("# Affaire\n", encoding="utf-8")
    (root / "NOTES.md").write_text("# NOTES\n", encoding="utf-8")
    return root


def lint(root: Path, *extra: str) -> tuple[int, dict]:
    result = run_script("case_lint.py", ["--root", ".", "--json", *extra], root)
    return result.returncode, json.loads(result.stdout)


def codes(report: dict, level: str) -> set[str]:
    return {f["code"] for f in report["findings"] if f["level"] == level}


def test_clean_case_passes(tmp_path: Path):
    code, report = lint(make_case(tmp_path))
    assert code == 0
    assert codes(report, "violation") == set()


def test_numerical_analysis_is_allowed(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "analysis" / "fit.py").write_text(
        "import numpy as np\nfrom scipy.optimize import curve_fit\n", encoding="utf-8"
    )
    code, report = lint(case)
    assert code == 0, "un script de calcul legitime ne doit pas bloquer"
    assert "ANALYSE_OK" in codes(report, "info")


def test_parser_in_analysis_is_still_a_violation(tmp_path: Path):
    """C'est la condition qui distingue l'analyse du parser deguise : le
    couloir analysis/ n'est pas un passe-droit."""
    case = make_case(tmp_path)
    (case / "analysis" / "utils.py").write_text(
        "import numpy as np\nimport pdfplumber\n", encoding="utf-8"
    )
    code, report = lint(case)
    assert code == 1
    assert "PARSER" in codes(report, "violation")


def test_code_outside_analysis_is_a_violation(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "helper.py").write_text("print('rien de mal')\n", encoding="utf-8")
    code, report = lint(case)
    assert code == 1
    assert "HORS_COULOIR" in codes(report, "violation")


def test_every_document_library_is_caught(tmp_path: Path):
    marqueurs = (
        "import fitz",
        "import pymupdf",
        "import pdfplumber",
        "from docx import Document",
        "from pptx import Presentation",
        "import openpyxl",
        "import xlrd",
        "from markitdown import MarkItDown",
        "df.read_excel('x.xlsx')",
        "subprocess.run(['soffice', '--convert-to', 'pdf'])",
    )
    for index, marqueur in enumerate(marqueurs):
        case = make_case(tmp_path / f"c{index}")
        (case / "analysis" / "x.py").write_text(marqueur + "\n", encoding="utf-8")
        code, report = lint(case)
        assert code == 1, f"non detecte : {marqueur}"
        assert "PARSER" in codes(report, "violation")


def test_duplicated_toolbox_is_a_violation(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "requirements.txt").write_text("pymupdf\n", encoding="utf-8")
    (case / ".venv").mkdir()
    code, report = lint(case)
    assert code == 1
    assert "TOOLBOX_LOCALE" in codes(report, "violation")


def test_untraceable_extract_and_stray_binary_are_warnings(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "extracts" / "bricole.md").write_text("# a la main\n", encoding="utf-8")
    (case / "egare.pdf").write_bytes(b"%PDF-1.4\n")
    code, report = lint(case)
    assert code == 0, "des avertissements ne doivent pas bloquer par defaut"
    assert {"PROVENANCE", "RANGEMENT"} <= codes(report, "warning")
    code_strict, _ = lint(case, "--strict")
    assert code_strict == 1, "--strict doit rendre les avertissements bloquants"


def test_missing_context_files_are_flagged(tmp_path: Path):
    case = tmp_path / "nu"
    (case / "sources").mkdir(parents=True)
    code, report = lint(case)
    assert "CONTEXTE" in codes(report, "warning")
    assert "STRUCTURE" in codes(report, "warning")


def test_notebook_parsers_are_caught(tmp_path: Path):
    """Un parser cache dans un notebook reste un parser."""
    case = make_case(tmp_path)
    (case / "analysis" / "essai.ipynb").write_text(
        json.dumps({"cells": [{"source": ["import fitz\n"]}]}), encoding="utf-8"
    )
    code, report = lint(case)
    assert code == 1
    assert "PARSER" in codes(report, "violation")
