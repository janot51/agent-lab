#!/usr/bin/env python3
"""Assistant Python des raccourcis AutoHotkey (add, cite, chat)."""
from __future__ import annotations

import argparse
import os
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agentlab_add import (  # noqa: E402
    _pause,
    expand_inputs,
    notify_windows,
    pick_case,
    show_report,
)
from agentlab_cli import (  # noqa: E402
    _ensure_scripts_path,
    add,
    append_log,
    candidate_cases,
    find_case,
    find_project,
    picker_cases,
    progress,
    recent_cases,
    state_dir,
)

SEP = "<<<ITEMS>>>"
ACTIVE_MARK = "<<<ACTIVE_DIR>>>"
OTHER_MARK = "<<<OTHER_DIRS>>>"
MAX_FILES = 200
MAX_TEXT = 4096


@dataclass
class Handoff:
    active_dir: Path | None
    other_dirs: list[Path]
    items_text: str

    def hint_paths(self) -> list[Path]:
        hints: list[Path] = []
        if self.active_dir is not None:
            hints.append(self.active_dir)
        hints.extend(self.other_dirs)
        return hints


def handoff_dir() -> Path:
    path = state_dir() / "ahk"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _take_until_marker(text: str, marker: str) -> tuple[str, str]:
    if marker not in text:
        return text, ""
    block, rest = text.split(marker, 1)
    return block, rest


def read_handoff(path: Path, keep: bool = False) -> Handoff:
    resolved = path.resolve()
    root = handoff_dir().resolve()
    if resolved.parent != root:
        raise ValueError("fichier d'échange hors du dossier prévu")
    text = resolved.read_text(encoding="utf-8-sig")
    active_dir: Path | None = None
    other_dirs: list[Path] = []
    items_text = ""
    if ACTIVE_MARK in text:
        _, after = text.split(ACTIVE_MARK, 1)
        after = after.lstrip("\n")
        active_block, after = _take_until_marker(after, OTHER_MARK)
        active_line = active_block.strip().splitlines()[0] if active_block.strip() else ""
        if active_line:
            active_dir = Path(active_line)
        other_block, after = _take_until_marker(after, SEP)
        other_dirs = [Path(line) for line in other_block.splitlines() if line.strip()]
        items_text = after.lstrip("\n")
    elif SEP in text:
        head, tail = text.split(SEP, 1)
        lines = [line for line in head.splitlines() if line.strip()]
        if lines:
            active_dir = Path(lines[0])
            other_dirs = [Path(line) for line in lines[1:]]
        items_text = tail.lstrip("\n")
    else:
        items_text = text
    if not keep:
        resolved.unlink(missing_ok=True)
    return Handoff(active_dir, other_dirs, items_text)


def show_box(message: str, title: str = "agent-lab") -> None:
    if os.name != "nt":
        print(f"{title}\n{message}", file=sys.stderr, flush=True)
        return
    import ctypes

    ctypes.windll.user32.MessageBoxW(0, message, title, 0)


def _resolve_add_case(
    explicit: Path | None,
    active_dir: Path | None,
    other_dirs: list[Path],
    files: list[Path],
) -> tuple[Path | None, str | None]:
    if explicit is not None:
        found = find_case(explicit)
        if found is not None:
            return found, None
    for item in files:
        found = find_case(item)
        if found is not None:
            return found, None
    if active_dir is not None:
        found = find_case(active_dir)
        if found is not None:
            return found, None
    ordered = picker_cases(active_dir, other_dirs, explicit, files)
    if not ordered:
        return None, "missing"
    preselect = ordered[0]
    label_root = find_project(preselect) or preselect.parent
    chosen = pick_case(ordered, label_root, preselect)
    if chosen is None:
        return None, "cancel"
    return chosen, None


def do_add(
    handoff: Handoff,
    explicit: Path | None = None,
    runner=None,
) -> tuple[int, str]:
    paths = [Path(line) for line in handoff.items_text.splitlines() if line.strip()]
    files = expand_inputs([str(p) for p in paths])
    if len(files) > MAX_FILES:
        return (
            6,
            f"Trop de fichiers sélectionnés ({len(files)} > {MAX_FILES}).",
        )
    case, reason = _resolve_add_case(
        explicit,
        handoff.active_dir,
        handoff.other_dirs,
        files,
    )
    if case is None:
        if reason == "cancel":
            return 3, "Ajout annulé."
        return 3, "Ouvre l'Explorateur sur une affaire, ou utilise Envoyer vers."
    code, message = add(files, case=case, runner=runner)
    append_log(case, "ahk:add", "ok" if code == 0 else "erreur", code)
    return code, message


