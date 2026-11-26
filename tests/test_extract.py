"""Tests d'extraction. Chacun verifie une propriete dont la perte serait
silencieuse en production, pas la simple absence d'exception."""
from __future__ import annotations

import json
import os
import re
import struct
import subprocess
import unicodedata
from pathlib import Path

import pytest

from conftest import run_script

ANCHOR = re.compile(r"<!-- page:(\d+) method:(\w+)([^>]*)-->")


def read_extract(case: Path, name: str) -> str:
    return (case / "extracts" / (name + ".md")).read_text(encoding="utf-8")


def methods_of(text: str) -> dict[int, str]:
    return {int(page): method for page, method, _ in ANCHOR.findall(text)}


class _FakeStdin:
    def write(self, _data: str) -> int:
        return 0

    def flush(self) -> None:
        return None

    def close(self) -> None:
        return None


class _FakeStdout:
    def __init__(self, lines: list[str]) -> None:
        self._lines = list(lines)

    def readline(self) -> str:
        if not self._lines:
            return ""
        return self._lines.pop(0)


class _FakeWorker:
    def __init__(self, lines: list[str]) -> None:
        self.stdout = _FakeStdout(lines)
        self.stdin = _FakeStdin()
        self.stderr = None
        self.returncode: int | None = None
        self.killed = False

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        self.returncode = 0 if not self.killed else -9
        return self.returncode

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9


def _load_extract():
    import sys

    scripts = str(Path(__file__).resolve().parent.parent / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import extract

    return extract


def test_supervise_files_skips_mupdf_noise_before_json(tmp_path: Path, caplog):
    """Une ligne MuPDF sur le canal JSON ne tue pas le worker."""
    extract = _load_extract()
    src = tmp_path / "sources"
    src.mkdir()
    pdf = src / "doc.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    payload = {
        "source": "doc.pdf",
        "status": "ok",
        "extract": "texte lu",
        "warnings": [],
    }
    worker = _FakeWorker(
        [
            json.dumps({"ready": True}) + "\n",
            "MuPDF error: format error: No default Layer config\n",
            json.dumps(payload) + "\n",
        ]
    )
    with caplog.at_level("WARNING"):
        entries, code, message = extract.supervise_files(
            [pdf],
            src,
            180.0,
            lambda: worker,
            extract.heavy_extract_entry,
        )
    assert "No default Layer config" not in caplog.text
    assert code == 0
    assert message == ""
    assert entries[0]["status"] == "ok"
    assert entries[0]["extract"] == "texte lu"
    assert any(line.startswith("MuPDF error:") for line in entries[0]["warnings"])
    assert worker.killed is False


def test_supervise_files_eof_after_noise_is_not_a_budget(tmp_path: Path):
    """Sans JSON, le message ne pretend pas que le plafond de 180 s est tombe."""
    extract = _load_extract()
    src = tmp_path / "sources"
    src.mkdir()
    pdf = src / "doc.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    worker = _FakeWorker(
        [
            json.dumps({"ready": True}) + "\n",
            "MuPDF error: format error: No default Layer config\n",
        ]
    )
    entries, code, message = extract.supervise_files(
        [pdf],
        src,
        180.0,
        lambda: worker,
        extract.heavy_extract_entry,
    )
    assert code == 0
    assert message == ""
    warnings = " ".join(entries[0]["warnings"])
    assert entries[0]["status"] == "heavy"
    assert "180" not in warnings
    assert "interrompue" in warnings
    assert "MuPDF error:" in warnings
    assert worker.killed is True


def test_subprocess_text_replace_accepts_console_bytes(tmp_path: Path):
    """where.exe parle cp850. En mode UTF-8, text=True ne doit pas tuer le fil."""
    import subprocess
    import sys

    extract = _load_extract()

    extract.install_subprocess_text_replace()
    script = tmp_path / "emit_cp850.py"
    script.write_text(
        "import sys\nsys.stdout.buffer.write(bytes([0x82, 0xFF]))\n",
        encoding="ascii",
    )
    completed = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert completed.returncode == 0
    assert completed.stdout == "\ufffd\ufffd"


@pytest.mark.parametrize(
    "raiser",
    [
        "raise ImportError('DLL load failed while importing onnxruntime_pybind11_state: "
        "Descripteur non valide')\n",
        "raise OSError(1114, 'DLL load failed while importing onnxruntime_pybind11_state')\n",
        "raise RuntimeError('onnxruntime DLL load failed')\n",
    ],
)
def test_pdf_sans_onnxruntime(tmp_path: Path, raiser: str):
    """DLL onnxruntime cassee (ImportError, OSError ou RuntimeError) : natif."""
    import os

    import pymupdf

    (tmp_path / "sources").mkdir()
    pdf = tmp_path / "sources" / "sans-onnx.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(pymupdf.Point(72, 72), "TEXTE-SANS-ONNX pour extraction")
    doc.save(pdf)
    doc.close()

    blocker = tmp_path / "blocker"
    for name in ("pymupdf4llm", "onnxruntime"):
        package = blocker / name
        package.mkdir(parents=True)
        (package / "__init__.py").write_text(raiser, encoding="utf-8")
    previous = os.environ.get("PYTHONPATH", "")
    pythonpath = str(blocker) if not previous else str(blocker) + os.pathsep + previous

    proc = run_script(
        "extract.py",
        [
            "--in",
            "sources",
            "--out",
            "extracts",
            "--root",
            ".",
            "--file",
            "sources/sans-onnx.pdf",
            "--layout",
            "auto",
            "--force",
        ],
        tmp_path,
        env={"PYTHONPATH": pythonpath},
    )
    assert proc.returncode == 0, proc.stderr
    meta = json.loads(
        (tmp_path / "extracts" / "sans-onnx.pdf.meta.json").read_text(encoding="utf-8")
    )
    assert "onnxruntime" in " ".join(meta.get("warnings", [])).casefold()
    text = (tmp_path / "extracts" / "sans-onnx.pdf.md").read_text(encoding="utf-8")
    assert "TEXTE-SANS-ONNX" in text
    assert methods_of(text) == {1: "native"}


