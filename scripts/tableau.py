#!/usr/bin/env python3
"""
agent-lab :: tableau.py

Tableau de bord projet : affaires, miroirs, alertes qualite, points ouverts.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from carte import find_project, load_marker, role_of  # noqa: E402

CASE_DIRS = ("sources", "extracts", "output", "analysis")
SCAN_IGNORE = {
    "_bak",
    "_old",
    "old",
    "temp",
    "export",
    ".obsidian",
    "__macosx",
    ".git",
    "node_modules",
    ".kilo",
    "cursor",
    ".agent-lab",
}
MAX_CASES = 50
PARIS = ZoneInfo("Europe/Paris")
CITATIONS_NOTE = (
    "Contrôle des citations : jamais lancé automatiquement, à lancer par /qa"
)
PROJECT_MISSING = "PROJET ABSENT — pas de tableau"
SKIP_SOURCE_SUFFIX = {".meta.json"}


def is_case(path: Path) -> bool:
    return all((path / name).is_dir() for name in CASE_DIRS)


def _skip_scan_name(name: str) -> bool:
    folded = name.casefold()
    return folded.startswith(".") or folded in {item.casefold() for item in SCAN_IGNORE}


def is_remote_path(path: Path) -> bool:
    text = str(path)
    if text.startswith("\\\\") or text.startswith("//"):
        return True
    if os.name != "nt":
        return False
    drive = path.drive
    if not drive:
        return False
    import ctypes

    drive_remote = 4
    root = drive if drive.endswith("\\") else drive + "\\"
    try:
        kind = ctypes.windll.kernel32.GetDriveTypeW(root)
    except (AttributeError, OSError):
        return False
    return kind == drive_remote


def list_cases(project: Path) -> list[Path]:
    project = project.resolve()
    found: list[Path] = []

    def onerror(_err: OSError) -> None:
        return

    for dirpath, dirnames, _filenames in os.walk(project, followlinks=False, onerror=onerror):
        current = Path(dirpath)
        if not current.is_relative_to(project) or is_remote_path(current):
            dirnames[:] = []
            continue
        dirnames[:] = [
            name
            for name in dirnames
            if not _skip_scan_name(name) and not is_remote_path(current / name)
        ]
        if is_case(current):
            found.append(current)
            dirnames[:] = []
    found.sort(key=lambda item: str(item).casefold())
    return found


def case_rel(project: Path, case: Path) -> str:
    try:
        return case.resolve().relative_to(project.resolve()).as_posix()
    except ValueError:
        return case.name


def paris_header(stamp: str) -> str:
    text = (stamp or "").strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    when = datetime.fromisoformat(text)
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    local = when.astimezone(PARIS)
    return local.strftime("%Y-%m-%d %H:%M") + " (Europe/Paris)"


def count_files(folder: Path) -> int:
    if not folder.is_dir():
        return 0
    total = 0
    for path in folder.rglob("*"):
        if path.is_file():
            total += 1
    return total


def missing_mirrors(case: Path) -> list[str]:
    sources = case / "sources"
    if not sources.is_dir():
        return []
    missing: list[str] = []
    for path in sorted(sources.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(sources).as_posix()
        if path.name.startswith(".") or path.suffix.lower() in SKIP_SOURCE_SUFFIX:
            continue
        md = case / "extracts" / f"{rel}.md"
        if not md.is_file():
            missing.append(rel)
    return missing


def quality_alerts(case: Path) -> str:
    path = case / "extracts" / "_quality.json"
    if not path.is_file():
        return "—"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "—"
    if not isinstance(payload, dict):
        return "—"
    parts: list[str] = []
    for key in ("needs_ocr", "stale", "vlm_disputed"):
        values = payload.get(key) or []
        if isinstance(values, list) and values:
            parts.append(f"{key}={len(values)}")
    missing = payload.get("numbers_pages_missing") or []
    if isinstance(missing, list) and missing:
        parts.append(f"numbers_pages_missing={len(missing)}")
    return ", ".join(parts) if parts else "—"


def open_points(case: Path) -> list[str]:
    notes = case / "NOTES.md"
    if not notes.is_file():
        return []
    lines = notes.read_text(encoding="utf-8").splitlines()
    collecting = False
    out: list[str] = []
    for line in lines:
        if line.startswith("## "):
            if collecting:
                break
            if line.strip().casefold() == "## points ouverts":
                collecting = True
            continue
        if not collecting:
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("<!--"):
            continue
        if stripped.startswith("- "):
            stripped = stripped[2:].strip()
        out.append(stripped)
    return out


def has_sources_component(path: Path) -> bool:
    return any(part.casefold() == "sources" for part in path.resolve().parts)


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tableau-", suffix=".md", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except OSError:
        if tmp.is_file():
            tmp.unlink(missing_ok=True)
        raise


def render_case(project: Path, case: Path, roles: dict[str, list[str]]) -> list[str]:
    rel = case_rel(project, case)
    role = role_of(rel, roles) or "hors rôle"
    mirrors = missing_mirrors(case)
    points = open_points(case)
    lines = [
        f"### {rel}",
        f"- Rôle : {role}",
        f"- Activité : {case.name}",
        f"- Sources : {count_files(case / 'sources')}",
        f"- Output : {count_files(case / 'output')}",
        f"- Alertes : {quality_alerts(case)}",
        f"- Miroirs manquants : {', '.join(mirrors) if mirrors else '—'}",
        f"- Points ouverts : {', '.join(points) if points else '—'}",
    ]
    return lines


def build_tableau(project: Path, stamp: str) -> str:
    marker = load_marker(project)
    roles = marker["roles"]
    cases = list_cases(project)
    total = len(cases)
    if total > MAX_CASES:
        cases = cases[:MAX_CASES]
    header = [
        "# TABLEAU",
        "",
        f"Généré le {paris_header(stamp)}.",
        "",
        CITATIONS_NOTE,
        "",
        f"## Affaires ({len(cases)}" + (f" / {total})" if total > MAX_CASES else ")"),
        "",
    ]
    body: list[str] = []
    if not cases:
        body.append("_Aucune affaire détectée._")
    else:
        for case in cases:
            body.extend(render_case(project, case, roles))
            body.append("")
    return "\n".join(header + body).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Tableau de bord projet.")
    ap.add_argument("--root", default=".", help="point de départ (affaire ou projet)")
    ap.add_argument("--write", action="store_true", help="écrire TABLEAU.md à la racine du projet")
    ap.add_argument("--now", default="", help="horodatage ISO (ex. 2026-10-23T14:00:00Z)")
    args = ap.parse_args(argv)

    start = Path(args.root).resolve()
    if not start.exists():
        print(f"chemin introuvable : {start}", file=sys.stderr)
        return 2

    project = find_project(start)
    if project is None:
        print(PROJECT_MISSING, file=sys.stderr)
        return 3

    stamp = (args.now or "").strip() or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    text = build_tableau(project, stamp)
    print(text, end="")

    if not args.write:
        return 0

    if has_sources_component(start) or has_sources_component(project):
        print("refus : 'sources' dans le chemin du projet", file=sys.stderr)
        return 2

    target = project / "TABLEAU.md"
    try:
        atomic_write(target, text)
    except OSError as exc:
        print(f"écriture impossible : {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