def do_cite(
    handoff: Handoff,
    explicit: Path | None = None,
    popen=None,
) -> tuple[int, str]:
    _ensure_scripts_path()
    import open_source as osrc  # noqa: E402

    cite = handoff.items_text.strip()[:MAX_TEXT]
    path, page = osrc.parse_cite(cite)
    if path is None or page is None:
        return 2, "citation non reconnue"
    if page < 1:
        return 2, "numéro de page invalide"
    cases = candidate_cases(explicit, handoff.hint_paths(), [])
    if not cases:
        return 3, "Ouvre l'Explorateur sur une affaire, ou utilise Envoyer vers."
    last_code = 3
    last_message = "citation introuvable dans les affaires proposées"
    for case in cases:
        code, message = osrc.open_citation(case, cite, popen=popen)
        last_code, last_message = code, message
        if code == 0:
            pdf_name = Path(path).name.replace(".md", "")
            append_log(case, "ahk:cite", "ok", 0)
            return 0, f"{case.name} — {pdf_name}"
    return last_code, last_message


def _chat_error_in_console() -> bool:
    return os.name == "nt"


def _chat_wait_for_enter() -> None:
    """Pause console sans répéter stderr (codes 3/4/5 déjà écrits par agentlab_chat)."""
    if not _chat_error_in_console():
        return
    print(flush=True)
    print("agent-lab — chat", flush=True)
    _pause("\nEntrée pour fermer. ")


def _resolve_chat_case(
    explicit: Path | None,
    active_dir: Path | None,
    other_dirs: list[Path],
) -> tuple[Path | None, str | None]:
    """Comme l'ajout C4 : --case, fenêtre active, journal ; pas other_dirs en silencieux."""
    if explicit is not None:
        found = find_case(explicit)
        if found is not None:
            return found, None
    if active_dir is not None:
        found = find_case(active_dir)
        if found is not None:
            return found, None
    recent = recent_cases(5)
    if len(recent) == 1:
        return recent[0], None
    if len(recent) > 1:
        ordered = picker_cases(active_dir, other_dirs, explicit, [])
        if not ordered:
            return recent[0], None
        preselect = recent[0]
        label_root = find_project(preselect) or preselect.parent
        chosen = pick_case(ordered, label_root, preselect)
        if chosen is None:
            return None, "cancel"
        return chosen, None
    ordered = picker_cases(active_dir, other_dirs, explicit, [])
    if not ordered:
        return None, "missing"
    preselect = ordered[0]
    label_root = find_project(preselect) or preselect.parent
    chosen = pick_case(ordered, label_root, preselect)
    if chosen is None:
        return None, "cancel"
    return chosen, None


def do_chat(handoff: Handoff, explicit: Path | None = None) -> int:
    case, reason = _resolve_chat_case(
        explicit,
        handoff.active_dir,
        handoff.other_dirs,
    )
    if case is None:
        if reason == "cancel":
            show_report("Chat annulé.", "agent-lab — chat")
            return 3
        show_report(
            "Ouvre l'Explorateur sur une affaire, ou utilise Envoyer vers.",
            "agent-lab — chat",
        )
        return 3
    from agentlab_chat import main as chat_main  # noqa: E402

    append_log(case, "ahk:chat", "lance", 0)
    code = chat_main([str(case)])
    if code == 0:
        return 0
    if code in (3, 4, 5):
        _chat_wait_for_enter()
        return code
    if _chat_error_in_console():
        show_report(
            f"Kilo s'est terminé avec le code {code}.",
            "agent-lab — chat",
        )
    return code


def _run_action(action: str, handoff: Handoff, explicit: Path | None) -> int:
    if action == "add":
        code, message = do_add(handoff, explicit=explicit)
        title = "agent-lab — ajout" if code == 0 else "agent-lab — erreur"
        notify_windows(message, title=title)
        return code
    if action == "cite":
        code, message = do_cite(handoff, explicit=explicit)
        if code != 0:
            show_box(message, title="agent-lab — citation")
        return code
    if action == "chat":
        return do_chat(handoff, explicit=explicit)
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentlab_ahk.py")
    parser.add_argument("action", choices=("add", "cite", "chat"))
    parser.add_argument("--from-file", required=True, dest="from_file")
    parser.add_argument("--case", default="", help="affaire explicite")
    args = parser.parse_args(argv)
    handoff_path = Path(args.from_file)
    explicit = Path(args.case) if args.case.strip() else None
    try:
        handoff = read_handoff(handoff_path)
    except (OSError, ValueError) as exc:
        message = f"Échange invalide : {exc}"
        if args.action == "cite":
            show_box(message, title="agent-lab — erreur")
        else:
            notify_windows(message, title="agent-lab — erreur")
        return 7
    try:
        return _run_action(args.action, handoff, explicit)
    except Exception:
        detail = traceback.format_exc()
        progress(detail)
        if args.action == "cite":
            show_box(f"Erreur inattendue\n\n{detail}", title="agent-lab — erreur")
        else:
            notify_windows(f"Erreur inattendue\n\n{detail}", title="agent-lab — erreur")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
