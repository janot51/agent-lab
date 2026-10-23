#!/usr/bin/env python3
"""Point d'entrée « Envoyer vers » : ajoute des fichiers à l'affaire ouverte."""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agentlab_cli import (  # noqa: E402
    add,
    find_case,
    find_project,
    list_cases,
    load_last_case,
    log_file,
    order_cases,
    progress,
    recent_cases,
    save_last_case,
    trace,
)

HOME = Path(__file__).resolve().parent.parent

def expand_inputs(argv: list[str]) -> list[Path]:
    files: list[Path] = []
    for arg in argv:
        path = Path(arg)
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.is_file():
                    files.append(child)
        elif path.is_file():
            files.append(path)
    return files


def _pause(prompt: str) -> str | None:
    if os.environ.get("AGENTLAB_NO_PAUSE") == "1":
        return ""
    try:
        return input(prompt)
    except EOFError:
        return None


def show_report(message: str, title: str = "agent-lab") -> None:
    """Résumé dans la même console. Entrée ferme la fenêtre."""
    trace(f"résumé {title}\n{message}")
    print(flush=True)
    print(title, flush=True)
    print(message, flush=True)
    _pause("\nEntrée pour fermer. ")


def notify_windows(message: str, title: str = "agent-lab") -> None:
    show_report(message, title)


def case_label(case: Path, project: Path) -> str:
    try:
        return str(case.resolve().relative_to(project.resolve()))
    except ValueError:
        return str(case)


def visible_cases(ordered: list[Path], project: Path, query: str) -> list[Path]:
    text = query.casefold().strip()
    if not text:
        return list(ordered)
    return [case for case in ordered if text in case_label(case, project).casefold()]


def pick_case(ordered: list[Path], project: Path, preselect: Path | None) -> Path | None:
    """Choix numéroté dans la console. `q` ou une fin de fichier annule."""
    shown = list(ordered)
    while True:
        print(flush=True)
        print(f"Ajouter dans quelle affaire ?  {project}", flush=True)
        default_number: int | None = None
        if preselect is not None:
            wanted = preselect.resolve()
            for index, case in enumerate(shown, start=1):
                if case.resolve() == wanted:
                    default_number = index
                    break
        for index, case in enumerate(shown, start=1):
            mark = "  ← dernier choix" if index == default_number else ""
            print(f"  {index}. {case_label(case, project)}{mark}", flush=True)
        if not shown:
            print("  (aucune affaire pour ce filtre)", flush=True)
        hint = f" [{default_number}]" if default_number else ""
        answer = _pause(f"Numéro{hint}, mot pour filtrer, ou q pour annuler : ")
        if answer is None:
            return None
        text = answer.strip()
        if text == "":
            if default_number is not None:
                return shown[default_number - 1]
            print("Indique un numéro ou un mot.", flush=True)
            continue
        if text.casefold() in {"q", "quit", "annuler"}:
            return None
        if text.isdigit():
            number = int(text)
            if 1 <= number <= len(shown):
                return shown[number - 1]
            print("Ce numéro n'est pas dans la liste.", flush=True)
            continue
        shown = visible_cases(ordered, project, text)
        if not shown:
            print(f"Rien ne contient « {text} ».", flush=True)
            shown = list(ordered)


def fail(message: str, code: int) -> int:
    text = f"{message}\n\nJournal\n{log_file()}"
    notify_windows(text, title="agent-lab — ajout")
    return code


def resolve_case(anchor: Path, picker=pick_case) -> tuple[Path | None, int, str]:
    """Affaire parente, sinon choix parmi les affaires du projet `.agent-lab`."""
    progress(f"Recherche de l'affaire pour {anchor}")
    case = find_case(anchor)
    if case is not None:
        progress(f"Affaire trouvée : {case}")
        return case, 0, ""
    project = find_project(anchor)
    if project is None:
        recent = recent_cases()
        if not recent:
            progress("Aucun projet agent-lab au-dessus de ce fichier.")
            return None, 3, (
                "Aucune affaire trouvée. Ce dossier n'est pas dans un projet "
                "agent-lab (.agent-lab)."
            )
        label_root = find_project(recent[0]) or recent[0].parent
        chosen = picker(recent, label_root, recent[0])
        if chosen is None:
            progress("Ajout annulé.")
            return None, 3, "Ajout annulé."
        progress(f"Affaire choisie : {chosen}")
        projet = find_project(chosen)
        if projet is not None:
            save_last_case(projet, chosen)
        return chosen, 0, ""
    progress(f"Projet : {project}")
    progress("Parcours des dossiers pour lister les affaires…")
    cases = list_cases(project)
    progress(f"{len(cases)} affaire(s) trouvée(s).")
    if not cases:
        return None, 3, (
            f"Aucune affaire dans {project.name}. Une affaire contient "
            "sources/, extracts/, output/ et analysis/."
        )
    ordered = order_cases(cases, recent_cases())
    last = load_last_case(project)
    trace(f"dernier choix {last}")
    progress("Choisissez l'affaire dans la liste ci-dessous.")
    chosen = picker(ordered, project, last)
    if chosen is None:
        progress("Ajout annulé.")
        return None, 3, "Ajout annulé."
    progress(f"Affaire choisie : {chosen}")
    save_last_case(project, chosen)
    return chosen, 0, ""


def main(argv: list[str] | None = None, picker=pick_case) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    progress("agent-lab — ajout en cours")
    trace("session " + " ".join(args))
    try:
        files = expand_inputs(args)
        progress(f"{len(files)} fichier(s) reçu(s).")
        for path in files:
            progress(f"  {path}")
        if not files:
            return fail("Aucun fichier à ajouter.", 2)
        case, code, message = resolve_case(files[0], picker=picker)
        if case is None:
            return fail(message, code)
        code, message = add(files, case=case)
        progress("Terminé.")
        title = "agent-lab — ajout" if code == 0 else "agent-lab — erreur"
        notify_windows(message, title=title)
        return code
    except Exception:
        detail = traceback.format_exc()
        trace(detail)
        fail(f"Erreur inattendue\n\n{detail}", 1)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
