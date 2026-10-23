#!/usr/bin/env python3
"""Façade mince : repérer une affaire, copier des sources, journaliser."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HOME = Path(os.environ.get("AGENT_LAB_HOME") or Path(__file__).resolve().parent.parent)
SCRIPTS = HOME / "scripts"

CASE_DIRS = ("sources", "extracts", "output", "analysis")
# Même esprit que le parcours de la carte : pas de descente dans les caches.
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


def _ensure_scripts_path() -> None:
    scripts = str(SCRIPTS)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)


def find_case(path: Path | str) -> Path | None:
    """Remonte jusqu'à un dossier contenant sources/, extracts/, output/ et analysis/."""
    current = Path(path).resolve()
    if current.is_file():
        current = current.parent
    for parent in (current, *current.parents):
        if is_case(parent):
            return parent
        if parent == parent.parent:
            break
    return None


def state_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    path = Path(local) / "agent-lab"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_file() -> Path:
    path = state_dir() / "logs" / "agentlab.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def last_case_file() -> Path:
    return state_dir() / "last-case.json"


def is_case(path: Path) -> bool:
    return all((path / name).is_dir() for name in CASE_DIRS)


def find_project(path: Path | str) -> Path | None:
    """Remonte jusqu'au dossier qui contient `.agent-lab`."""
    current = Path(path).resolve()
    if current.is_file():
        current = current.parent
    for parent in (current, *current.parents):
        if (parent / ".agent-lab").is_dir():
            return parent
        if parent == parent.parent:
            break
    return None


def _skip_scan_name(name: str) -> bool:
    folded = name.casefold()
    return folded.startswith(".") or folded in {item.casefold() for item in SCAN_IGNORE}


def is_remote_path(path: Path) -> bool:
    """Lecteur réseau ou chemin UNC. Le parcours des affaires ne s'y engage pas."""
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
    """Affaires sous le projet : dossiers qui ont les quatre répertoires."""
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


def candidate_cases(
    explicit: Path | None,
    hints: list[Path],
    files: list[Path],
    recent_limit: int = 5,
) -> list[Path]:
    """Affaires possibles pour les raccourcis : ordre de priorité, sans doublon."""
    ordered: list[Path] = []
    known: set[Path] = set()

    def append_case(raw: Path | str | None) -> None:
        if raw is None:
            return
        path = Path(raw)
        case = find_case(path)
        if case is None:
            return
        try:
            key = case.resolve()
        except OSError:
            return
        if key in known:
            return
        known.add(key)
        ordered.append(key)

    if explicit is not None:
        append_case(explicit)
    for item in files:
        append_case(item)
    for item in hints:
        append_case(item)
    env_case = os.environ.get("AGENT_LAB_CASE", "").strip()
    if env_case:
        append_case(env_case)
    for item in recent_cases(recent_limit):
        append_case(item)
    return ordered


def picker_cases(
    active_dir: Path | None,
    other_dirs: list[Path],
    explicit: Path | None,
    files: list[Path],
) -> list[Path]:
    """Liste pour le sélecteur d'ajout : tout le projet de la dernière affaire connue."""
    recent = recent_cases()
    project = find_project(recent[0]) if recent else None
    if project is None and active_dir is not None:
        project = find_project(active_dir)
    if project is not None:
        ordered = order_cases(list_cases(project), recent)
    else:
        ordered = []
    known = {case.resolve() for case in ordered}
    for raw in other_dirs:
        case = find_case(raw)
        if case is None:
            continue
        key = case.resolve()
        if key not in known:
            known.add(key)
            ordered.append(key)
    for case in candidate_cases(explicit, [], files):
        key = case.resolve()
        if key not in known:
            known.add(key)
            ordered.append(key)
    return ordered


def recent_cases(limit: int = 20) -> list[Path]:
    """Affaires vues dans le journal, de la plus récente à la plus ancienne."""
    path = log_file()
    if not path.is_file():
        return []
    seen: list[Path] = []
    known: set[Path] = set()
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    for line in reversed(lines):
        parts = line.split("\t")
        if len(parts) < 5 or not parts[0].endswith("Z") or not parts[1].strip():
            continue
        case = Path(parts[1])
        try:
            key = case.resolve()
        except OSError:
            continue
        if key in known:
            continue
        known.add(key)
        if is_case(key):
            seen.append(key)
        if len(seen) >= limit:
            break
    return seen


