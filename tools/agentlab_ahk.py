#!/usr/bin/env python3
"""Assistant Python des raccourcis AutoHotkey (add, cite, chat)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agentlab_add import (  # noqa: E402
    expand_inputs,
    notify_windows,
    pick_case,
    show_report,
)
from agentlab_chat import main as chat_main  # noqa: E402
from agentlab_cli import (  # noqa: E402
    _ensure_scripts_path,
    add,
    append_log,
    candidate_cases,
    find_case,
    find_project,
    progress,
    state_dir,
)

SEP = "<<<ITEMS>>>"
MAX_FILES = 200
MAX_TEXT = 4096


def handoff_dir() -> Path:
    path = state_dir() / "ahk"
    path.mkdir(parents=True, exist_ok=True)
    return path


def read_handoff(path: Path, keep: bool = False) -> tuple[list[Path], str]:
    resolved = path.resolve()
    root = handoff_dir().resolve()
    if resolved.parent != root:
        raise ValueError("fichier d'échange hors du dossier prévu")
    text = resolved.read_text(encoding="utf-8-sig")
    if SEP in text:
        head, tail = text.split(SEP, 1)
    else:
        head, tail = text, ""
    hints = [Path(line) for line in head.splitlines() if line.strip()]
    body = tail.lstrip("\n")
    if not keep:
        resolved.unlink(missing_ok=True)
    return hints, body


def show_box(message: str, title: str = "agent-lab") -> None:
    if os.name != "nt":
        print(f"{title}\n{message}", file=sys.stderr, flush=True)
        return
    import ctypes

    ctypes.windll.user32.MessageBoxW(0, message, title, 0)


def _resolve_add_case(
    explicit: Path | None,
    hints: list[Path],
    files: list[Path],
) -> Path | None:
    candidates = candidate_cases(explicit, hints, files)
    if not candidates:
        return None
    if explicit is not None:
        found = find_case(explicit)
        if found is not None:
            return found
    for item in files:
        found = find_case(item)
        if found is not None:
            return found
    for item in hints:
        found = find_case(item)
        if found is not None:
            return found
    env_case = os.environ.get("AGENT_LAB_CASE", "").strip()
    if env_case:
        found = find_case(env_case)
        if found is not None:
            return found
    label_root = find_project(candidates[0]) or candidates[0].parent
    return pick_case(candidates, label_root, candidates[0])


def do_add(
    hints: list[Path],
    items_text: str,
    explicit: Path | None = None,
    runner=None,
) -> tuple[int, str]:
    paths = [Path(line) for line in items_text.splitlines() if line.strip()]
    files = expand_inputs([str(p) for p in paths])
    if len(files) > MAX_FILES:
        return (
            6,
            f"Trop de fichiers sélectionnés ({len(files)} > {MAX_FILES}).",
        )
    case = _resolve_add_case(explicit, hints, files)
    if case is None:
        return 3, "Ouvre l'Explorateur sur une affaire, ou utilise Envoyer vers."
    code, message = add(files, case=case, runner=runner)
    append_log(case, "ahk:add", "ok" if code == 0 else "erreur", code)
    return code, message


def do_cite(
    hints: list[Path],
    items_text: str,
    explicit: Path | None = None,
    popen=None,
) -> tuple[int, str]:
    _ensure_scripts_path()
    import open_source as osrc  # noqa: E402

    cite = items_text.strip()[:MAX_TEXT]
    path, page = osrc.parse_cite(cite)
    if path is None or page is None:
        return 2, "citation non reconnue"
    if page < 1:
        return 2, "numéro de page invalide"
    cases = candidate_cases(explicit, hints, [])
    if not cases:
        append_log(Path("(aucune)"), "ahk:cite", "sans affaire", 3)
        return 3, "Ouvre l'Explorateur sur une affaire, ou utilise Envoyer vers."
    last_code = 3
    last_message = "citation introuvable dans les affaires proposées"
    for case in cases:
        code, message = osrc.open_citation(case, cite, popen=popen)
        last_code, last_message = code, message
        append_log(case, "ahk:cite", "ok" if code == 0 else "erreur", code)
        if code == 0:
            pdf_name = Path(path).name.replace(".md", "")
            return 0, f"{case.name} — {pdf_name}"
    return last_code, last_message


def _chat_error_in_console() -> bool:
    return os.name == "nt"


def do_chat(hints: list[Path], explicit: Path | None = None) -> int:
    cases = candidate_cases(explicit, hints, [])
    if not cases:
        append_log(Path("(aucune)"), "ahk:chat", "sans affaire", 3)
        return 3
    case = cases[0]
    append_log(case, "ahk:chat", "lance", 0)
    code = chat_main([str(case)])
    if code != 0 and _chat_error_in_console():
        show_report(f"Le chat n'a pas pu démarrer (code {code}).", "agent-lab — chat")
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentlab_ahk.py")
    parser.add_argument("action", choices=("add", "cite", "chat"))
    parser.add_argument("--from-file", required=True, dest="from_file")
    parser.add_argument("--case", default="", help="affaire explicite")
    args = parser.parse_args(argv)
    handoff_path = Path(args.from_file)
    try:
        hints, items_text = read_handoff(handoff_path)
    except (OSError, ValueError) as exc:
        progress(f"Échange invalide : {exc}")
        return 7
    explicit = Path(args.case) if args.case.strip() else None
    action = args.action
    if action == "add":
        code, message = do_add(hints, items_text, explicit=explicit)
        title = "agent-lab — ajout" if code == 0 else "agent-lab — erreur"
        notify_windows(message, title=title)
        return code
    if action == "cite":
        code, message = do_cite(hints, items_text, explicit=explicit)
        if code != 0:
            show_box(message, title="agent-lab — citation")
        return code
    if action == "chat":
        return do_chat(hints, explicit=explicit)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