def test_onnx_runtime_broken_accepte_oserror_et_runtimeerror():
    extract = _load_extract()
    assert extract._onnx_runtime_broken(
        OSError("DLL load failed while importing onnxruntime_pybind11_state")
    )
    assert extract._onnx_runtime_broken(RuntimeError("onnxruntime DLL load failed"))
    assert not extract._onnx_runtime_broken(ValueError("page vide"))


@pytest.mark.skipif(os.name != "nt", reason="DLL search Windows")
def test_pdf_extract_sans_anaconda_sur_path(tmp_path: Path):
    """Kilo / VS Code : PATH sans Anaconda Library/bin, avec un faux dossier IDE."""
    import pymupdf

    (tmp_path / "sources").mkdir()
    pdf = tmp_path / "sources" / "ide-path.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(pymupdf.Point(72, 72), "TEXTE-IDE-PATH pour extraction native")
    doc.save(pdf)
    doc.close()
    cleaned = [
        part
        for part in os.environ.get("PATH", "").split(os.pathsep)
        if "anaconda" not in part.casefold()
        and "conda" not in part.casefold()
        and "onnxruntime" not in part.casefold()
    ]
    fake = tmp_path / "Microsoft VS Code" / "bin"
    fake.mkdir(parents=True)
    proc = run_script(
        "extract.py",
        [
            "--in",
            "sources",
            "--out",
            "extracts",
            "--root",
            ".",
            "--file",
            "sources/ide-path.pdf",
            "--force",
        ],
        tmp_path,
        env={"PATH": os.pathsep.join([str(fake), *cleaned])},
    )
    assert proc.returncode == 0, proc.stderr
    text = (tmp_path / "extracts" / "ide-path.pdf.md").read_text(encoding="utf-8")
    assert "TEXTE-IDE-PATH pour extraction native" in text


def test_toggle_is_bidirectional():
    """pymupdf.layout n'a pas de deactivate(). Toute la strategie PDF repose sur
    le fait que use_layout() reste fiable dans les deux sens, dans un meme
    processus. Si ce test casse, extract.py rend des pages vides."""
    import pymupdf4llm

    pdf = str(Path(__file__).parent / "fixtures" / "generated" / "sources" / "table_borderless.pdf")
    pymupdf4llm.use_layout(False)
    off = pymupdf4llm.to_markdown(pdf, page_chunks=True, show_progress=False)[0]["text"]
    pymupdf4llm.use_layout(True)
    on = pymupdf4llm.to_markdown(pdf, page_chunks=True, pages=[0], show_progress=False)[0]["text"]
    pymupdf4llm.use_layout(False)
    off_again = pymupdf4llm.to_markdown(pdf, page_chunks=True, show_progress=False)[0]["text"]

    assert off.count("|") == 0, "le moteur geometrique ne devrait pas produire de tableau"
    assert on.count("|") > 10, "le moteur ONNX devrait reconstruire le tableau"
    assert off_again.count("|") == 0, "etat global contamine apres bascule"


def test_layout_engine_does_not_renumber_pages(extracted: Path):
    """Le moteur ONNX renvoie metadata.page = None. Si extract.py se fiait a ce
    champ, les pages routees en layout sortiraient vides."""
    text = read_extract(extracted, "rapport_multipage.pdf")
    methods = methods_of(text)
    assert methods == {1: "native", 2: "layout", 3: "none"}
    body = text.split("<!-- page:2 method:layout -->")[1].split("<!-- page:3")[0]
    assert body.count("|") > 10, "la page routee en layout est vide"
    assert "0.612" in body, "les valeurs du tableau ont disparu"


def test_table_pages_go_to_layout_text_pages_do_not(extracted: Path):
    """Coeur de la strategie : le moteur ONNX gagne sur les tableaux sans
    filets, le geometrique gagne sur l'ordre de lecture multi-colonnes."""
    assert methods_of(read_extract(extracted, "table_borderless.pdf")) == {1: "layout"}
    assert methods_of(read_extract(extracted, "datasheet_2col.pdf")) == {1: "native"}


def test_two_column_reading_order_is_preserved(extracted: Path):
    """Une datasheet a deux colonnes mal ordonnee produit des paragraphes
    attribues a la mauvaise section : erreur invisible en aval."""
    text = read_extract(extracted, "datasheet_2col.pdf")
    sections = re.findall(r"^#{0,3}\s*([1-4])\. ", text, re.MULTILINE)
    assert sections == ["1", "2", "3", "4"], f"ordre casse : {sections}"


def test_borderless_table_values_stay_on_their_row(extracted: Path):
    """Une colonne decalee, c'est une responsivite attribuee a la mauvaise
    longueur d'onde. C'est l'erreur la plus couteuse de la chaine."""
    text = read_extract(extracted, "table_borderless.pdf")
    for lam, resp in (("405", "0.185"), ("905", "0.612"), ("1064", "0.487")):
        row = next((l for l in text.splitlines() if l.startswith(f"|{lam}|")), None)
        assert row is not None, f"ligne {lam} nm absente"
        assert resp in row, f"responsivite {resp} pas sur la ligne {lam} nm : {row}"