def order_cases(cases: list[Path], recent: list[Path]) -> list[Path]:
    """Récentes d'abord, puis le reste par chemin."""
    by_key = {case.resolve(): case for case in cases}
    ordered: list[Path] = []
    taken: set[Path] = set()
    for case in recent:
        try:
            key = case.resolve()
        except OSError:
            continue
        if key in by_key and key not in taken:
            ordered.append(by_key[key])
            taken.add(key)
    for case in cases:
        key = case.resolve()
        if key not in taken:
            ordered.append(case)
            taken.add(key)
    return ordered


def load_last_case(project: Path) -> Path | None:
    path = last_case_file()
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    raw = data.get(str(project.resolve()))
    if not isinstance(raw, str) or not raw:
        return None
    case = Path(raw)
    try:
        case = case.resolve()
    except OSError:
        return None
    if is_case(case):
        return case
    return None


def save_last_case(project: Path, case: Path) -> None:
    path = last_case_file()
    data: dict[str, str] = {}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            loaded = None
        if isinstance(loaded, dict):
            data = {str(key): str(value) for key, value in loaded.items()}
    data[str(project.resolve())] = str(case.resolve())
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def trace(message: str) -> None:
    """Journal détaillé. Une ligne `date | texte`, ignorée par recent_cases."""
    path = log_file()
    lines = (message or "").splitlines() or [""]
    with path.open("a", encoding="utf-8") as handle:
        stamp = _stamp()
        for line in lines:
            handle.write(f"{stamp} | {line}\n")


def progress(message: str) -> None:
    """Affiche une étape dans la console et la recopie dans le journal."""
    print(message, flush=True)
    trace(message)


def append_log(case: Path, filename: str, status: str, code: int) -> None:
    line = f"{_stamp()}\t{case}\t{filename}\t{status}\t{code}\n"
    with log_file().open("a", encoding="utf-8") as handle:
        handle.write(line)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def venv_python() -> Path:
    name = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    candidate = HOME / ".venv" / name
    if candidate.is_file():
        return candidate
    return Path(sys.executable)


def existing_source_sha(case: Path, name: str) -> str | None:
    target = case / "sources" / name
    if not target.is_file():
        return None
    return sha256_file(target)


def copy_source(case: Path, src: Path) -> tuple[str, str | None]:
    """Retourne (statut, nom_fichier) : ok, doublon, refuse."""
    name = src.name
    digest = sha256_file(src)
    prior = existing_source_sha(case, name)
    if prior is not None:
        if prior == digest:
            return "doublon", name
        return "refuse", name
    for path in (case / "sources").rglob("*"):
        if path.is_file() and sha256_file(path) == digest:
            return "doublon", name
    dest = case / "sources" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return "ok", name


def run_extract(case: Path, rel_source: str, runner=None) -> tuple[int, str]:
    """Lance extract.py sur une source. `runner` permet de mocker en test."""
    args = [
        str(venv_python()),
        str(SCRIPTS / "extract.py"),
        "--file",
        rel_source,
        "--in",
        "sources",
        "--out",
        "extracts",
        "--root",
        ".",
    ]
    trace(f"extract {' '.join(args)} (cwd {case})")
    progress(f"Lecture du document : {rel_source}")
    if runner is not None:
        proc = runner(args, cwd=str(case))
        out = (proc.stdout or "") + (proc.stderr or "")
        if out:
            print(out, end="" if out.endswith("\n") else "\n", flush=True)
        trace(f"extract code={int(proc.returncode or 0)}\n{out}")
        return int(proc.returncode or 0), out
    popen_kwargs: dict[str, object] = {
        "cwd": str(case),
        "stdout": subprocess.PIPE,
        "stderr": subprocess.STDOUT,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "bufsize": 1,
    }
    # Pas de seconde console : la sortie est recopiée dans la fenêtre du raccourci.
    if os.name == "nt":
        popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    proc = subprocess.Popen(args, **popen_kwargs)
    chunks: list[str] = []
    if proc.stdout is not None:
        for line in proc.stdout:
            print(line, end="", flush=True)
            chunks.append(line)
    code = int(proc.wait())
    combined = "".join(chunks)
    trace(f"extract code={code}\n{combined}")
    if code == 0:
        progress("Lecture terminée.")
    else:
        progress(f"Lecture interrompue (erreur {code}).")
    return code, combined


