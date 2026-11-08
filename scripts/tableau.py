#!/usr/bin/env python3
"""
Réutilise la définition d'affaire de tools/agentlab_cli.py (is_case, SCAN_IGNORE,
garde is_remote_path) en la copiant : scripts/ n'importe pas tools/. Pas de
profondeur fixe, arrêt au premier dossier d'affaire.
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

from carte import CarteError, ROLE_ORDER, find_project, role_of, safe_rel  # noqa: E402
from reprise import fields_en_cours, parse_fields_from_text  # noqa: E402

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
OUTPUT_BIN = {".docx", ".xlsx", ".xls", ".pdf", ".pptx"}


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

    root = drive if drive.endswith("\\") else drive + "\\"
    try:
        kind = ctypes.windll.kernel32.GetDriveTypeW(root)
    except (AttributeError, OSError):
        return False
    return kind == 4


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
    return found


def load_project_roles(project: Path) -> dict[str, list[str]]:
    text = (project / "projet.json").read_text(encoding="utf-8")
    data = json.loads(text)
    roles: dict[str, list[str]] = {}
    raw_roles = data.get("roles") or {}
    for name in ROLE_ORDER:
        value = raw_roles.get(name, [])
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            raise CarteError(2, f"role invalide : {name}")
        cleaned: list[str] = []
        for item in value:
            rel = safe_rel(str(item))
            if rel is None:
                raise CarteError(2, f"chemin de role invalide : {item}")
            cleaned.append(rel)
        roles[name] = cleaned
    return roles


def case_rel(project: Path, case: Path) -> str:
    try:
        return case.resolve().relative_to(project.resolve()).as_posix()
    except ValueError:
        return case.name


def paris_stamp(stamp: str) -> str:
    text = (stamp or "").strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    when = datetime.fromisoformat(text)
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    local = when.astimezone(PARIS)
    return local.strftime("%Y-%m-%d %H:%M")


def last_activity_mtime(case: Path) -> float:
    best = 0.0
    notes = case / "NOTES.md"
    if notes.is_file():
        best = max(best, notes.stat().st_mtime)
    output = case / "output"
    if output.is_dir():
        for path in output.rglob("*.md"):
            if path.is_file():
                best = max(best, path.stat().st_mtime)
    return best


def fmt_activity_date(mtime: float) -> str:
    if mtime <= 0:
        return "—"
    when = datetime.fromtimestamp(mtime, tz=timezone.utc).astimezone(PARIS)
    return when.strftime("%Y-%m-%d")


def fmt_date(mtime: float) -> str:
    if mtime <= 0:
        return "—"
    when = datetime.fromtimestamp(mtime, tz=timezone.utc).astimezone(PARIS)
    return when.strftime("%Y-%m-%d")


def count_sources(case: Path) -> tuple[int, float]:
    root = case / "sources"
    if not root.is_dir():
        return 0, 0.0
    count = 0
    latest = 0.0
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.name.startswith(".") or path.suffix.lower() in SKIP_SOURCE_SUFFIX:
            continue
        count += 1
        latest = max(latest, path.stat().st_mtime)
    return count, latest


def is_reprise(case: Path, path: Path) -> bool:
    try:
        rel = path.relative_to(case / "output").as_posix()
    except ValueError:
        return False
    if rel == "REPRISE.md":
        return True
    return rel.startswith("reprise/")


def count_livrables(case: Path) -> int:
    root = case / "output"
    if not root.is_dir():
        return 0
    total = 0
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if is_reprise(case, path):
            continue
        if path.suffix.lower() in {".md"} or path.suffix.lower() in OUTPUT_BIN:
            total += 1
    return total


def last_output_mtime(case: Path) -> float:
    root = case / "output"
    if not root.is_dir():
        return 0.0
    best = 0.0
    for path in root.rglob("*"):
        if not path.is_file() or is_reprise(case, path):
            continue
        best = max(best, path.stat().st_mtime)
    return best


def _reprise_progress(text: str) -> tuple[int, int, str] | None:
    fields = parse_fields_from_text(text)
    if not fields_en_cours(fields):
        return None
    n = len(fields.sections)
    k = sum(1 for checked, _ in fields.sections if checked)
    m = sum(1 for checked, _ in fields.attente if not checked)
    suffixe = f" ({m} en attente)" if m else ""
    return (k, n, suffixe)


def drafts_in_progress(case: Path) -> list[tuple[str, int, int, str]]:
    rep_dir = case / "output" / "reprise"
    if not rep_dir.is_dir():
        return []
    out: list[tuple[str, int, int, str]] = []
    for path in sorted(rep_dir.glob("*.md")):
        try:
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        prog = _reprise_progress(text)
        if prog is None:
            continue
        k, n, suffixe = prog
        out.append((path.stem, k, n, suffixe))
    return out


def missing_mirrors(case: Path) -> list[str]:
    sources = case / "sources"
    if not sources.is_dir():
        return []
    missing: list[str] = []
    for path in sorted(sources.rglob("*")):
        if not path.is_file() or path.name.startswith("."):
            continue
        rel = path.relative_to(sources).as_posix()
        if path.suffix.lower() in SKIP_SOURCE_SUFFIX:
            continue
        md = case / "extracts" / f"{rel}.md"
        meta = case / "extracts" / f"{rel}.meta.json"
        if not md.is_file() or not meta.is_file():
            missing.append(rel)
    return missing


def _list_field(payload: dict, key: str) -> list[str]:
    value = payload.get(key)
    if not isinstance(value, list):
        return []
    return [str(x) for x in value if str(x).strip()]


def quality_state(case: Path) -> tuple[bool, list[str], list[str], list[str]]:
    path = case / "extracts" / "_quality.json"
    if not path.is_file():
        return False, [], [], []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False, [], [], []
    if not isinstance(payload, dict):
        return False, [], [], []
    return (
        True,
        _list_field(payload, "stale"),
        _list_field(payload, "needs_ocr"),
        _list_field(payload, "vlm_disputed"),
    )


def count_section_bullets(notes: Path, heading: str) -> int:
    lines = notes.read_text(encoding="utf-8").splitlines()
    collecting = False
    total = 0
    target = heading.casefold()
    for line in lines:
        if line.startswith("## "):
            if collecting:
                break
            collecting = line.strip().casefold() == target
            continue
        if not collecting:
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("<!--"):
            continue
        if stripped.startswith("- "):
            total += 1
    return total


def build_alerts(case: Path) -> str:
    parts: list[str] = []
    quality_ok, stale, ocr, _disputed = quality_state(case)
    if not quality_ok:
        parts.append("inventaire non extrait")
    for name in sorted(stale):
        parts.append(f"périmé: {name}")
    for name in sorted(ocr):
        parts.append(f"ocr: {name}")
    for rel in sorted(missing_mirrors(case)):
        parts.append(f"non extrait: {rel}")
    _count, src_latest = count_sources(case)
    out_latest = last_output_mtime(case)
    if out_latest > 0 and src_latest > out_latest:
        parts.append("source plus récente que le dernier livrable")
    notes = case / "NOTES.md"
    if notes.is_file():
        try:
            open_pts = count_section_bullets(notes, "## Points ouverts")
            confirm = count_section_bullets(notes, "## Valeurs à confirmer")
            if open_pts:
                parts.append(f"Points ouverts: {open_pts}")
            if confirm:
                parts.append(f"Valeurs à confirmer: {confirm}")
        except UnicodeDecodeError:
            raise
    drafts = drafts_in_progress(case)
    if drafts:
        shown = drafts[:3]
        bits = [f"{name} {k}/{n}{suffixe}" for name, k, n, suffixe in shown]
        extra = len(drafts) - len(shown)
        if extra > 0:
            bits.append(f"+{extra}")
        parts.append("rédaction en cours : " + ", ".join(bits))
    return "; ".join(parts) if parts else "—"


def row_for_case(
    project: Path,
    case: Path,
    roles: dict[str, list[str]],
    activity: float | None = None,
) -> dict[str, str]:
    rel = case_rel(project, case)
    role = role_of(rel, roles) or "—"
    if activity is None:
        activity = last_activity_mtime(case)
    src_n, src_latest = count_sources(case)
    livrables = count_livrables(case)
    sources_cell = f"{src_n}" if src_n else "0"
    if src_latest > 0:
        sources_cell += f" ({fmt_date(src_latest)})"
    return {
        "affaire": rel,
        "role": role,
        "activity": fmt_activity_date(activity),
        "_sort": activity,
        "sources": sources_cell,
        "livrables": str(livrables),
        "alertes": build_alerts(case),
    }


def render_table(
    rows: list[dict[str, str]], stamp: str, truncated: int = 0, filters: str = ""
) -> str:
    header = [
        "# TABLEAU",
        "",
        f"Généré le {paris_stamp(stamp)} (heure de Paris) — calcul automatique, rien n'est interprété",
        "",
        CITATIONS_NOTE,
        "",
    ]
    if filters:
        header += [f"Filtre : {filters}", ""]
    header += [
        "| Affaire | Rôle | Dernière activité | Sources | Livrables | Alertes |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    body = [
        f"| {r['affaire']} | {r['role']} | {r['activity']} | {r['sources']} | {r['livrables']} | {r['alertes']} |"
        for r in rows
    ]
    if truncated:
        body.append("")
        body.append(
            f"… {truncated} affaires de plus (les moins récemment actives ; "
            "--sous-dossier ou --annee pour filtrer)"
        )
    if not rows:
        body.append("| _aucune_ | — | — | — | — | — |")
    return "\n".join(header + body).rstrip() + "\n"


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


def activity_year(mtime: float) -> str:
    """Annee civile (Paris) de la derniere activite, '' si aucune."""
    if mtime <= 0:
        return ""
    return datetime.fromtimestamp(mtime, tz=timezone.utc).astimezone(PARIS).strftime("%Y")


def build_tableau(project: Path, stamp: str, sous_dossier: str = "", annee: str = "") -> str:
    """Les MAX_CASES affaires les plus recemment actives, apres filtres optionnels."""
    roles = load_project_roles(project)
    cases = list_cases(project)
    prefix = (sous_dossier or "").replace("\\", "/").strip().strip("/")
    if prefix:
        cases = [
            c
            for c in cases
            if case_rel(project, c) == prefix or case_rel(project, c).startswith(prefix + "/")
        ]
    activity = {c: last_activity_mtime(c) for c in cases}
    if annee:
        cases = [c for c in cases if activity_year(activity[c]) == annee]
    cases.sort(key=lambda c: (-activity[c], case_rel(project, c).casefold()))
    extra = max(0, len(cases) - MAX_CASES)
    cases = cases[:MAX_CASES]
    rows = [row_for_case(project, case, roles, activity[case]) for case in cases]
    rows.sort(key=lambda r: (-r["_sort"], r["affaire"].casefold()))
    for row in rows:
        row.pop("_sort", None)
    filters = " ; ".join(
        item
        for item in (
            f"sous-dossier {prefix}" if prefix else "",
            f"annee {annee}" if annee else "",
        )
        if item
    )
    return render_table(rows, stamp, extra, filters)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Tableau de bord projet.")
    ap.add_argument("--root", default=".", help="point de départ (affaire ou projet)")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--now", default="", help="horodatage ISO")
    ap.add_argument("--sous-dossier", default="", help="affaires sous ce chemin du projet")
    ap.add_argument("--annee", default="", help="annee de derniere activite (AAAA)")
    args = ap.parse_args(argv)
    annee = (args.annee or "").strip()
    if annee and not (len(annee) == 4 and annee.isdigit()):
        print("--annee attend 4 chiffres (exemple 2026)", file=sys.stderr)
        return 2

    start = Path(args.root).resolve()
    if not start.exists():
        print(f"chemin introuvable : {start}", file=sys.stderr)
        return 2

    project = find_project(start)
    if project is None:
        print(PROJECT_MISSING, file=sys.stderr)
        return 3

    stamp = (args.now or "").strip() or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        text = build_tableau(project, stamp, args.sous_dossier, annee)
    except CarteError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except UnicodeDecodeError:
        print("fichier projet ou NOTES illisible (encodage)", file=sys.stderr)
        return 2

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
