"""Tests du lint. La propriete a preserver n'est pas « interdire les .py », c'est
« interdire l'I/O documentaire tout en autorisant le calcul numerique »."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from conftest import HOME, run_script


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


def test_shell_and_network_in_analysis_are_violations(tmp_path: Path):
    """Un fit numpy reste licite. Shell et reseau, y compris `from urllib`, non."""
    marqueurs = (
        "import subprocess\nsubprocess.run(['cmd'])\n",
        "from socket import socket\n",
        "from urllib.request import urlopen\n",
        "import importlib\n",
        "import os\nos.system('type secret')\n",
    )
    for index, marqueur in enumerate(marqueurs):
        case = make_case(tmp_path / f"s{index}")
        (case / "analysis" / "fit.py").write_text(
            "import numpy as np\n" + marqueur, encoding="utf-8"
        )
        code, report = lint(case)
        assert code == 1, f"non detecte : {marqueur!r}"
        assert "PARSER" in codes(report, "violation")

    propre = make_case(tmp_path / "propre")
    (propre / "analysis" / "moyenne.py").write_text(
        "import numpy as np\nimport csv\nopen('mesures.csv')\n",
        encoding="utf-8",
    )
    code, report = lint(propre)
    assert code == 0
    assert "ANALYSE_OK" in codes(report, "info")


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


PNG_1X1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
)


def test_orphan_source_image_is_provenance_warning(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "sources" / "images").mkdir(parents=True)
    (case / "sources" / "images" / "crop.png").write_bytes(PNG_1X1)
    code, report = lint(case)
    assert code == 0
    assert "PROVENANCE" in codes(report, "warning")
    paths = {f["path"] for f in report["findings"] if f["code"] == "PROVENANCE"}
    assert any("crop.png" in p for p in paths)


def test_excerpt_image_with_parent_is_clean(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "sources" / "spec.pdf").write_bytes(b"%PDF-1.4\n")
    images = case / "sources" / "images"
    images.mkdir(parents=True)
    (images / "crop.png").write_bytes(PNG_1X1)
    (images / "crop.png.meta.json").write_text(
        json.dumps(
            {
                "produced_by": "agent-lab/stage_image.py@2.1.0",
                "kind": "excerpt",
                "dest": "sources/images/crop.png",
                "parent": "sources/spec.pdf",
                "page": 7,
                "figure": "2",
            }
        ),
        encoding="utf-8",
    )
    code, report = lint(case)
    assert code == 0
    image_hits = [
        f
        for f in report["findings"]
        if f["code"] == "PROVENANCE" and "crop.png" in f["path"]
    ]
    assert image_hits == []


def _write_mirror(case: Path, name: str, body: bytes, digest: str) -> None:
    (case / "sources" / name).write_bytes(body)
    (case / "extracts" / f"{name}.md").write_text(
        f"---\nproduced_by: extract.py test\nsha256: {digest}\n---\n\ntexte\n",
        encoding="utf-8",
    )
    (case / "extracts" / f"{name}.meta.json").write_text(
        json.dumps({"sha256": digest, "produced_by": "extract.py test"}),
        encoding="utf-8",
    )


def test_stale_extract_is_perime_warning(tmp_path: Path):
    case = make_case(tmp_path)
    body = b"nouveau\n"
    _write_mirror(case, "note.txt", body, "0" * 64)
    code, report = lint(case)
    assert code == 0
    assert "PERIME" in codes(report, "warning")
    hits = [f for f in report["findings"] if f["code"] == "PERIME"]
    assert hits[0]["path"] == "extracts/note.txt.md"
    assert "force=true" in hits[0]["fix"]


def test_fresh_extract_is_not_perime(tmp_path: Path):
    case = make_case(tmp_path)
    body = b"stable\n"
    _write_mirror(case, "note.txt", body, hashlib.sha256(body).hexdigest())
    code, report = lint(case)
    assert code == 0
    assert "PERIME" not in codes(report, "warning")


def test_wiki_extract_is_not_checked_for_staleness(tmp_path: Path):
    case = make_case(tmp_path)
    wiki = case / "extracts" / "wiki"
    wiki.mkdir(parents=True)
    (wiki / "page.md").write_text(
        "---\nproduced_by: wiki.py test\nsha256: " + ("a" * 64) + "\n---\n\n",
        encoding="utf-8",
    )
    (wiki / "page.meta.json").write_text(
        json.dumps({"sha256": "b" * 64}), encoding="utf-8"
    )
    code, report = lint(case)
    assert code == 0
    assert "PERIME" not in codes(report, "warning")


def test_output_link_without_parent_is_lien_warning(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "pv.md").write_text(
        "Voir ![schema](sources/images/a.png) et ![](extracts/spec.pdf.p2.png).\n",
        encoding="utf-8",
    )
    (case / "output" / "ok.md").write_text(
        "![schema](../sources/images/a.png)\n", encoding="utf-8"
    )
    (case / "analysis" / "note.md").write_text(
        "courbe ![](extracts/lot.pdf.p1.png)\n", encoding="utf-8"
    )
    (case / "NOTES.md").write_text(
        "![schema](sources/images/a.png)\n", encoding="utf-8"
    )
    code, report = lint(case)
    assert code == 0
    lien = [f["path"] for f in report["findings"] if f["code"] == "LIEN"]
    assert "output/pv.md" in lien
    assert "analysis/note.md" in lien
    assert "output/ok.md" not in lien
    assert "NOTES.md" not in lien


def test_reprise_legacy_warning(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "output" / "REPRISE.md").write_text("Livrable : output/x.md\n", encoding="utf-8")
    code, report = lint(case)
    assert code == 0
    rep = [f for f in report["findings"] if f["code"] == "REPRISE"]
    assert len(rep) == 1
    assert "ancien format" in rep[0]["message"]


def test_reprise_per_note_no_legacy_warning(tmp_path: Path):
    case = make_case(tmp_path)
    rep = case / "output" / "reprise"
    rep.mkdir(parents=True)
    (rep / "note.md").write_text(
        "Livrable : output/note.md\nStatut : en cours\n#page:1\n",
        encoding="utf-8",
    )
    code, report = lint(case)
    assert code == 0
    assert "REPRISE" not in codes(report, "warning")


def test_check_output_links_ignores_conform_reprise(tmp_path: Path):
    case = make_case(tmp_path)
    rep = case / "output" / "reprise"
    rep.mkdir(parents=True)
    (rep / "note.md").write_text(
        "Livrable : output/note.md\n"
        "Statut : en cours\n"
        "Prochaine étape : suite\n",
        encoding="utf-8",
    )
    (case / "output" / "note.md").write_text("ok\n", encoding="utf-8")
    code, report = lint(case)
    assert code == 0
    for finding in report["findings"]:
        path = finding["path"].replace("\\", "/")
        assert not path.startswith("output/reprise/")


def test_inventory_marks_stale_extract(tmp_path: Path):
    import importlib.util

    case = make_case(tmp_path)
    body = b"bonjour\n"
    (case / "sources" / "note.txt").write_bytes(body)
    (case / "extracts" / "note.txt.md").write_text("ancien\n", encoding="utf-8")
    (case / "extracts" / "note.txt.meta.json").write_text(
        json.dumps({"sha256": "0" * 64}), encoding="utf-8"
    )
    spec = importlib.util.spec_from_file_location(
        "agent_lab_doc_inventory", HOME / "mcp" / "agent_lab_doc.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    text = module.doc_inventory(case_dir=str(case))
    assert "[PERIME]" in text
    assert "relire l'extrait est faux" in text
    assert "force=true" in text
    assert "note.txt" in text
    names = set(module.server._tool_manager._tools)
    assert "doc_inventory" in names
    assert "file_sha256" not in names


def test_inventory_states_missing_mirror_without_ordering(tmp_path: Path):
    import importlib.util

    case = make_case(tmp_path)
    kept = b"bonjour\n"
    (case / "sources" / "deja.txt").write_bytes(kept)
    (case / "sources" / "neuf.txt").write_bytes(b"autre\n")
    (case / "extracts" / "deja.txt.md").write_text("bonjour\n", encoding="utf-8")
    (case / "extracts" / "deja.txt.meta.json").write_text(
        json.dumps({"sha256": hashlib.sha256(kept).hexdigest()}),
        encoding="utf-8",
    )
    spec = importlib.util.spec_from_file_location(
        "agent_lab_doc_inventory_mirror", HOME / "mcp" / "agent_lab_doc.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    text = module.doc_inventory(case_dir=str(case))
    assert "Sans miroir : neuf.txt" in text
    assert "A extraire seulement" not in text
    assert "DEJA EXTRAIT se lisent" in text
    assert "Ne passe pas force" in text