def _output_marks_failed_extract(tail: str) -> bool:
    """Vrai quand extract.py sort 0 mais n'a pas de texte (lourd, illisible)."""
    lowered = tail.lower()
    return "lourds" in lowered or "heavy" in lowered or "illisible" in lowered


def _useful_extract_warning(tail: str) -> str:
    kept: list[str] = []
    for line in tail.splitlines():
        low = line.lower()
        if any(token in low for token in ("mupdf", "lourds", "heavy", "illisible", "interrompue")):
            text = line.strip()
            if text and text not in kept:
                kept.append(text)
    return "\n".join(kept[-12:])


def _extract_has_text(extract: Path) -> bool:
    try:
        return extract.is_file() and extract.stat().st_size > 0
    except OSError:
        return False


def mirror_state(case: Path, source: str) -> str:
    """A EXTRAIRE, DEJA EXTRAIT, ou PERIME si le sha256 du meta ne matche plus."""
    md_path = case / "extracts" / f"{source}.md"
    meta_path = case / "extracts" / f"{source}.meta.json"
    if not md_path.is_file() or not meta_path.is_file():
        return "A EXTRAIRE"
    origin = case / "sources" / source
    try:
        payload = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "DEJA EXTRAIT"
    recorded = payload.get("sha256") if isinstance(payload, dict) else None
    if not isinstance(recorded, str) or not recorded or not origin.is_file():
        return "DEJA EXTRAIT"
    if sha256_file(origin) != recorded:
        return "PERIME"
    return "DEJA EXTRAIT"


def format_inventory(case: Path, report: dict) -> str:
    """Même lecture que doc_inventory : comptages réels, état de chaque miroir."""
    files = [item for item in report.get("files") or [] if isinstance(item, dict)]
    by_ext: dict[str, int] = {}
    for item in files:
        ext = str(item.get("extension") or "").lstrip(".").lower() or "?"
        by_ext[ext] = by_ext.get(ext, 0) + 1
    kinds = ", ".join(f"{count} {ext}" for ext, count in sorted(by_ext.items()))
    lines = [
        f"Mis à jour à l'ajout d'un fichier ({_stamp()[:10]}).",
        f"{len(files)} fichier(s)" + (f" : {kinds}." if kinds else "."),
        "",
    ]
    states: dict[str, str] = {}
    for item in files:
        source = str(item.get("source") or "")
        states[source] = mirror_state(case, source) if source else "A EXTRAIRE"
        units = item.get("units")
        unit_name = str(item.get("unit_name") or "")
        unit = f"{units} {unit_name}" if units else "-"
        flags: list[str] = []
        if item.get("needs_ocr"):
            flags.append("NEEDS_OCR")
        if item.get("heavy"):
            flags.append("LOURD")
        if not item.get("supported", True):
            flags.append("NON PRIS EN CHARGE")
        suffix = f"  [{' '.join(flags)}]" if flags else ""
        note = f"  ({item['note']})" if item.get("note") else ""
        lines.append(
            f"- {source}  {item.get('extension') or ''}  "
            f"{int(item.get('bytes') or 0) // 1024} Ko  {unit}  "
            f"[{states[source]}]{note}{suffix}"
        )
    totals = report.get("totals") if isinstance(report.get("totals"), dict) else {}
    total_text = ", ".join(f"{value} {key}" for key, value in sorted(totals.items()))
    lines += ["", f"Totaux : {total_text or 'aucune unité comptée'}"]
    needs_ocr = [name for name in report.get("needs_ocr") or [] if isinstance(name, str)]
    unsupported = [name for name in report.get("unsupported") or [] if isinstance(name, str)]
    heavy = [name for name in report.get("heavy") or [] if isinstance(name, str)]
    if needs_ocr:
        lines.append("Sans texte natif : " + ", ".join(needs_ocr))
    if unsupported:
        lines.append("Non pris en charge : " + ", ".join(unsupported))
    pending = [
        name
        for name, state in states.items()
        if state == "A EXTRAIRE" and name not in set(heavy)
    ]
    stale = [name for name, state in states.items() if state == "PERIME"]
    lines.append("Ces comptages sont réels, pas estimés.")
    if heavy:
        lines.append("LOURD, sonde interrompue : " + ", ".join(heavy) + ".")
    if stale:
        lines.append("PERIME, octets changés : " + ", ".join(stale) + ".")
    if pending:
        lines.append("A extraire : " + ", ".join(pending) + ".")
    return "\n".join(lines)


