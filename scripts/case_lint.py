#!/usr/bin/env python3
"""
agent-lab :: case_lint.py  v2.1.0

Rend la politique anti-regression EXECUTABLE. A lancer a la racine d'une affaire,
il repond en deux minutes a une seule question : est-ce que cette affaire a ete
polluee par du code qui aurait du vivre dans la toolbox globale ?

Distinction centrale, et c'est tout l'interet de la v2 : un `.py` n'est pas une
faute en soi. Un labo a besoin de calcul numerique. La faute, c'est un `.py` qui
fait de l'I/O documentaire, ou qu'il soit.

  analysis/fit_responsivite.py  important numpy, scipy     -> LEGITIME
  analysis/lire_pdf.py          important pymupdf          -> VIOLATION
  analysis/exfil.py             import subprocess          -> VIOLATION
  parse_datasheet.py            a la racine de l'affaire   -> VIOLATION
  .venv/ requirements.txt       toolbox dupliquee          -> VIOLATION

Usage
-----
  case_lint.py                       # affaire = repertoire courant
  case_lint.py --root D:\\affaires\\x  --json
  case_lint.py --strict              # les avertissements deviennent bloquants

Codes de sortie
---------------
  0 propre (avertissements possibles) | 1 violation | 2 usage | 3 pas une affaire
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VERSION = "2.1.0"

# Couloir autorise pour le calcul metier : fit, moyennes, SNR, trace de courbes.
ANALYSIS_DIR = "analysis"

# Repertoires de la convention d'affaire.
CASE_DIRS = ("sources", "extracts", "output", ANALYSIS_DIR)

# Marqueurs d'I/O documentaire. Leur presence dans un .py ou un .ipynb est une
# violation, y compris dans analysis/ : c'est la condition qui distingue un
# script d'analyse d'un parser deguise.
DOC_IO_MARKERS = (
    (r"\bimport\s+fitz\b", "fitz (PyMuPDF)"),
    (r"\bimport\s+pymupdf\b|\bfrom\s+pymupdf\b", "pymupdf"),
    (r"\bpymupdf4llm\b", "pymupdf4llm"),
    (r"\bpdfplumber\b", "pdfplumber"),
    (r"\bpdfminer\b", "pdfminer"),
    (r"\bpypdf\b|\bPyPDF2\b|\bpypdfium2\b", "pypdf / pypdfium2"),
    (r"\bfrom\s+docx\b|\bimport\s+docx\b", "python-docx"),
    (r"\bfrom\s+pptx\b|\bimport\s+pptx\b", "python-pptx"),
    (r"\bimport\s+openpyxl\b|\bfrom\s+openpyxl\b", "openpyxl"),
    (r"\bimport\s+xlrd\b|\bimport\s+xlwt\b|\bxlsxwriter\b", "xlrd / xlwt / xlsxwriter"),
    (r"\bcalamine\b", "python-calamine"),
    (r"\bmarkitdown\b", "markitdown"),
    (r"\bcamelot\b|\btabula\b", "camelot / tabula"),
    (r"\bunstructured\b|\bdocling\b", "unstructured / docling"),
    (r"\bpytesseract\b|\bocrmypdf\b", "pytesseract / ocrmypdf"),
    (r"\.read_excel\s*\(|\.read_html\s*\(", "pandas.read_excel / read_html"),
    (r"\bsoffice\b|\blibreoffice\b", "appel a LibreOffice"),
)

# Shell et reseau dans un .py d'affaire. Le calcul numpy/csv/json reste licite.
# `from urllib.request` doit matcher autant que `import urllib`. `os.path` non.
SHELL_MARKERS = (
    (r"\bimport\s+subprocess\b|\bfrom\s+subprocess\b", "subprocess"),
    (r"\bimport\s+socket\b|\bfrom\s+socket\b", "socket"),
    (r"\bimport\s+urllib\b|\bfrom\s+urllib\b", "urllib"),
    (r"\bimport\s+importlib\b|\bfrom\s+importlib\b", "importlib"),
    (r"\bos\.(?:system|popen|exec\w*|spawn\w*)\s*\(", "os.system / os.popen / os.exec"),
)

# Bibliotheques de calcul explicitement bienvenues dans analysis/.
COMPUTE_MARKERS = (
    (r"\bimport\s+numpy\b|\bfrom\s+numpy\b", "numpy"),
    (r"\bimport\s+scipy\b|\bfrom\s+scipy\b", "scipy"),
    (r"\bmatplotlib\b", "matplotlib"),
    (r"\bimport\s+pandas\b", "pandas"),
    (r"\blmfit\b|\bsklearn\b|\bstatsmodels\b", "lmfit / sklearn / statsmodels"),
    (r"\bimport\s+csv\b|\bimport\s+json\b", "csv / json (stdlib)"),
)

# Toolbox dupliquee dans l'affaire : la toolbox est globale, point.
TOOLBOX_LEAKS = (
    (".venv", "environnement virtuel local"),
    ("venv", "environnement virtuel local"),
    ("env", "environnement virtuel local"),
    ("requirements.txt", "declaration de dependances"),
    ("requirements-dev.txt", "declaration de dependances"),
    ("pyproject.toml", "declaration de dependances"),
    ("poetry.lock", "declaration de dependances"),
    ("Pipfile", "declaration de dependances"),
    ("setup.py", "packaging"),
    ("node_modules", "dependances JS"),
    ("package.json", "dependances JS"),
)

# Noms qui trahissent un parser meme sans import visible (script vide, TODO...).
SUSPICIOUS_NAMES = re.compile(
    r"^(parse|read|extract|convert|lire|lecture|ocr|pdf2|doc2|to_md|md_from)"
    r"[_\-]?.*\.(py|ipynb)$",
    re.IGNORECASE,
)

CODE_EXT = {".py", ".ipynb"}
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", ".cache", "node_modules"}
IMAGE_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".tif", ".tiff", ".bmp",
}


@dataclass
class Finding:
    level: str          # violation | warning | info
    code: str
    path: str
    message: str
    fix: str = ""

    def as_dict(self) -> dict[str, str]:
        return {
            "level": self.level,
            "code": self.code,
            "path": self.path,
            "message": self.message,
            "fix": self.fix,
        }


@dataclass
class Report:
    root: str
    findings: list[Finding] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)

    def add(self, *args: Any, **kwargs: Any) -> None:
        self.findings.append(Finding(*args, **kwargs))

    @property
    def violations(self) -> list[Finding]:
        return [f for f in self.findings if f.level == "violation"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.level == "warning"]


def iter_files(root: Path):
    for path in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_file():
            yield path


def rel_of(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def scan_code_file(path: Path, root: Path, report: Report) -> None:
    rel = rel_of(path, root)
    in_analysis = rel.split("/", 1)[0] == ANALYSIS_DIR
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        report.add("warning", "LECTURE", rel, f"illisible : {exc}")
        return

    hits = [label for pattern, label in DOC_IO_MARKERS if re.search(pattern, text)]
    shell = [label for pattern, label in SHELL_MARKERS if re.search(pattern, text)]
    compute = [label for pattern, label in COMPUTE_MARKERS if re.search(pattern, text)]

    if hits or shell:
        parts = []
        if hits:
            parts.append("I/O documentaire : " + ", ".join(sorted(set(hits))))
        if shell:
            parts.append("shell ou reseau : " + ", ".join(sorted(set(shell))))
        if hits and not shell:
            fix = (
                "Supprimer ce fichier et passer par le MCP `doc_extract` / "
                "`doc_write`, ou par $AGENT_LAB_HOME/scripts si le MCP est hors service."
            )
        else:
            fix = (
                "Retirer shell et reseau. Le calcul dans analysis/ reste numpy, "
                "csv, json. Un outil externe vit dans la toolbox globale."
            )
        report.add(
            "violation",
            "PARSER",
            rel,
            " ; ".join(parts),
            fix=fix,
        )
        return

    if not in_analysis:
        report.add(
            "violation",
            "HORS_COULOIR",
            rel,
            f"code hors du couloir `{ANALYSIS_DIR}/`",
            fix=f"Deplacer dans `{ANALYSIS_DIR}/` s'il s'agit de calcul, sinon supprimer.",
        )
        return

    if SUSPICIOUS_NAMES.match(path.name) and not compute:
        report.add(
            "warning",
            "NOM_SUSPECT",
            rel,
            "nom evoquant un parser, et aucune bibliotheque de calcul detectee",
            fix="Renommer d'apres la grandeur calculee, ou supprimer si c'est un parser.",
        )
        return

    report.add(
        "info",
        "ANALYSE_OK",
        rel,
        "analyse autorisee" + (f" ({', '.join(compute)})" if compute else ""),
    )


def check_toolbox_leaks(root: Path, report: Report) -> None:
    for name, what in TOOLBOX_LEAKS:
        candidate = root / name
        if candidate.exists():
            report.add(
                "violation",
                "TOOLBOX_LOCALE",
                name,
                f"{what} duplique dans l'affaire",
                fix="Supprimer : la toolbox et son venv sont globaux ($AGENT_LAB_HOME).",
            )


def check_structure(root: Path, report: Report) -> None:
    for name in ("sources", "extracts", "output"):
        if not (root / name).is_dir():
            report.add(
                "warning",
                "STRUCTURE",
                name + "/",
                "repertoire de la convention absent",
                fix="Lancer la skill `case-intake` ou creer le repertoire.",
            )
    for name in ("AGENTS.md", "NOTES.md"):
        if not (root / name).is_file():
            report.add(
                "warning",
                "CONTEXTE",
                name,
                "fichier de contexte absent : l'agent demarre sans consigne",
                fix="Copier $AGENT_LAB_HOME/templates/ vers l'affaire.",
            )


FM_PRODUCED = re.compile(r"^produced_by:\s*(.+)$", re.MULTILINE)
BROKEN_CASE_LINK = re.compile(r"\]\((?:sources|extracts)/")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def recorded_sha256(meta_path: Path) -> str:
    payload = recorded_meta(meta_path)
    recorded = payload.get("sha256")
    return recorded if isinstance(recorded, str) else ""


def recorded_meta(meta_path: Path) -> dict:
    try:
        payload = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def projet_perime(md_path: Path, report: Report, rel: str) -> None:
    """PERIME si les octets du canonique, hors affaire, ne matchent plus le meta."""
    meta_path = md_path.with_name(md_path.name.removesuffix(".md") + ".meta.json")
    payload = recorded_meta(meta_path)
    recorded = payload.get("sha256")
    canon = payload.get("canonical_path")
    if not isinstance(recorded, str) or not recorded or not isinstance(canon, str) or not canon:
        return
    origin = Path(canon)
    if not origin.is_file():
        report.add(
            "info",
            "CANONIQUE",
            rel,
            "canonique absent : l'instantane n'a plus de source",
            fix="Retirer l'ancrage ou reposer le fichier a sa place.",
        )
        return
    if file_sha256(origin) != recorded:
        report.add(
            "warning",
            "PERIME",
            rel,
            "sha256 du canonique different du meta : relire cet extrait est faux",
            fix="carte_stage sur ce fichier, apres un oui.",
        )


def check_extracts(root: Path, report: Report) -> None:
    extracts, sources = root / "extracts", root / "sources"
    if not extracts.is_dir():
        return
    produced, orphans = 0, 0
    for path in extracts.rglob("*.md"):
        rel = rel_of(path, root)
        head = path.read_text(encoding="utf-8", errors="replace")[:2048]
        if FM_PRODUCED.search(head):
            produced += 1
        else:
            report.add(
                "warning",
                "PROVENANCE",
                rel,
                "extrait sans `produced_by` : origine non prouvee",
                fix="Reextraire via `doc_extract` pour obtenir un extrait trace.",
            )
        stem = path.relative_to(extracts).as_posix()
        if stem.startswith("projet/"):
            projet_perime(path, report, rel)
            continue
        if sources.is_dir():
            if stem.startswith("wiki/"):
                continue
            if not stem.endswith(".md"):
                continue
            if stem.endswith(".annot.md"):
                source_rel = stem[: -len(".annot.md")]
                tool = "doc_extract_annot"
            else:
                source_rel = stem[:-3]
                tool = "doc_extract"
            source = sources / source_rel
            if not source.is_file():
                orphans += 1
                continue
            meta_path = path.with_name(path.name.removesuffix(".md") + ".meta.json")
            recorded = recorded_sha256(meta_path) if meta_path.is_file() else ""
            if recorded and file_sha256(source) != recorded:
                report.add(
                    "warning",
                    "PERIME",
                    rel,
                    "sha256 de la source different du meta : relire cet extrait est faux",
                    fix=(
                        f"{tool}(file=sources/"
                        + source_rel
                        + ", force=true) sur ce seul fichier."
                    ),
                )
    if orphans:
        report.add(
            "info",
            "ORPHELINS",
            "extracts/",
            f"{orphans} extrait(s) sans source correspondante (source renommee ou supprimee)",
        )
    report.stats["extracts_traces"] = produced


def check_source_images(root: Path, report: Report) -> None:
    sources = root / "sources"
    if not sources.is_dir():
        return
    sources_root = sources.resolve()
    for path in sorted(sources.rglob("*")):
        if not path.is_file():
            continue
        if path.name.endswith(".meta.json"):
            continue
        if path.suffix.lower() not in IMAGE_EXT:
            continue
        rel = rel_of(path, root)
        sidecar = path.with_name(path.name + ".meta.json")
        if not sidecar.is_file():
            report.add(
                "warning",
                "PROVENANCE",
                rel,
                "image sans sidecar de provenance : originale ou extrait ?",
                fix="doc_stage_image(dest=..., kind=original) ou kind=excerpt "
                "from_file=sources/<fichier>.",
            )
            continue
        try:
            meta = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            report.add(
                "warning",
                "PROVENANCE",
                rel,
                "sidecar de provenance illisible",
                fix="Reposer l'image via doc_stage_image avec kind= original ou excerpt.",
            )
            continue
        if not isinstance(meta, dict):
            meta = {}
        kind = str(meta.get("kind") or "unspecified")
        if kind == "unspecified":
            report.add(
                "warning",
                "PROVENANCE",
                rel,
                "provenance non renseignee (kind=unspecified)",
                fix="Relancer doc_stage_image(dest=..., kind=original) ou "
                "kind=excerpt from_file=sources/<fichier> sans recoller.",
            )
            continue
        if kind == "excerpt":
            parent = str(meta.get("parent") or "").strip()
            if not parent:
                report.add(
                    "warning",
                    "PROVENANCE",
                    rel,
                    "extrait sans parent",
                    fix="from_file=sources/<fichier> deja present dans l'affaire.",
                )
                continue
            parent_path = (root / parent).resolve()
            try:
                parent_path.relative_to(sources_root)
            except ValueError:
                report.add(
                    "warning",
                    "PROVENANCE",
                    rel,
                    f"parent hors sources/ : {parent}",
                    fix="from_file doit viser un binaire sous sources/.",
                )
                continue
            if not parent_path.is_file():
                report.add(
                    "warning",
                    "PROVENANCE",
                    rel,
                    f"parent introuvable : {parent}",
                    fix="Deposer le binaire dans sources/ ou corriger from_file.",
                )
            continue
        if kind != "original":
            report.add(
                "warning",
                "PROVENANCE",
                rel,
                f"kind inconnu : {kind}",
                fix="kind=original ou kind=excerpt.",
            )


def check_reprise_legacy(root: Path, report: Report) -> None:
    legacy = root / "output" / "REPRISE.md"
    if legacy.is_file():
        report.add(
            "warning",
            "REPRISE",
            "output/REPRISE.md",
            "ancien format : migrer vers output/reprise/<nom>.md",
            fix="recopier au format output/reprise/<nom>.md puis supprimer l'ancien fichier",
        )


def check_output_links(root: Path, report: Report) -> None:
    for folder in ("output", "analysis"):
        base = root / folder
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.md")):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                report.add("warning", "LECTURE", rel_of(path, root), f"illisible : {exc}")
                continue
            if BROKEN_CASE_LINK.search(text):
                report.add(
                    "warning",
                    "LIEN",
                    rel_of(path, root),
                    "lien ](sources/ ou ](extracts/ sans ../ : casse depuis ce dossier",
                    fix="Ecrire ](../sources/ ou ](../extracts/.",
                )


def check_stray_binaries(root: Path, report: Report) -> None:
    binary = {
        ".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt",
        ".png", ".jpg", ".jpeg", ".webp", ".gif",
    }
    for path in root.iterdir():
        if path.is_file() and path.suffix.lower() in binary:
            report.add(
                "warning",
                "RANGEMENT",
                path.name,
                "document binaire a la racine de l'affaire",
                fix="Deplacer dans `sources/` pour qu'il soit inventorie et extrait.",
            )


def lint(root: Path) -> Report:
    report = Report(root=str(root))
    check_structure(root, report)
    check_toolbox_leaks(root, report)
    check_stray_binaries(root, report)
    check_extracts(root, report)
    check_source_images(root, report)
    check_output_links(root, report)
    check_reprise_legacy(root, report)

    n_code = 0
    for path in iter_files(root):
        if path.suffix.lower() in CODE_EXT:
            n_code += 1
            scan_code_file(path, root, report)
    report.stats.update(
        code_files=n_code,
        sources=sum(1 for _ in (root / "sources").rglob("*"))
        if (root / "sources").is_dir()
        else 0,
        violations=len(report.violations),
        warnings=len(report.warnings),
    )
    return report


SYMBOL = {"violation": "VIOLATION", "warning": "AVERTISSEMENT", "info": "OK"}


def render(report: Report, strict: bool) -> str:
    # Sortie volontairement ASCII : la console d'un poste Windows d'entreprise
    # est souvent en cp850/cp1252 et massacre les tirets cadratins.
    lines = [f"case_lint {VERSION} - affaire : {report.root}", ""]
    for level in ("violation", "warning", "info"):
        items = [f for f in report.findings if f.level == level]
        if not items:
            continue
        for finding in items:
            lines.append(f"[{SYMBOL[level]}] {finding.code} {finding.path}")
            lines.append(f"    {finding.message}")
            if finding.fix:
                lines.append(f"    correctif : {finding.fix}")
        lines.append("")
    n_v, n_w = len(report.violations), len(report.warnings)
    if n_v:
        verdict = f"AFFAIRE POLLUEE : {n_v} violation(s), {n_w} avertissement(s)."
    elif n_w and strict:
        verdict = f"REFUSE EN MODE STRICT : {n_w} avertissement(s)."
    elif n_w:
        verdict = f"AFFAIRE PROPRE, {n_w} avertissement(s) non bloquant(s)."
    else:
        verdict = "AFFAIRE PROPRE."
    lines.append(verdict)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="case_lint.py", description="Controle d'hygiene d'un dossier d'affaire."
    )
    ap.add_argument("--root", default=".", help="racine de l'affaire")
    ap.add_argument("--json", action="store_true", help="rapport machine sur stdout")
    ap.add_argument("--strict", action="store_true", help="avertissements bloquants")
    ap.add_argument("--version", action="version", version=f"case_lint.py {VERSION}")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"repertoire introuvable : {root}", file=sys.stderr)
        return 3

    report = lint(root)
    if args.json:
        print(
            json.dumps(
                {
                    "tool": f"case_lint.py {VERSION}",
                    "root": report.root,
                    "stats": report.stats,
                    "findings": [f.as_dict() for f in report.findings],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(render(report, args.strict))

    if report.violations:
        return 1
    if args.strict and report.warnings:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