def test_scanned_page_is_flagged_not_invented(extracted: Path):
    """Sans tier VLM, une page sans texte doit etre declaree vide, jamais
    remplie par une invention."""
    text = read_extract(extracted, "scan_nocopy.pdf")
    assert methods_of(text) == {1: "none"}
    assert "sans texte natif" in text
    meta = json.loads(
        (extracted / "extracts" / "scan_nocopy.pdf.meta.json").read_text(encoding="utf-8")
    )
    assert meta["needs_ocr"] is True


def test_path_mirror_avoids_collisions(extracted: Path):
    """Deux fichiers de meme nom dans deux repertoires : le slug plat de la v1
    en perdait un."""
    assert (extracted / "extracts" / "datasheet_2col.pdf.md").is_file()
    assert (
        extracted / "extracts" / "fournisseur" / "lot2" / "datasheet_2col.pdf.md"
    ).is_file()


def test_legacy_xls_read_without_libreoffice(extracted: Path):
    text = read_extract(extracted, "legacy.xls")
    assert "calamine" in text
    assert "0.612" in text or "0,612" in text


def test_non_utf8_text_is_decoded_and_flagged(extracted: Path):
    """cp1252 plutot que la detection statistique : sur deux lignes, celle-ci
    confond les variantes latines et transforme n.4 en glyphe exotique."""
    text = read_extract(extracted, "latin1.txt")
    assert "réalisée" in text and "n°4" in text
    assert "cp1252" in text


def test_workbook_and_slides_are_split_per_unit(extracted: Path):
    sheets = methods_of(read_extract(extracted, "measures.xlsx"))
    assert len(sheets) == 3 and set(sheets.values()) == {"calamine"}
    slides = methods_of(read_extract(extracted, "deck.pptx"))
    assert len(slides) == 3
    assert "Notes :" in read_extract(extracted, "deck.pptx")


def test_docx_tables_and_headings_survive(extracted: Path):
    text = read_extract(extracted, "report.docx")
    assert "# Compte rendu d'essai" in text
    assert "| Lambda (nm) |" in text or "|Lambda (nm)|" in text


def test_file_arg_accepts_basename_under_in_dir(extracted: Path):
    """Les agents MCP envoient souvent file='measures.xlsx' au lieu de
    sources/measures.xlsx. Sans ce repli, doc_extract boucle sur 'fichier absent'."""
    result = run_script(
        "extract.py",
        [
            "--file",
            "notes.md",
            "--in",
            "sources",
            "--out",
            "extracts",
            "--root",
            ".",
            "--json-report",
            "-",
        ],
        extracted,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    names = {Path(f["source"]).name for f in report["files"]}
    assert "notes.md" in names


def test_file_arg_missing_exits_2(extracted: Path):
    result = run_script(
        "extract.py",
        ["--file", "absent.pdf", "--in", "sources", "--out", "extracts", "--root", "."],
        extracted,
    )
    assert result.returncode == 2
    assert "fichier absent" in result.stderr


def test_file_arg_resolves_unicode_normalization(tmp_path: Path):
    """Windows : Path.is_file() distingue NFC et NFD. glob (souvent NFC) et un
    fichier depose en NFD (zip macOS, copie Explorer) faisaient sortir
    extract.py avec 'fichier absent' (code 2) alors que sources/ le contient."""
    nfc = unicodedata.normalize("NFC", "Présentation_EP_BBM.txt")
    nfd = unicodedata.normalize("NFD", nfc)
    assert nfc != nfd
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / nfd).write_text("mesure n°4\n", encoding="utf-8")
    for given in (f"sources/{nfc}", nfc, nfd):
        result = run_script(
            "extract.py",
            [
                "--file",
                given,
                "--in",
                "sources",
                "--out",
                "extracts",
                "--root",
                ".",
                "--json-report",
                "-",
            ],
            tmp_path,
        )
        assert result.returncode == 0, f"{given!r}: {result.stderr}"
        report = json.loads(result.stdout)
        names = {
            unicodedata.normalize("NFC", Path(item["source"]).name)
            for item in report["files"]
        }
        assert nfc in names


def test_idempotence_and_force(extracted: Path):
    """Une reextraction ne doit rien refaire : c'est ce qui rend le tier VLM
    economiquement acceptable."""
    again = run_script("extract.py", ["--in", "sources", "--out", "extracts", "--root", "."], extracted)
    assert "0 ok" in again.stderr and "inchanges" in again.stderr
    changed = run_script(
        "extract.py",
        ["--in", "sources", "--out", "extracts", "--root", ".", "--layout", "off"],
        extracted,
    )
    assert "0 ok" in changed.stderr and "options differentes" in changed.stderr
    forced = run_script(
        "extract.py",
        ["--file", "sources/notes.md", "--in", "sources", "--out", "extracts", "--root", ".", "--force"],
        extracted,
    )
    assert forced.returncode == 0 and "ok notes.md" in forced.stderr


def test_inventory_is_real_and_cheap(extracted: Path):
    result = run_script(
        "extract.py",
        ["--inventory-only", "--in", "sources", "--root", ".", "--json-report", "-"],
        extracted,
    )
    assert result.returncode == 0
    report = json.loads(result.stdout)
    by_name = {f["source"]: f for f in report["files"]}
    assert by_name["measures.xlsx"]["units"] == 3
    assert by_name["deck.pptx"]["units"] == 3
    assert by_name["rapport_multipage.pdf"]["units"] == 3
    assert set(report["needs_ocr"]) == {"rapport_multipage.pdf", "scan_nocopy.pdf"}
    assert report["unsupported"] == []
    assert "heavy" not in report
    assert all(not item.get("heavy") for item in report["files"])


def test_index_and_provenance_are_written(extracted: Path):
    index = json.loads((extracted / "extracts" / "_index.json").read_text(encoding="utf-8"))
    assert index["files"] and all("sha256" in f for f in index["files"])
    assert "produced_by: agent-lab/extract.py" in read_extract(extracted, "notes.md")