def splice_markdown_section(text: str, heading: str, body: str) -> str:
    """Remplace le corps d'un titre `##`, ou l'insère après Question."""
    newline = "\r\n" if "\r\n" in text else "\n"
    block = heading + newline + body.replace("\r\n", "\n").replace("\n", newline).rstrip() + newline + newline
    lines = text.splitlines(keepends=True)

    def stripped(line: str) -> str:
        return line.strip()

    start = next((index for index, line in enumerate(lines) if stripped(line) == heading), None)
    if start is None:
        insert_at = len(lines)
        for index, line in enumerate(lines):
            title = stripped(line)
            if title.startswith("## ") and not title.startswith("### ") and title != "## Question":
                insert_at = index
                break
        return "".join(lines[:insert_at]) + block + "".join(lines[insert_at:])
    end = len(lines)
    for index in range(start + 1, len(lines)):
        title = stripped(lines[index])
        if title.startswith("## ") and not title.startswith("### "):
            end = index
            break
    return "".join(lines[:start]) + block + "".join(lines[end:])


def write_notes_inventory(case: Path, body: str) -> None:
    notes = case / "NOTES.md"
    if notes.is_file():
        current = notes.read_text(encoding="utf-8")
        notes.write_text(
            splice_markdown_section(current, "## Inventaire", body),
            encoding="utf-8",
        )
        return
    notes.write_text(
        f"# NOTES — {case.name}\n\n## Question\n\n## Inventaire\n{body.rstrip()}\n\n## Décisions\n",
        encoding="utf-8",
    )


