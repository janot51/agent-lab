#!/usr/bin/env python3
"""Ouvre une citation vers le PDF source à la page demandée (SumatraPDF, Acrobat ou lecteur par défaut)."""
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


def parse_cite(raw: str) -> tuple[str, int] | tuple[None, None]:
    text = (raw or "").strip()
    for pattern in _CITE_PARSE:
        match = pattern.search(text)
        if match:
            page = int(match.group("page"))
            path = match.group("path").replace("\\", "/")
            if path.startswith("../"):
                path = path[3:]
            return path, page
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


def resolve_pdf(case: Path, cite_path: str, page: int) -> tuple[Path | None, str]:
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
        if candidate.suffix.lower() != ".pdf":
            return None, "la cible n'est pas un PDF"
        project = find_project(case)
        allowed = under_case(case, candidate) or (
            extract_md
            and extract_md.replace("\\", "/").startswith("extracts/projet/")
            and project is not None
            and under_case(project, candidate)
        )
        if not allowed:
            return None, "chemin hors affaire ou hors projet"
        return candidate.resolve(), ""

    return None, messages[-1] if messages else "source introuvable"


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


def open_citation(case: Path, cite: str, popen=None) -> tuple[int, str]:
    path, page = parse_cite(cite)
    if path is None or page is None:
        return 2, "citation non reconnue"
    pdf, error = resolve_pdf(case, path, page)
    if pdf is None:
        return 3, error
    cmd, note = open_pdf(pdf, page, popen=popen)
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
