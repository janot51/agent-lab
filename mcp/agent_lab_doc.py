#!/usr/bin/env python3
"""
agent-lab :: agent_lab_doc.py  v2.0.0

Facade MCP sur les trois scripts de la toolbox. Sa raison d'etre est une seule
phrase : un script global reste INVISIBLE dans le schema de tools d'un agent,
donc le modele prefere reecrire un parser plutot que de se souvenir du script.
Un tool MCP, lui, est dans le schema a chaque tour.

L'implementation reelle vit dans scripts/. Ce fichier n'est qu'une porte.

Conventions
-----------
- Arguments SCALAIRES uniquement : aucun dict ni JSON en ligne, parce que les
  modeles open-weight se trompent une fois sur trois sur un argument structure.
- `case_dir` est OPTIONNEL : par defaut, le repertoire de travail du serveur,
  que le client MCP positionne sur la racine du workspace. Le modele n'a donc
  rien a savoir des chemins absolus.
- Toute sortie est un texte court et dense, pas un dump : c'est du contexte.

Lancement
---------
  python mcp/agent_lab_doc.py                  # stdio, pour Kilo Code / Cline
  AGENT_LAB_HOME=/chemin python mcp/agent_lab_doc.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    from mcp.server import MCPServer          # mcp >= 2.0
except ImportError:  # pragma: no cover
    try:
        from mcp.server.fastmcp import FastMCP as MCPServer  # mcp 1.x
    except ImportError as exc:
        print(
            "Le paquet 'mcp' est absent ou trop ancien. Installer avec :\n"
            "  pip install 'mcp>=1.9'",
            file=sys.stderr,
        )
        raise SystemExit(4) from exc

HOME = Path(os.environ.get("AGENT_LAB_HOME") or Path(__file__).resolve().parent.parent)
SCRIPTS = HOME / "scripts"
TEMPLATES = HOME / "templates"
PYTHON = sys.executable

server = MCPServer(
    name="agent-lab-doc",
    instructions=(
        "Document I/O for engineering case folders. ALWAYS use these tools to read "
        "or write PDF, DOCX, XLSX, XLS, PPTX, CSV and ODS files. Never write your "
        "own parser: no pymupdf, fitz, pdfplumber, python-docx, openpyxl or pptx "
        "code inside a case folder. Start with doc_inventory, then doc_extract, "
        "then read the produced Markdown in extracts/."
    ),
)


# --------------------------------------------------------------------------- #
# Plomberie
# --------------------------------------------------------------------------- #
def resolve_case(case_dir: str) -> Path:
    path = Path(case_dir).expanduser() if case_dir else Path.cwd()
    return path.resolve()


def run_script(name: str, args: list[str], cwd: Path) -> tuple[int, str, str]:
    script = SCRIPTS / name
    if not script.is_file():
        return 4, "", f"script absent : {script}"
    proc = subprocess.run(
        [PYTHON, str(script), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=3600,
    )
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def tail(text: str, lines: int = 12) -> str:
    kept = [ln for ln in text.splitlines() if ln.strip()][-lines:]
    return "\n".join(kept)


def fail(code: int, stderr: str, remedy: str) -> str:
    return (
        f"ECHEC (code {code}).\n{tail(stderr)}\n\n"
        f"Correctif suggere : {remedy}\n"
        "N'ecris PAS de script de remplacement : remonte cette erreur."
    )


# --------------------------------------------------------------------------- #
# Lecture
# --------------------------------------------------------------------------- #
@server.tool(
    description=(
        "Inventory a case folder without extracting anything. Returns, per file: "
        "relative path, extension, size, real page/sheet/slide count, and whether "
        "it needs OCR. Cheap, O(1). Use this FIRST on any new case folder, before "
        "deciding what to extract. Inventaire d'un dossier d'affaire : pages, "
        "feuilles, diapositives, fichiers scannes."
    )
)
def doc_inventory(case_dir: str = "", subdir: str = "sources") -> str:
    """Inventaire reel et peu couteux d'un dossier d'affaire."""
    root = resolve_case(case_dir)
    code, stdout, stderr = run_script(
        "extract.py",
        ["--inventory-only", "--in", subdir, "--root", ".", "--json-report", "-"],
        root,
    )
    if code == 3:
        return (
            f"Aucune source trouvee dans {root / subdir}.\n"
            "Verifie que les documents sont bien dans `sources/`, ou passe "
            "subdir='.' si l'affaire n'est pas encore normalisee."
        )
    if code != 0 or not stdout.strip():
        return fail(code, stderr, "verifier le chemin, puis relancer doc_inventory")

    report = json.loads(stdout)
    lines = [f"Inventaire de {root.name} ({len(report['files'])} fichiers)", ""]
    for item in report["files"]:
        unit = f"{item['units']} {item['unit_name']}" if item["units"] else "-"
        flags = []
        if item["needs_ocr"]:
            flags.append("NEEDS_OCR")
        if not item["supported"]:
            flags.append("NON PRIS EN CHARGE")
        suffix = f"  [{' '.join(flags)}]" if flags else ""
        note = f"  ({item['note']})" if item["note"] else ""
        lines.append(
            f"- {item['source']}  {item['extension']}  "
            f"{item['bytes'] // 1024} Ko  {unit}{note}{suffix}"
        )
    totals = ", ".join(f"{v} {k}" for k, v in sorted(report["totals"].items()))
    lines += ["", f"Totaux : {totals or 'aucune unite comptee'}"]
    if report["needs_ocr"]:
        lines.append(
            "A OCR / sans texte natif : " + ", ".join(report["needs_ocr"])
        )
    if report["unsupported"]:
        lines.append("Non pris en charge : " + ", ".join(report["unsupported"]))
    lines.append(
        "\nCes comptages sont reels, pas estimes. Prochaine etape : doc_extract."
    )
    return "\n".join(lines)


@server.tool(
    description=(
        "Extract PDF, DOCX, XLSX, XLS, XLSB, ODS, PPTX, CSV and text files into "
        "readable Markdown in extracts/, one mirrored file per source, with the "
        "extraction method recorded per page. THIS IS THE ONLY WAY to read a "
        "binary document. Idempotent: unchanged files are skipped. Lire un PDF, "
        "un Word, un Excel, un PowerPoint d'une affaire et le convertir en "
        "Markdown exploitable."
    )
)
def doc_extract(
    case_dir: str = "",
    subdir: str = "sources",
    file: str = "",
    layout: str = "auto",
    force: bool = False,
    vlm: str = "off",
    vlm_verify: bool = False,
    vlm_max_pages: int = 20,
) -> str:
    """Extraction vers extracts/. `file` cible un seul document si besoin."""
    root = resolve_case(case_dir)
    if layout not in ("auto", "on", "off"):
        return "Argument invalide : layout doit valoir 'auto', 'on' ou 'off'."
    if vlm not in ("off", "auto"):
        return "Argument invalide : vlm doit valoir 'off' ou 'auto'."

    args = [
        "--in", subdir,
        "--out", "extracts",
        "--root", ".",
        "--layout", layout,
        "--vlm", vlm,
        "--vlm-max-pages", str(vlm_max_pages),
        "--json-report", "-",
    ]
    if file:
        args += ["--file", file]
    if force:
        args.append("--force")
    if vlm_verify:
        args.append("--vlm-verify")

    code, stdout, stderr = run_script("extract.py", args, root)
    if code == 4:
        return fail(
            code, stderr, "installer la toolbox : pip install -r requirements.txt"
        )
    if code == 3:
        return (
            f"Aucune source dans {root / subdir}. Verifie le rangement des documents."
        )
    if not stdout.strip():
        return fail(code, stderr, "relancer doc_extract avec force=true")

    report = json.loads(stdout)
    counts = report.get("counts", {})
    labels = {
        "ok": "extrait(s)",
        "skipped": "inchange(s)",
        "unsupported": "non pris en charge",
        "failed": "echec(s)",
    }
    lines = [
        f"Extraction de {root.name} : "
        + ", ".join(f"{v} {labels.get(k, k)}" for k, v in counts.items() if v),
        "",
    ]
    for item in report["files"]:
        if item["status"] == "skipped":
            continue
        methods = " ".join(f"{k}={v}" for k, v in sorted(item["methods"].items()))
        marks = []
        if item["needs_ocr"]:
            marks.append("NEEDS_OCR")
        if item.get("vlm_disputed_pages"):
            marks.append(f"VLM_DISPUTED:{item['vlm_disputed_pages']}")
        if item["status"] != "ok":
            marks.append(item["status"].upper())
        tag = f"  [{' '.join(marks)}]" if marks else ""
        lines.append(f"- {item['source']} -> {item['extract']}  {methods}{tag}")
        for warning in item.get("warnings", [])[:2]:
            lines.append(f"    ! {warning}")
        if item.get("error"):
            lines.append(f"    ECHEC : {item['error']}")

    if counts.get("skipped"):
        lines.append(f"({counts['skipped']} fichier(s) inchange(s), non reextraits)")
    lines += [
        "",
        "Rappel de confiance : method=native/layout vient des coordonnees du "
        "document. method=vlm est une TRANSCRIPTION : un nombre peut etre "
        "plausible et faux, a verifier avant tout livrable. Les pages listees en "
        "VLM_DISPUTED ont diverge entre deux lectures : cite-les 'a confirmer'.",
        "Lis maintenant les fichiers de extracts/ par tranches, avec des offsets.",
    ]
    if report.get("needs_ocr"):
        lines.append(
            "Sans texte natif : "
            + ", ".join(report["needs_ocr"])
            + ". Relancer avec vlm='auto', vlm_verify=true si le gateway accepte "
            "les images."
        )
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Ecriture
# --------------------------------------------------------------------------- #
def _write(kind: str, args: list[str], root: Path, out_path: str) -> str:
    code, _, stderr = run_script("write_office.py", [kind, *args], root)
    if code != 0:
        remedy = {
            4: "installer la toolbox : pip install -r requirements.txt",
            5: "verifier le fichier d'entree et son format",
            6: "verifier les droits d'ecriture sur output/",
        }.get(code, "relire le message d'erreur ci-dessus")
        return fail(code, stderr, remedy)
    target = (root / out_path).resolve()
    size = target.stat().st_size if target.is_file() else 0
    return (
        f"Livrable ecrit : {out_path} ({size // 1024} Ko). "
        "Provenance inscrite dans les proprietes du fichier. "
        "Ne le reecris pas a la main."
    )


@server.tool(
    description=(
        "Write a Word .docx deliverable from a Markdown file. Supports headings, "
        "lists, pipe tables, code blocks, quotes and a corporate style template. "
        "THIS IS THE ONLY WAY to produce a .docx. Produire un livrable Word a "
        "partir d'un Markdown."
    )
)
def doc_write_docx(
    markdown_path: str,
    out_path: str,
    title: str = "",
    reference: str = "",
    strip_anchors: bool = False,
    case_dir: str = "",
) -> str:
    """Markdown -> DOCX dans output/."""
    root = resolve_case(case_dir)
    args = ["--in", markdown_path, "--out", out_path]
    if title:
        args += ["--title", title]
    if reference:
        args += ["--reference", reference]
    elif (TEMPLATES / "reference.docx").is_file():
        args += ["--reference", str(TEMPLATES / "reference.docx")]
    if strip_anchors:
        args.append("--strip-anchors")
    return _write("docx", args, root, out_path)


@server.tool(
    description=(
        "Write an Excel .xlsx deliverable from a JSON spec or a CSV file. Numbers "
        "stored as text are converted back to real numbers, headers are frozen. "
        "THIS IS THE ONLY WAY to produce a .xlsx. Produire un classeur Excel."
    )
)
def doc_write_xlsx(
    data_path: str, out_path: str, sheet: str = "", case_dir: str = ""
) -> str:
    """JSON ou CSV -> XLSX dans output/."""
    root = resolve_case(case_dir)
    args = ["--in", data_path, "--out", out_path]
    if sheet:
        args += ["--sheet", sheet]
    return _write("xlsx", args, root, out_path)


@server.tool(
    description=(
        "Write a PDF deliverable from a Markdown file, fully locally, without "
        "LibreOffice or any external service. Produire un PDF a partir d'un "
        "Markdown, en local."
    )
)
def doc_write_pdf(
    markdown_path: str,
    out_path: str,
    title: str = "",
    strip_anchors: bool = False,
    case_dir: str = "",
) -> str:
    """Markdown -> PDF dans output/."""
    root = resolve_case(case_dir)
    args = ["--in", markdown_path, "--out", out_path]
    if title:
        args += ["--title", title]
    if strip_anchors:
        args.append("--strip-anchors")
    return _write("pdf", args, root, out_path)


# --------------------------------------------------------------------------- #
# Hygiene
# --------------------------------------------------------------------------- #
@server.tool(
    description=(
        "Check a case folder for pollution: document parsers written locally, a "
        "duplicated toolbox or virtualenv, untraceable extracts, misplaced files. "
        "Numerical analysis scripts in analysis/ are legitimate. Run this before "
        "closing a case. Verifier qu'aucun parser n'a ete ecrit dans l'affaire."
    )
)
def case_lint(case_dir: str = "", strict: bool = False) -> str:
    """Controle d'hygiene de l'affaire."""
    root = resolve_case(case_dir)
    args = ["--root", "."]
    if strict:
        args.append("--strict")
    code, stdout, stderr = run_script("case_lint.py", args, root)
    if not stdout.strip():
        return fail(code, stderr, "verifier le chemin de l'affaire")
    verdict = "PROPRE" if code == 0 else "POLLUEE"
    return f"{stdout.strip()}\n\nVerdict machine : {verdict} (code {code})."


@server.tool(
    description=(
        "Normalise a case folder: create sources/, extracts/, output/, analysis/ "
        "and drop the AGENTS.md and NOTES.md context templates if missing. Run "
        "once when opening a new case. Normaliser un nouveau dossier d'affaire."
    )
)
def case_init(case_dir: str = "", case_name: str = "") -> str:
    """Cree la convention de repertoires et pose les gabarits de contexte."""
    root = resolve_case(case_dir)
    created, skipped = [], []
    for name in ("sources", "extracts", "output", "analysis"):
        target = root / name
        if target.is_dir():
            skipped.append(name + "/")
        else:
            target.mkdir(parents=True, exist_ok=True)
            created.append(name + "/")

    name = case_name or root.name
    problems: list[str] = []
    for template, destination in (
        ("AGENTS.case.md", "AGENTS.md"),
        ("NOTES.case.md", "NOTES.md"),
    ):
        source, target = TEMPLATES / template, root / destination
        if target.is_file():
            skipped.append(destination)
            continue
        if not source.is_file():
            problems.append(
                f"{destination} non cree : gabarit {template} introuvable dans "
                f"{TEMPLATES}. Verifie AGENT_LAB_HOME."
            )
            continue
        target.write_text(
            source.read_text(encoding="utf-8").replace("{{CASE_NAME}}", name),
            encoding="utf-8",
        )
        created.append(destination)

    stray = [
        p.name
        for p in root.iterdir()
        if p.is_file()
        and p.suffix.lower() in {".pdf", ".docx", ".xlsx", ".pptx", ".xls", ".doc"}
    ]
    lines = [f"Affaire '{name}' normalisee dans {root}."]
    if created:
        lines.append("Cree : " + ", ".join(created))
    if skipped:
        lines.append("Deja present : " + ", ".join(skipped))
    for problem in problems:
        lines.append("ATTENTION : " + problem)
    if stray:
        lines.append(
            "A ranger dans sources/ : "
            + ", ".join(stray)
            + " (je ne deplace rien sans ton accord)."
        )
    lines.append("Prochaine etape : doc_inventory.")
    return "\n".join(lines)


if __name__ == "__main__":
    server.run("stdio")