def test_vlm_is_off_by_default(extracted: Path):
    """Aucun octet ne doit partir vers le gateway sans demande explicite."""
    for path in (extracted / "extracts").rglob("*.md"):
        assert "method:vlm" not in path.read_text(encoding="utf-8")
    assert not (extracted / "extracts" / ".cache" / "vlm").exists()


def test_inventory_stdout_keeps_accented_filenames(sources: Path, tmp_path: Path):
    """Un print() cp1252 sur Windows faisait passer l'inventaire pour 'casse'."""
    case = tmp_path / "affaire"
    src = case / "sources"
    src.mkdir(parents=True)
    dest = src / "Présentation_EP_BBM.pdf"
    dest.write_bytes((sources / "datasheet_2col.pdf").read_bytes())
    result = run_script(
        "extract.py",
        ["--inventory-only", "--in", "sources", "--root", ".", "--json-report", "-"],
        case,
    )
    assert result.returncode == 0, result.stderr
    assert "Présentation_EP_BBM.pdf" in result.stdout


def _slow_env(name: str) -> dict[str, str]:
    return {
        "AGENT_LAB_PROBE_SLEEP_S": "1.5",
        "AGENT_LAB_PROBE_SLEEP_ON": name,
    }


def test_inventory_marks_a_slow_file_and_continues(tmp_path: Path):
    """Un fichier muet est LOURD. Le voisin est quand meme compte."""
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "lent.txt").write_text("a\n", encoding="utf-8")
    (sources / "voisin.txt").write_text("b\n", encoding="utf-8")
    result = run_script(
        "extract.py",
        [
            "--inventory-only",
            "--in",
            "sources",
            "--root",
            ".",
            "--json-report",
            "-",
            "--probe-budget",
            "0.4",
        ],
        tmp_path,
        env=_slow_env("lent.txt"),
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    by_name = {item["source"]: item for item in report["files"]}
    assert by_name["lent.txt"]["heavy"] is True
    assert "sonde interrompue" in by_name["lent.txt"]["note"]
    assert by_name["voisin.txt"]["units"] == 1
    assert "heavy" not in by_name["voisin.txt"]
    assert report["heavy"] == ["lent.txt"]


def test_extract_skips_a_slow_file_until_allow_heavy(tmp_path: Path):
    """Le plafond tue le fichier lent sans ecrire d'extrait. allow_heavy attend."""
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "lent.txt").write_text("mesure 1\n", encoding="utf-8")
    (sources / "voisin.txt").write_text("mesure 2\n", encoding="utf-8")
    env = _slow_env("lent.txt")
    blocked = run_script(
        "extract.py",
        [
            "--in",
            "sources",
            "--out",
            "extracts",
            "--root",
            ".",
            "--json-report",
            "-",
            "--probe-budget",
            "0.4",
        ],
        tmp_path,
        env=env,
    )
    assert blocked.returncode == 0, blocked.stderr
    report = json.loads(blocked.stdout)
    by_name = {item["source"]: item for item in report["files"]}
    assert by_name["lent.txt"]["status"] == "heavy"
    assert by_name["voisin.txt"]["status"] == "ok"
    assert not (tmp_path / "extracts" / "lent.txt.md").exists()
    assert (tmp_path / "extracts" / "voisin.txt.md").is_file()

    allowed = run_script(
        "extract.py",
        [
            "--file",
            "lent.txt",
            "--in",
            "sources",
            "--out",
            "extracts",
            "--root",
            ".",
            "--json-report",
            "-",
            "--allow-heavy",
            "--probe-budget",
            "0.4",
        ],
        tmp_path,
        env=env,
    )
    assert allowed.returncode == 0, allowed.stderr
    body = json.loads(allowed.stdout)
    assert body["files"][0]["status"] == "ok"
    assert "mesure 1" in (tmp_path / "extracts" / "lent.txt.md").read_text(encoding="utf-8")


def test_extract_accented_filename_via_file_arg(sources: Path, tmp_path: Path):
    """Le cas reel : --file sources/Présentation_EP_BBM.pdf, pas seulement
    l'inventaire qui liste le repertoire."""
    case = tmp_path / "affaire"
    src = case / "sources"
    src.mkdir(parents=True)
    dest = src / "Présentation_EP_BBM.pdf"
    dest.write_bytes((sources / "datasheet_2col.pdf").read_bytes())
    result = run_script(
        "extract.py",
        [
            "--file",
            "sources/Présentation_EP_BBM.pdf",
            "--in",
            "sources",
            "--out",
            "extracts",
            "--root",
            ".",
            "--json-report",
            "-",
        ],
        case,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    names = {Path(item["source"]).name for item in report["files"]}
    assert "Présentation_EP_BBM.pdf" in names


def test_missing_source_directory_exits_3(tmp_path: Path):
    result = run_script("extract.py", ["--in", "sources", "--root", "."], tmp_path)
    assert result.returncode == 3


PNG_1X1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
)