def refresh_case_inventory(case: Path) -> tuple[str, bool]:
    """Inventaire réel de sources/, puis réécriture de la section Inventaire."""
    args = [
        str(venv_python()),
        str(SCRIPTS / "extract.py"),
        "--inventory-only",
        "--in",
        "sources",
        "--root",
        ".",
        "--json-report",
        "-",
    ]
    trace(f"inventory {' '.join(args)} (cwd {case})")
    progress("Inventaire des sources…")
    run_kwargs: dict[str, object] = {
        "cwd": str(case),
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": 3600,
        "env": {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
    }
    if os.name == "nt":
        run_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        proc = subprocess.run(args, **run_kwargs)
    except (OSError, subprocess.TimeoutExpired) as exc:
        trace(f"inventory exception {exc}")
        return f"Inventaire non mis à jour : {exc}", False
    stdout = proc.stdout or ""
    stderr = proc.stderr or ""
    trace(f"inventory code={int(proc.returncode or 0)}\n{stderr}")
    if proc.returncode != 0 or not stdout.strip():
        detail = (stderr or stdout).strip()[-2000:]
        return (
            "Inventaire non mis à jour. La section Inventaire de NOTES.md "
            f"n'a pas été réécrite (code {proc.returncode}).\n{detail}".rstrip(),
            False,
        )
    try:
        report = json.loads(stdout)
    except json.JSONDecodeError:
        return "Inventaire non mis à jour : rapport illisible.", False
    if not isinstance(report, dict):
        return "Inventaire non mis à jour : rapport illisible.", False
    body = format_inventory(case, report)
    write_notes_inventory(case, body)
    progress("Section Inventaire de NOTES.md mise à jour.")
    return body, True


def add(
    files: list[Path],
    case: Path | None = None,
    runner=None,
    refresh_inventory: bool | None = None,
) -> tuple[int, str]:
    """Copie des fichiers dans sources/ puis extraction. Ne déplace jamais l'original.

    Après une copie neuve, réécrit la section Inventaire de NOTES.md.
    `refresh_inventory` absent : oui en usage réel, non quand `runner` est injecté.
    """
    if not files:
        return 2, "aucun fichier"
    anchor = case or find_case(files[0])
    if anchor is None:
        return 3, "aucune affaire trouvée (sources/, extracts/, output/, analysis/)"
    trace(f"ajout affaire={anchor} fichiers={len(files)}")
    lines: list[str] = [
        "Affaire\n"
        f"{anchor}\n"
        "Le fichier d'origine n'est pas déplacé. On en met une copie dans cette affaire."
    ]
    exit_code = 0
    copied_new = False
    if refresh_inventory is None:
        refresh_inventory = runner is None
    for raw in files:
        src = Path(raw).resolve()
        if not src.is_file():
            trace(f"absent {src}")
            lines.append(f"{src.name}\nFichier introuvable : {src}")
            append_log(anchor, src.name, "absent", 4)
            exit_code = max(exit_code, 4)
            continue
        progress(f"Copie de {src.name}…")
        status, name = copy_source(anchor, src)
        trace(f"copie {src} -> {status} ({name})")
        copied = anchor / "sources" / name
        extract = anchor / "extracts" / f"{name}.md"
        if status == "refuse":
            lines.append(
                f"{name}\n"
                "refuse : un fichier de ce nom est déjà dans sources/, "
                "mais son contenu est différent. La copie a été refusée "
                "pour ne pas écraser celui de l'affaire."
            )
            progress("Refusé : un fichier du même nom a déjà un autre contenu.")
            append_log(anchor, name, "refuse", 5)
            exit_code = max(exit_code, 5)
            continue
        if status == "doublon":
            lines.append(
                f"{name}\n"
                "doublon : ce contenu est déjà dans sources/. "
                "Rien n'a été recopié, et l'extraction n'a pas été relancée."
            )
            progress("Déjà présent : pas de nouvelle copie, pas de nouvelle lecture.")
            append_log(anchor, name, "doublon", 0)
            continue
        copied_new = True
        rel = f"sources/{name}"
        code, tail = run_extract(anchor, rel, runner=runner)
        append_log(anchor, name, "extrait", code)
        produced = (
            code == 0
            and _extract_has_text(extract)
            and not _output_marks_failed_extract(tail)
        )
        if produced:
            lines.append(
                f"{name}\n"
                f"Copie : {copied}\n"
                "Extraction réussie. Le texte que l'assistant peut citer est ici :\n"
                f"{extract}"
            )
        elif code == 0:
            lines.append(
                f"{name}\n"
                f"Copie : {copied}\n"
                "L'extraction n'a pas produit de texte."
            )
            warning = _useful_extract_warning(tail)
            if warning:
                lines.append(warning)
            elif tail.strip():
                lines.append("Sortie du programme :\n" + tail.strip()[-2000:])
            exit_code = max(exit_code, 1)
        else:
            lines.append(
                f"{name}\n"
                f"Copie : {copied}\n"
                "Extraction échouée. Le programme qui lit le document s'est arrêté "
                f"en erreur (code {code}). L'extraction n'a pas produit de texte."
            )
            if tail.strip():
                lines.append("Sortie du programme :\n" + tail.strip()[-6000:])
            exit_code = max(exit_code, code)
    if copied_new and refresh_inventory:
        summary, ok = refresh_case_inventory(anchor)
        lines.append("Inventaire\n" + summary)
        if not ok:
            exit_code = max(exit_code, 1)
    lines.append(
        "Journal\n"
        "Le détail de chaque étape (affaire choisie, copie, commande, "
        f"sortie du programme) est dans {log_file()}."
    )
    return exit_code, "\n\n".join(lines)


if __name__ == "__main__":
    paths = [Path(p) for p in sys.argv[1:]]
    code, message = add(paths)
    print(message)
    raise SystemExit(code)
