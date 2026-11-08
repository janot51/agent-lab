"""doc_cover : pages 1 et 2 d'un PDF quelconque, rien sur le disque."""
from __future__ import annotations

import hashlib
import inspect
import sys
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "mcp"))

import agent_lab_doc as mcp  # noqa: E402
from conftest import run_script  # noqa: E402


def _pdf(path: Path, pages: list[str]) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text(pymupdf.Point(72, 72), text)
    doc.save(path)
    doc.close()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*")}


def test_pages_1_et_2_seulement(tmp_path: Path):
    pdf = tmp_path / "garde.pdf"
    _pdf(pdf, ["COUVERTURE-ALPHA", "GARDE-BETA", "CORPS-GAMMA"])
    before = _tree(tmp_path)
    digest = _sha(pdf)
    proc = run_script("extract.py", ["--cover", str(pdf)], tmp_path)
    assert proc.returncode == 0, proc.stderr
    text = proc.stdout
    assert "COUVERTURE-ALPHA" in text
    assert "GARDE-BETA" in text
    assert "CORPS-GAMMA" not in text
    assert "method:" not in text
    assert "<!-- page:" not in text
    assert "page 1" in text
    assert "page 2" in text
    assert _sha(pdf) == digest
    assert _tree(tmp_path) == before
    assert not (tmp_path / "sources").exists()
    assert not (tmp_path / "extracts").exists()


def test_une_page_signale_la_seconde_absente(tmp_path: Path):
    pdf = tmp_path / "court.pdf"
    _pdf(pdf, ["SEUL-TITRE"])
    proc = run_script("extract.py", ["--cover", str(pdf)], tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "SEUL-TITRE" in proc.stdout
    assert "page 2" in proc.stdout
    assert "absente" in proc.stdout
    assert not (tmp_path / "extracts").exists()


def test_page_sans_texte_natif(tmp_path: Path):
    pymupdf = pytest.importorskip("pymupdf")
    pdf = tmp_path / "scan.pdf"
    doc = pymupdf.open()
    doc.new_page()
    page = doc.new_page()
    page.insert_text(pymupdf.Point(72, 72), "REV-VISIBLE")
    doc.save(pdf)
    doc.close()
    proc = run_script("extract.py", ["--cover", str(pdf)], tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "(page sans texte natif)" in proc.stdout
    assert "REV-VISIBLE" in proc.stdout
    assert "method:" not in proc.stdout


def test_refus_sans_ecriture(tmp_path: Path):
    rel = run_script("extract.py", ["--cover", "garde.pdf"], tmp_path)
    assert rel.returncode == 2
    assert "relatif" in rel.stderr
    missing = run_script(
        "extract.py", ["--cover", str(tmp_path / "absent.pdf")], tmp_path
    )
    assert missing.returncode == 2
    assert "absent" in missing.stderr
    other = tmp_path / "note.txt"
    other.write_text("x", encoding="utf-8")
    bad = run_script("extract.py", ["--cover", str(other)], tmp_path)
    assert bad.returncode == 2
    assert "PDF" in bad.stderr
    assert not (tmp_path / "sources").exists()
    assert not (tmp_path / "extracts").exists()


def test_dans_une_affaire_aucun_miroir(tmp_path: Path):
    case = tmp_path / "affaire"
    (case / "sources").mkdir(parents=True)
    pdf = tmp_path / "dehors" / "garde.pdf"
    pdf.parent.mkdir()
    _pdf(pdf, ["TITRE-AFFAIRE", "GARDE-DEUX", "CORPS-TROIS"])
    before = _tree(case)
    digest = _sha(pdf)
    proc = run_script("extract.py", ["--cover", str(pdf)], case)
    assert proc.returncode == 0, proc.stderr
    assert "TITRE-AFFAIRE" in proc.stdout
    assert "GARDE-DEUX" in proc.stdout
    assert "CORPS-TROIS" not in proc.stdout
    assert _tree(case) == before
    assert _sha(pdf) == digest
    assert not (case / "extracts").exists()


def test_mcp_hors_affaire_et_dans_affaire(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    pdf = tmp_path / "garde.pdf"
    _pdf(pdf, ["TITRE-MCP", "PAGE-DEUX", "PAGE-TROIS"])
    monkeypatch.chdir(tmp_path)
    text = mcp.doc_cover(file=str(pdf), case_dir="")
    assert "TITRE-MCP" in text
    assert "PAGE-DEUX" in text
    assert "PAGE-TROIS" not in text
    assert "method:" not in text
    assert not (tmp_path / "extracts").exists()

    case = tmp_path / "affaire"
    (case / "sources").mkdir(parents=True)
    monkeypatch.chdir(case)
    again = mcp.doc_cover(file=str(pdf), case_dir=str(tmp_path / "ailleurs"))
    assert "TITRE-MCP" in again
    assert "PAGE-TROIS" not in again
    assert not (case / "extracts").exists()
    assert _tree(case) == {"sources"}


def test_garde_sans_onnxruntime(tmp_path: Path):
    """Une DLL onnxruntime cassee ne doit pas faire echouer la garde."""
    import os

    pdf = tmp_path / "garde.pdf"
    _pdf(pdf, ["TITRE-SANS-ONNX", "PAGE-DEUX"])
    blocker = tmp_path / "blocker"
    message = (
        "raise ImportError("
        "'DLL load failed while importing onnxruntime_pybind11_state: "
        "Descripteur non valide')\n"
    )
    for name in ("pymupdf4llm", "onnxruntime"):
        package = blocker / name
        package.mkdir(parents=True)
        (package / "__init__.py").write_text(message, encoding="utf-8")
    previous = os.environ.get("PYTHONPATH", "")
    pythonpath = str(blocker) if not previous else str(blocker) + os.pathsep + previous
    proc = run_script(
        "extract.py",
        ["--cover", str(pdf)],
        tmp_path,
        env={"PYTHONPATH": pythonpath},
    )
    assert proc.returncode == 0, proc.stderr
    assert "TITRE-SANS-ONNX" in proc.stdout
    assert "PAGE-DEUX" in proc.stdout
    assert "pymupdf absent" not in proc.stderr
    assert "onnxruntime" not in proc.stderr


def test_mcp_refuse_un_chemin_relatif_ou_vide():
    params = inspect.signature(mcp.doc_cover).parameters
    assert "file" in params
    assert "case_dir" in params
    assert "pages" not in params
    assert "obligatoire" in mcp.doc_cover(file="")
    refused = mcp.doc_cover(file="relatif.pdf")
    assert "relatif" in refused
    assert "ECHEC" in refused