def test_inventory_annotates_excerpt_and_skips_sidecar(tmp_path: Path):
    sources = tmp_path / "sources"
    images = sources / "images"
    images.mkdir(parents=True)
    (sources / "spec.pdf").write_bytes(b"%PDF-1.4\n")
    (images / "crop.png").write_bytes(PNG_1X1)
    (images / "crop.png.meta.json").write_text(
        json.dumps(
            {
                "kind": "excerpt",
                "parent": "sources/spec.pdf",
                "page": 7,
                "figure": "2",
            }
        ),
        encoding="utf-8",
    )
    result = run_script(
        "extract.py",
        ["--inventory-only", "--in", "sources", "--root", ".", "--json-report", "-"],
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    names = [item["source"] for item in report["files"]]
    assert not any(n.endswith(".meta.json") for n in names)
    by_name = {Path(item["source"]).as_posix(): item for item in report["files"]}
    crop = by_name["images/crop.png"]
    assert crop["needs_ocr"] is False
    assert "extrait de sources/spec.pdf" in crop["note"]
    assert "images/crop.png" not in report["needs_ocr"]


def test_extract_skips_excerpt_image(tmp_path: Path):
    sources = tmp_path / "sources"
    images = sources / "images"
    images.mkdir(parents=True)
    (tmp_path / "extracts").mkdir()
    (sources / "spec.pdf").write_bytes(b"%PDF-1.4\n")
    (images / "crop.png").write_bytes(PNG_1X1)
    (images / "crop.png.meta.json").write_text(
        json.dumps({"kind": "excerpt", "parent": "sources/spec.pdf"}),
        encoding="utf-8",
    )
    result = run_script(
        "extract.py",
        [
            "--file",
            "sources/images/crop.png",
            "--in",
            "sources",
            "--out",
            "extracts",
            "--root",
            ".",
            "--json-report",
            "-",
        ],
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["files"][0]["status"] == "skipped"
    assert not (tmp_path / "extracts" / "images" / "crop.png.md").exists()


def test_native_numbers_bbox_columns(extracted: Path):
    """0.8 est dans la colonne gauche, 1.2 dans la droite. Origine haut-gauche."""
    import hashlib

    meta_path = extracted / "extracts" / "datasheet_2col.pdf.meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    numbers = meta["numbers"]
    left = [item for item in numbers if item["text"] == "0.8"]
    right = [item for item in numbers if item["text"] == "1.2"]
    assert left and left[0]["bbox"][0] < 290
    assert right and right[0]["bbox"][0] > 300
    assert left[0]["unit"] == "mm"
    assert left[0]["page"] == 1
    assert left[0]["origin"] == "pdf" and left[0]["method"] == "native"
    assert all(item["method"] == "native" and item["origin"] == "pdf" for item in numbers)
    index = json.loads((extracted / "extracts" / "_index.json").read_text(encoding="utf-8"))
    assert all("numbers" not in item for item in index["files"])
    digest = hashlib.sha256(meta_path.read_bytes()).hexdigest()
    again = run_script(
        "extract.py",
        [
            "--file",
            "sources/datasheet_2col.pdf",
            "--in",
            "sources",
            "--out",
            "extracts",
            "--root",
            ".",
        ],
        extracted,
    )
    assert again.returncode == 0
    assert "inchange" in again.stderr
    assert hashlib.sha256(meta_path.read_bytes()).hexdigest() == digest


def test_none_page_has_no_bbox(extracted: Path):
    import importlib.util

    from conftest import HOME

    scan = json.loads(
        (extracted / "extracts" / "scan_nocopy.pdf.meta.json").read_text(encoding="utf-8")
    )
    assert scan["numbers"] == []
    multi = json.loads(
        (extracted / "extracts" / "rapport_multipage.pdf.meta.json").read_text(encoding="utf-8")
    )
    assert 2 not in {item["page"] for item in multi["numbers"]}
    assert 3 not in {item["page"] for item in multi["numbers"]}
    spec = importlib.util.spec_from_file_location(
        "pdf_numbers_filter", HOME / "scripts" / "pdf_numbers.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    span = [{"text": "0.65", "unit": None, "bbox": [1.0, 2.0, 3.0, 4.0]}]
    assert module.native_numbers({1: span}, {1: "vlm"}) == []
    assert module.native_numbers({1: span}, {1: "none"}) == []
    assert module.native_numbers({1: span}, {1: "layout"}) == []
    kept = module.native_numbers({1: span}, {1: "native"})
    assert kept[0]["origin"] == "pdf" and kept[0]["bbox"] == [1.0, 2.0, 3.0, 4.0]


QUALITY_KEYS = {
    "tool",
    "version",
    "root",
    "files",
    "pages_by_method",
    "needs_ocr",
    "stale",
    "vlm_disputed",
    "numbers_indexed",
    "numbers_pages_missing",
}


def test_quality_json_schema(extracted: Path):
    quality = json.loads(
        (extracted / "extracts" / "_quality.json").read_text(encoding="utf-8")
    )
    assert set(quality) == QUALITY_KEYS
    assert quality["tool"] == "extract.py"
    extract = _load_extract()
    assert quality["version"] == extract.VERSION
    assert Path(quality["root"]) == extracted.resolve()
    assert quality["files"] >= 8
    methods = quality["pages_by_method"]
    assert methods["native"] > 0 and methods["layout"] > 0
    assert methods["none"] > 0 and methods["vlm"] == 0
    assert "scan_nocopy.pdf" in quality["needs_ocr"]
    assert quality["stale"] == []
    assert quality["vlm_disputed"] == []
    assert quality["numbers_indexed"] > 0
    missing = quality["numbers_pages_missing"]
    assert "datasheet_2col.pdf#1" not in missing
    assert "scan_nocopy.pdf#1" not in missing
    assert "rapport_multipage.pdf#2" not in missing
    assert "rapport_multipage.pdf#3" not in missing
    assert all("#" in item for item in missing)


def test_quality_rewritten_on_skip(extracted: Path):
    import importlib.util

    from conftest import HOME

    path = extracted / "extracts" / "_quality.json"
    path.write_text("{}\n", encoding="utf-8")
    result = run_script(
        "extract.py",
        ["--file", "sources/notes.md", "--in", "sources", "--out", "extracts", "--root", "."],
        extracted,
    )
    assert result.returncode == 0
    assert "inchange" in result.stderr
    quality = json.loads(path.read_text(encoding="utf-8"))
    assert quality["tool"] == "extract.py"
    assert quality["stale"] == []
    spec = importlib.util.spec_from_file_location(
        "agent_lab_doc_quality", HOME / "mcp" / "agent_lab_doc.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    text = module.doc_extract(case_dir=str(extracted), file="sources/notes.md")
    assert "Qualite extracts/_quality.json" in text
    block = text.split("Qualite extracts/_quality.json :", 1)[1].strip().splitlines()
    assert len(block) <= 19


def test_stale_clears_after_force(sources: Path, tmp_path: Path):
    import shutil

    (tmp_path / "sources").mkdir()
    shutil.copy(sources / "notes.md", tmp_path / "sources" / "notes.md")
    shutil.copy(sources / "datasheet_2col.pdf", tmp_path / "sources" / "datasheet_2col.pdf")
    inventory = run_script(
        "extract.py",
        ["--inventory-only", "--in", "sources", "--root", ".", "--json-report", "-"],
        tmp_path,
    )
    assert inventory.returncode == 0
    assert not (tmp_path / "extracts" / "_quality.json").is_file()
    first = run_script(
        "extract.py",
        ["--in", "sources", "--out", "extracts", "--root", "."],
        tmp_path,
    )
    assert first.returncode == 0, first.stderr
    notes = tmp_path / "sources" / "notes.md"
    notes.write_text(notes.read_text(encoding="utf-8") + "\nligne ajoutee\n", encoding="utf-8")
    skipped = run_script(
        "extract.py",
        [
            "--file",
            "sources/datasheet_2col.pdf",
            "--in",
            "sources",
            "--out",
            "extracts",
            "--root",
            ".",
        ],
        tmp_path,
    )
    assert skipped.returncode == 0, skipped.stderr
    quality_path = tmp_path / "extracts" / "_quality.json"
    quality = json.loads(quality_path.read_text(encoding="utf-8"))
    assert quality["stale"] == ["notes.md"]
    forced = run_script(
        "extract.py",
        [
            "--file",
            "sources/notes.md",
            "--in",
            "sources",
            "--out",
            "extracts",
            "--root",
            ".",
            "--force",
        ],
        tmp_path,
    )
    assert forced.returncode == 0, forced.stderr
    quality = json.loads(quality_path.read_text(encoding="utf-8"))
    assert quality["stale"] == []


def _outline_case(tmp_path: Path) -> Path:
    import pymupdf

    sources = tmp_path / "sources"
    sources.mkdir(parents=True)
    doc = pymupdf.open()
    for index in range(6):
        page = doc.new_page()
        page.insert_text(pymupdf.Point(72, 72), f"feuille {index + 1} tension 1.2 V")
    doc.set_toc(
        [
            [1, "Absolute maximum ratings", 4],
            [2, "Electrical", 5],
            [1, "Package", 6],
        ]
    )
    doc.save(sources / "outlined.pdf")
    doc.close()
    bare = pymupdf.open()
    page = bare.new_page()
    page.insert_text(
        pymupdf.Point(72, 72),
        "1. Absolute maximum ratings n'est pas un outline. 3.3 V",
    )
    bare.save(sources / "bare.pdf")
    bare.close()
    return tmp_path


def _load_mcp(name: str):
    import importlib.util

    from conftest import HOME

    spec = importlib.util.spec_from_file_location(name, HOME / "mcp" / "agent_lab_doc.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_toc_from_outline_only(tmp_path: Path):
    case = _outline_case(tmp_path)
    result = run_script(
        "extract.py",
        ["--in", "sources", "--out", "extracts", "--root", "."],
        case,
    )
    assert result.returncode == 0, result.stderr
    outlined = json.loads(
        (case / "extracts" / "outlined.pdf.meta.json").read_text(encoding="utf-8")
    )
    assert outlined["toc"] == [
        {"level": 1, "title": "Absolute maximum ratings", "page": 4},
        {"level": 2, "title": "Electrical", "page": 5},
        {"level": 1, "title": "Package", "page": 6},
    ]
    bare = json.loads((case / "extracts" / "bare.pdf.meta.json").read_text(encoding="utf-8"))
    assert bare["toc"] == []
    md = (case / "extracts" / "outlined.pdf.md").read_text(encoding="utf-8")
    assert md.count("<!-- page:") == 6
    assert "toc:" not in md.split("---", 2)[1]
    index = json.loads((case / "extracts" / "_index.json").read_text(encoding="utf-8"))
    assert all("toc" not in item and "numbers" not in item for item in index["files"])
    (case / "extracts" / "outlined.pdf.meta.json").write_text(
        json.dumps({"sha256": "ancien", "pages": 6, "unit_name": "pages"}),
        encoding="utf-8",
    )
    missing = run_script(
        "pdf_toc.py",
        ["--file", "sources/outlined.pdf", "--section", "Absolute maximum", "--root", "."],
        case,
    )
    assert missing.returncode == 0
    assert missing.stdout.strip() == "pas de toc"


def test_section_does_not_split_extract(tmp_path: Path):
    case = _outline_case(tmp_path)
    module = _load_mcp("agent_lab_doc_toc")
    text = module.doc_extract(
        case_dir=str(case),
        file="sources/outlined.pdf",
        section="Absolute maximum",
    )
    assert "Absolute maximum ratings : pages 4-5" in text
    names = sorted(path.name for path in (case / "extracts").glob("*.md"))
    assert names == ["outlined.pdf.md"]
    body = (case / "extracts" / "outlined.pdf.md").read_text(encoding="utf-8")
    assert body.count("<!-- page:") == 6
    assert "<!-- page:1 method:" in body
    electrical = module.doc_extract(
        case_dir=str(case),
        file="sources/outlined.pdf",
        section="Electrical",
    )
    assert "Electrical : page 5" in electrical
    figure = module.doc_extract(
        case_dir=str(case),
        file="sources/outlined.pdf",
        section="Figure 2",
    )
    assert "section absente du toc" in figure
    assert "pages 2-" not in figure
    bare = module.doc_extract(
        case_dir=str(case),
        file="sources/bare.pdf",
        section="Absolute maximum",
    )
    assert "pas de toc" in bare
    assert len(list((case / "extracts").glob("*.md"))) == 2


def test_out_rel_extracts_outside_sources_without_copying(tmp_path: Path):
    case = tmp_path / "affaire"
    (case / "sources").mkdir(parents=True)
    (case / "extracts").mkdir()
    payload = "Bus I2C\nAdresse 0x42.\n"
    (case / "sources" / "note.txt").write_text(payload, encoding="utf-8")
    outside = tmp_path / "canon" / "secret.txt"
    outside.parent.mkdir()
    outside.write_text("confidentiel\n", encoding="utf-8")
    before = outside.read_bytes()
    refused_abs = run_script(
        "extract.py",
        ["--file", str(outside), "--root", ".", "--in", "sources", "--out", "extracts"],
        case,
    )
    assert refused_abs.returncode == 2
    assert "hors affaire" in refused_abs.stderr
    assert outside.read_bytes() == before
    assert not list((case / "extracts").glob("*.md"))
    result = run_script(
        "extract.py",
        [
            "--file",
            "sources/note.txt",
            "--root",
            ".",
            "--in",
            "sources",
            "--out",
            "extracts/projet",
            "--out-rel",
            "reference/note.txt",
        ],
        case,
    )
    assert result.returncode == 0, result.stderr
    mirrored = case / "extracts" / "projet" / "reference" / "note.txt.md"
    assert mirrored.is_file()
    assert "Adresse 0x42" in mirrored.read_text(encoding="utf-8")
    meta = json.loads(
        mirrored.with_name("note.txt.meta.json").read_text(encoding="utf-8")
    )
    assert meta["canonical_path"] == (case / "sources" / "note.txt").resolve().as_posix()
    refused = run_script(
        "extract.py",
        [
            "--file",
            "sources/note.txt",
            "--root",
            ".",
            "--out-rel",
            "../dehors.txt",
        ],
        case,
    )
    assert refused.returncode == 2
    escaped = run_script(
        "extract.py",
        ["--in", str(outside.parent), "--out", "extracts", "--root", "."],
        case,
    )
    assert escaped.returncode == 2
    assert "hors affaire" in escaped.stderr


def _run_msg_extract(case: Path, rel: str) -> subprocess.CompletedProcess:
    return run_script(
        "extract.py",
        ["--file", rel, "--root", ".", "--in", "sources", "--out", "extracts", "--force"],
        case,
    )


def test_msg_unicode_metadata_and_body(tmp_path: Path):
    from tests.msg_ole_cfb import (
        filetime,
        stream,
        u16,
        u32,
        write_cfb,
    )
    import datetime as dt

    case = tmp_path / "affaire"
    (case / "sources").mkdir(parents=True)
    (case / "extracts").mkdir()
    msg = case / "sources" / "note.msg"
    sent = dt.datetime(2024, 1, 15, 23, 30, tzinfo=dt.timezone.utc)
    root = {
        stream("0037", "001F", u16("Sujet test"))[0]: stream("0037", "001F", u16("Sujet test"))[1],
        stream("1000", "001F", u16("Corps principal"))[0]: stream("1000", "001F", u16("Corps principal"))[1],
        stream("0C1A", "001F", u16("Pierre"))[0]: stream("0C1A", "001F", u16("Pierre"))[1],
        stream("5D01", "001F", u16("pierre@example.com"))[0]: stream("5D01", "001F", u16("pierre@example.com"))[1],
        stream("0C1F", "001F", u16("/O=EXCHANGE/stuff"))[0]: stream("0C1F", "001F", u16("/O=EXCHANGE/stuff"))[1],
        stream("1035", "001F", u16("<id@test>"))[0]: stream("1035", "001F", u16("<id@test>"))[1],
        stream("0039", "0040", filetime(sent))[0]: stream("0039", "0040", filetime(sent))[1],
    }
    write_cfb(msg, root)
    result = _run_msg_extract(case, "sources/note.msg")
    assert result.returncode == 0, result.stderr
    text = read_extract(case, "note.msg")
    assert "Corps principal" in text
    assert "Pierre <pierre@example.com>" in text
    assert "Message-ID: <id@test>" in text
    assert "Europe/Paris" in text
    assert "2024-01-16 00:30" in text
    assert "/O=EXCHANGE" not in text
    assert "<!-- page:" not in text


def test_msg_ansi_fallback(tmp_path: Path):
    from tests.msg_ole_cfb import stream, write_cfb

    case = tmp_path / "affaire"
    (case / "sources").mkdir(parents=True)
    (case / "extracts").mkdir()
    msg = case / "sources" / "ansi.msg"
    root = {
        stream("3FFD", "0003", struct.pack("<i", 1252))[0]: struct.pack("<i", 1252),
        stream("0037", "001E", "Sujet \xe9".encode("cp1252"))[0]: "Sujet \xe9".encode("cp1252"),
        stream("1000", "001E", "Corps \xe9".encode("cp1252"))[0]: "Corps \xe9".encode("cp1252"),
    }
    write_cfb(msg, root)
    result = _run_msg_extract(case, "sources/ansi.msg")
    assert result.returncode == 0, result.stderr
    text = read_extract(case, "ansi.msg")
    assert "Sujet é" in text
    assert "Corps é" in text


def test_msg_recipient_and_attachment_without_octets(tmp_path: Path):
    from tests.msg_ole_cfb import i32, stream, u16, write_cfb

    case = tmp_path / "affaire"
    (case / "sources").mkdir(parents=True)
    (case / "extracts").mkdir()
    msg = case / "sources" / "pj.msg"
    root = {
        stream("1000", "001F", u16("Corps"))[0]: stream("1000", "001F", u16("Corps"))[1],
        "__recip_version1.0_#00000000": {
            stream("0C15", "0003", i32(1))[0]: i32(1),
            stream("3001", "001F", u16("Destinataire"))[0]: stream("3001", "001F", u16("Destinataire"))[1],
            stream("39FE", "001F", u16("dest@example.com"))[0]: stream("39FE", "001F", u16("dest@example.com"))[1],
        },
        "__attach_version1.0_#00000000": {
            stream("3704", "001F", u16("rapport.pdf"))[0]: stream("3704", "001F", u16("rapport.pdf"))[1],
            stream("0E20", "0003", i32(2048))[0]: i32(2048),
            stream("3701", "0102", b"PJ-OCTETS-SENTINELLE")[0]: b"PJ-OCTETS-SENTINELLE",
        },
    }
    write_cfb(msg, root)
    result = _run_msg_extract(case, "sources/pj.msg")
    assert result.returncode == 0, result.stderr
    text = read_extract(case, "pj.msg")
    assert "dest@example.com" in text
    assert "rapport.pdf" in text
    assert "PJ-OCTETS-SENTINELLE" not in text
    assert len(list((case / "sources").glob("*"))) == 1


def test_msg_embedded_image_section(tmp_path: Path):
    from tests.msg_ole_cfb import i32, stream, u16, u16_bool_true, write_cfb

    case = tmp_path / "affaire"
    (case / "sources").mkdir(parents=True)
    (case / "extracts").mkdir()
    msg = case / "sources" / "img.msg"
    root = {
        stream("1000", "001F", u16("Corps"))[0]: stream("1000", "001F", u16("Corps"))[1],
        "__attach_version1.0_#00000000": {
            stream("3704", "001F", u16("image001.png"))[0]: stream("3704", "001F", u16("image001.png"))[1],
            stream("0E20", "0003", i32(10))[0]: i32(10),
            stream("3712", "001F", u16("<sig@local>"))[0]: stream("3712", "001F", u16("<sig@local>"))[1],
            stream("7FFE", "000B", u16_bool_true())[0]: u16_bool_true(),
        },
    }
    write_cfb(msg, root)
    result = _run_msg_extract(case, "sources/img.msg")
    assert result.returncode == 0, result.stderr
    text = read_extract(case, "img.msg")
    assert "## Images integrees" in text
    assert "image001.png" in text
    assert "## Pieces jointes" in text
    lines = text.splitlines()
    pj = lines.index("## Pieces jointes")
    img = lines.index("## Images integrees")
    assert pj < img
    assert "- (aucune)" in text


def test_msg_html_strips_hidden_and_script(tmp_path: Path):
    from tests.msg_ole_cfb import stream, write_cfb

    case = tmp_path / "affaire"
    (case / "sources").mkdir(parents=True)
    (case / "extracts").mkdir()
    msg = case / "sources" / "html.msg"
    html = (
        b"<html><body><script>alert(1)</script>"
        b'<div style="display:none">cache</div>'
        b"<p>Visible</p></body></html>"
    )
    root = {
        stream("1013", "0102", html)[0]: html,
    }
    write_cfb(msg, root)
    result = _run_msg_extract(case, "sources/html.msg")
    assert result.returncode == 0, result.stderr
    text = read_extract(case, "html.msg")
    assert "Visible" in text
    assert "cache" not in text
    assert "alert" not in text


def test_msg_refuses_sources_mail_path(tmp_path: Path):
    from tests.msg_ole_cfb import stream, u16, write_cfb

    case = tmp_path / "affaire"
    (case / "sources" / "mail").mkdir(parents=True)
    (case / "extracts").mkdir()
    msg = case / "sources" / "mail" / "note.msg"
    write_cfb(
        msg,
        {stream("1000", "001F", u16("Corps"))[0]: stream("1000", "001F", u16("Corps"))[1]},
    )
    result = _run_msg_extract(case, "sources/mail/note.msg")
    assert result.returncode != 0
    assert "sources/mail/" in result.stderr


def test_eml_stays_unsupported(tmp_path: Path):
    case = tmp_path / "affaire"
    (case / "sources").mkdir(parents=True)
    (case / "extracts").mkdir()
    (case / "sources" / "note.eml").write_text("From: a\n", encoding="utf-8")
    result = _run_msg_extract(case, "sources/note.eml")
    assert result.returncode != 0
    assert "non pris en charge" in result.stderr or result.returncode == 1


def test_msg_smime_fails(tmp_path: Path):
    from tests.msg_ole_cfb import stream, u16, write_cfb

    case = tmp_path / "affaire"
    (case / "sources").mkdir(parents=True)
    (case / "extracts").mkdir()
    msg = case / "sources" / "crypt.msg"
    write_cfb(
        msg,
        {
            stream("001A", "001F", u16("IPM.Note.SMIME"))[0]: stream("001A", "001F", u16("IPM.Note.SMIME"))[1],
            stream("1000", "001F", u16("Corps"))[0]: stream("1000", "001F", u16("Corps"))[1],
        },
    )
    result = _run_msg_extract(case, "sources/crypt.msg")
    assert result.returncode != 0
    assert "chiffre" in result.stderr
