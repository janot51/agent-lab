#!/usr/bin/env python3
"""Façade mince : repérer une affaire, copier des sources, journaliser."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HOME = Path(os.environ.get("AGENT_LAB_HOME") or Path(__file__).resolve().parent.parent)
SCRIPTS = HOME / "scripts"

CASE_DIRS = ("sources", "extracts", "output", "analysis")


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
        if all((parent / name).is_dir() for name in CASE_DIRS):
            return parent
        if parent == parent.parent:
            break
    return None


def log_file() -> Path:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    path = Path(local) / "agent-lab" / "logs" / "agentlab.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def append_log(case: Path, filename: str, status: str, code: int) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"{stamp}\t{case}\t{filename}\t{status}\t{code}\n"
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
    if runner is not None:
        proc = runner(args, cwd=str(case))
        out = (proc.stdout or "") + (proc.stderr or "")
        return int(proc.returncode or 0), out[-2000:]
    proc = subprocess.run(
        args,
        cwd=str(case),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    combined = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode, combined[-2000:]


def add(
    files: list[Path],
    case: Path | None = None,
    runner=None,
) -> tuple[int, str]:
    """Copie des fichiers dans sources/ puis extraction. Ne déplace jamais l'original."""
    if not files:
        return 2, "aucun fichier"
    anchor = case or find_case(files[0])
    if anchor is None:
        return 3, "aucune affaire trouvée (sources/, extracts/, output/, analysis/)"
    lines: list[str] = []
    exit_code = 0
    for raw in files:
        src = Path(raw).resolve()
        if not src.is_file():
            lines.append(f"{src.name}\tabsent")
            append_log(anchor, src.name, "absent", 4)
            exit_code = max(exit_code, 4)
            continue
        status, name = copy_source(anchor, src)
        if status == "refuse":
            lines.append(f"{name}\trefuse (même nom, contenu différent)")
            append_log(anchor, name, "refuse", 5)
            exit_code = max(exit_code, 5)
            continue
        if status == "doublon":
            lines.append(f"{name}\tdoublon")
            append_log(anchor, name, "doublon", 0)
            continue
        rel = f"sources/{name}"
        code, tail = run_extract(anchor, rel, runner=runner)
        lines.append(f"{name}\textrait\t{code}")
        append_log(anchor, name, "extrait", code)
        if tail.strip():
            lines.append(tail.strip())
        if code != 0:
            exit_code = max(exit_code, code)
    return exit_code, "\n".join(lines)


if __name__ == "__main__":
    paths = [Path(p) for p in sys.argv[1:]]
    code, message = add(paths)
    print(message)
    raise SystemExit(code)
