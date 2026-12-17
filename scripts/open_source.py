#!/usr/bin/env python3
"""Ouvre une citation : PDF à la page (SumatraPDF, Acrobat ou lecteur par défaut),
document Word, Excel ou PowerPoint avec l'application associée (sans page)."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

VERSION = "1.0.0"

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from check_citations import CITE_RE, CITE_RE_BRACKET, SOURCE_CITE_RE, SOURCE_CITE_RE_BRACKET  # noqa: E402

_CITE_PARSE = (CITE_RE_BRACKET, CITE_RE, SOURCE_CITE_RE_BRACKET, SOURCE_CITE_RE)

ACROBAT_NAMES = frozenset(
    {
        "acrobat.exe",
        "acrord32.exe",
    }
)

ACROBAT_CANDIDATES = (
    Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    / "Adobe"
    / "Acrobat DC"
    / "Acrobat"
    / "Acrobat.exe",
    Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    / "Adobe"
    / "Acrobat Reader DC"
    / "Reader"
    / "AcroRd32.exe",
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    / "Adobe"
    / "Acrobat DC"
    / "Acrobat"
    / "Acrobat.exe",
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    / "Adobe"
    / "Acrobat Reader DC"
    / "Reader"
    / "AcroRd32.exe",
)

PDF_SUFFIXES = frozenset({".pdf"})
OFFICE_SUFFIXES = frozenset({".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx"})
OPENABLE_SUFFIXES = PDF_SUFFIXES | OFFICE_SUFFIXES

SUMATRA_NAME = "sumatrapdf.exe"

SUMATRA_CANDIDATES = (
    Path(os.environ.get("LOCALAPPDATA", "")) / "SumatraPDF" / "SumatraPDF.exe",
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "SumatraPDF" / "SumatraPDF.exe",
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    / "SumatraPDF"
    / "SumatraPDF.exe",
)


def find_project(start: Path) -> Path | None:
    from carte import find_project as _find

    return _find(start)


_TOLERANT_EXT = r"pdf|docx|doc|xlsx|xls|pptx|ppt"
_TOLERANT_PREFIX = r"(?:\.\./|\./|\.\.\\|\.\\)?"
_TOLERANT_INNER = re.compile(
    rf"^(?P<path>{_TOLERANT_PREFIX}(?:"
    rf"extracts[/\\].+\.(?:{_TOLERANT_EXT})\.md"
    rf"|sources[/\\].+\.(?:{_TOLERANT_EXT})"
    rf"))#page[:=](?P<page>\d+)$",
    re.IGNORECASE,
)


def _balanced_bracket(text: str, start: int) -> str | None:
    """Premier crochet équilibré. Un `]` de `[n]` dans le nom ne le ferme pas."""
    if start >= len(text) or text[start] != "[":
        return None
    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char in "\r\n":
            return None
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return None


def _strip_rel(path: str) -> str:
    path = path.replace("\\", "/")
    if path.startswith("../"):
        return path[3:]
    if path.startswith("./"):
        return path[2:]
    return path


def _parse_tolerant(text: str) -> tuple[str, int] | None:
    """`./`, `#page=` et `[n]` dans le nom. Même borne que le plugin cite."""
    start = 0
    while True:
        index = text.find("[", start)
        if index < 0:
            return None
        bracket = _balanced_bracket(text, index)
        if bracket is None:
            start = index + 1
            continue
        match = _TOLERANT_INNER.match(bracket[1:-1])
        if match:
            return _strip_rel(match.group("path")), int(match.group("page"))
        start = index + 1


def parse_cite(raw: str) -> tuple[str, int] | tuple[None, None]:
    text = (raw or "").strip()
    for pattern in _CITE_PARSE:
        match = pattern.search(text)
        if match:
            page = int(match.group("page"))
            path = _strip_rel(match.group("path"))
            return path, page
    tolerant = _parse_tolerant(text)
    if tolerant is not None:
        return tolerant
    return None, None


def meta_path_for_extract(md_rel: str, case: Path) -> Path:
    rel = md_rel.replace("\\", "/")
    if rel.startswith("extracts/") and rel.endswith(".md"):
        name = rel[len("extracts/") : -len(".md")]
        return case / "extracts" / f"{name}.meta.json"
    return case / rel


def mirror_extract_to_source(extract_rel: str) -> str | None:
    rel = extract_rel.replace("\\", "/")
    if rel.startswith("../"):
        rel = rel[3:]
    if rel.startswith("sources/"):
        return rel
    if rel.startswith("extracts/") and rel.endswith(".md"):
        inner = rel[len("extracts/") : -len(".md")]
        return f"sources/{inner}"
    return None


def load_meta(meta_path: Path) -> dict[str, Any]:
    if not meta_path.is_file():
        return {}
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def under_case(case: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(case.resolve())
        return True
    except ValueError:
        return False


def _extract_owner(md_path: Path) -> Path | None:
    """Affaire qui contient ce fichier sous extracts/."""
    parts = md_path.parts
    for index in range(len(parts) - 1, 0, -1):
        if parts[index].lower() == "extracts":
            return Path(*parts[:index])
    return None


def _openable_stem(name: str, allowed: frozenset[str]) -> str | None:
    """`note.docx.md` → `note.docx` si l'extension est ouvrable."""
    if not name.lower().endswith(".md"):
        return None
    stem = name[:-3]
    if Path(stem).suffix.lower() not in allowed:
        return None
    return stem


def follow_extract_document(md_path: Path, allowed: frozenset[str]) -> Path | None:
    """Un ancrage `extracts/projet/…/fichier.docx.md` désigne l'extrait, pas le Word.

    Le document est celui que le meta de cet extrait nomme, sinon le miroir
    `sources/` de l'affaire d'origine.
    """
    stem = _openable_stem(md_path.name, allowed)
    owner = _extract_owner(md_path)
    if stem is None or owner is None:
        return None
    candidates: list[Path] = []
    meta = load_meta(md_path.with_name(stem + ".meta.json"))
    source = meta.get("source")
    if isinstance(source, str) and source.strip():
        rel = source.replace("\\", "/").strip()
        if ".." not in rel.split("/") and not rel.startswith(("/", "\\")) and not re.match(r"^[A-Za-z]:", rel):
            if rel.lower().startswith("sources/"):
                candidates.append(owner / rel)
            else:
                candidates.append(owner / "sources" / rel)
                candidates.append(owner / rel)
    try:
        rel_to_owner = md_path.resolve().relative_to(owner.resolve()).as_posix()
    except ValueError:
        rel_to_owner = ""
    if rel_to_owner.lower().startswith("extracts/") and rel_to_owner.lower().endswith(".md"):
        mirrored = "sources/" + rel_to_owner[len("extracts/") : -len(".md")]
        candidates.append(owner / mirrored)
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved.is_file() and resolved.suffix.lower() in allowed and under_case(owner, resolved):
            return resolved
    return None


def resolve_target(
    case: Path, cite_path: str, page: int, allowed: frozenset[str]
) -> tuple[Path | None, str]:
    rel = cite_path.replace("\\", "/")
    if ".." in rel.split("/"):
        return None, "chemin refusé (..)"
    extract_md: str | None = None
    if rel.startswith("extracts/") and rel.endswith(".md"):
        extract_md = rel
    elif rel.startswith("sources/"):
        stem = rel[len("sources/") :]
        extract_md = f"extracts/{stem}.md"

    candidates: list[Path] = []
    messages: list[str] = []

    if extract_md:
        meta = load_meta(meta_path_for_extract(extract_md, case))
        source_rel = meta.get("source")
        if isinstance(source_rel, str) and source_rel.strip():
            candidates.append(case / source_rel.replace("\\", "/"))
        mirrored = mirror_extract_to_source(extract_md)
        if mirrored:
            candidates.append(case / mirrored)
        if extract_md.replace("\\", "/").startswith("extracts/projet/"):
            canonical = meta.get("canonical_path")
            if isinstance(canonical, str) and canonical.strip():
                project = find_project(case)
                if project is None:
                    return None, "projet introuvable pour canonical_path"
                canon = Path(canonical)
                if not canon.is_file():
                    return None, "fichier canonique absent"
                try:
                    canon.resolve().relative_to(project.resolve())
                except ValueError:
                    return None, "canonical_path hors projet"
                candidates.append(canon)
    elif rel.startswith("sources/"):
        candidates.append(case / rel)

    for candidate in candidates:
        if not candidate.is_file():
            messages.append(f"absent : {candidate}")
            continue
        if candidate.suffix.lower() not in allowed:
            followed = follow_extract_document(candidate, allowed)
            if followed is None:
                if _openable_stem(candidate.name, allowed):
                    return None, "document source introuvable"
                if allowed == PDF_SUFFIXES:
                    return None, "la cible n'est pas un PDF"
                return None, "la cible n'est pas un document ouvrable"
            candidate = followed
        project = find_project(case)
        inside = under_case(case, candidate) or (
            extract_md
            and extract_md.replace("\\", "/").startswith("extracts/projet/")
            and project is not None
            and under_case(project, candidate)
        )
        if not inside:
            return None, "chemin hors affaire ou hors projet"
        return candidate.resolve(), ""

    return None, messages[-1] if messages else "source introuvable"


def resolve_pdf(case: Path, cite_path: str, page: int) -> tuple[Path | None, str]:
    return resolve_target(case, cite_path, page, PDF_SUFFIXES)


def resolve_openable(case: Path, cite_path: str, page: int) -> tuple[Path | None, str]:
    return resolve_target(case, cite_path, page, OPENABLE_SUFFIXES)


def acrobat_exe() -> Path | None:
    override = os.environ.get("LAB_ACROBAT", "").strip()
    if override:
        path = Path(override)
        if path.name.lower() in ACROBAT_NAMES and path.is_file():
            return path
        return None
    for candidate in ACROBAT_CANDIDATES:
        if candidate.is_file() and candidate.name.lower() in ACROBAT_NAMES:
            return candidate
    return None


def sumatra_exe() -> Path | None:
    override = os.environ.get("LAB_SUMATRA", "").strip()
    if override:
        path = Path(override)
        if path.name.lower() == SUMATRA_NAME and path.is_file():
            return path
        return None
    for candidate in SUMATRA_CANDIDATES:
        if candidate.is_file() and candidate.name.lower() == SUMATRA_NAME:
            return candidate
    return None


def open_pdf(pdf: Path, page: int, popen=None) -> tuple[list[str] | None, str]:
    """Retourne la commande lancée ou None si refus."""
    sumatra = sumatra_exe()
    if sumatra is not None:
        args = [str(sumatra), "-reuse-instance", "-page", str(page), str(pdf)]
        if popen is None:
            subprocess.Popen(args)
        else:
            popen(args)
        return args, f"SumatraPDF page {page}"
    acrobat = acrobat_exe()
    if acrobat is not None:
        # /n : instance séparée. Sans lui, Reader réutilise la fenêtre déjà
        # ouverte et le second PDF met environ 40 s à apparaître en onglet.
        args = [str(acrobat), "/n", "/A", f"page={page}", str(pdf)]
        if popen is None:
            subprocess.Popen(args)
        else:
            popen(args)
        return args, f"Acrobat page {page}"
    startfile = getattr(os, "startfile", None)
    if startfile is not None:
        startfile(str(pdf))
        return ["startfile", str(pdf)], "lecteur par défaut (page 1, lecteur dédié absent)"
    return None, "lecteur par défaut indisponible (Sumatra/Acrobat absents, pas de startfile)"


def open_office(path: Path, popen=None) -> tuple[list[str] | None, str]:
    """Ouvre un document bureautique. La page de la citation n'est pas positionnée."""
    args = ["startfile", str(path)]
    if popen is not None:
        popen(args)
        return args, "document ouvert (page non positionnée)"
    startfile = getattr(os, "startfile", None)
    if startfile is None:
        return None, "ouverture du document indisponible"
    startfile(str(path))
    return args, "document ouvert (page non positionnée)"


def open_citation(case: Path, cite: str, popen=None) -> tuple[int, str]:
    path, page = parse_cite(cite)
    if path is None or page is None:
        return 2, "citation non reconnue"
    target, error = resolve_openable(case, path, page)
    if target is None:
        return 3, error
    if target.suffix.lower() == ".pdf":
        cmd, note = open_pdf(target, page, popen=popen)
    else:
        cmd, note = open_office(target, popen=popen)
        if cmd is None:
            return 3, note
    rendered = " ".join(cmd) if cmd else note
    return 0, f"{rendered}\n{note}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="open_source.py")
    parser.add_argument("--cite", required=True)
    parser.add_argument("--root", default=".", help="racine de l'affaire")
    parser.add_argument("--version", action="version", version=f"open_source.py {VERSION}")
    args = parser.parse_args(argv)
    case = Path(args.root).resolve()
    if not case.is_dir():
        print("affaire introuvable", file=sys.stderr)
        return 4
    code, message = open_citation(case, args.cite)
    print(message)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
