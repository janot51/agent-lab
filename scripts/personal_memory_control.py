#!/usr/bin/env python3
"""Contrôleur humain local M1 : affiche le snapshot exact et exige confirmation liée au digest."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_HOME = Path(__file__).resolve().parent.parent
if str(_HOME) not in sys.path:
    sys.path.insert(0, str(_HOME))

from scripts.personal_memory.engine import PersonalMemoryProfile  # noqa: E402
from scripts.personal_memory.guard import warnings_for_operations  # noqa: E402
from scripts.personal_memory.review import ReviewError, ReviewStore  # noqa: E402


def _print_advisor(operations: list) -> None:
    """Tout le classeur est non bloquant, y compris la lecture de NOTES.md."""
    from scripts.personal_memory.advisor import (
        _model,
        _model_2,
        advisor_enabled,
        advise_operations,
        load_affair_context,
    )

    if not advisor_enabled():
        return
    print(
        "Classeur actif : l'extrait de NOTES.md de l'affaire, s'il est lisible, "
        "est envoyé à Albert avec les phrases à classer."
    )
    try:
        ctx = load_affair_context()
    except Exception:
        print("Avis du modèle : PROFILE_ADVICE_INDISPONIBLE: classeur indisponible")
        return
    sent = "oui" if ctx.get("notes_included") else "non"
    print(f"Classeur : modèle {_model()} ; extrait NOTES envoyé à Albert : {sent}.")
    second = _model_2()
    if second:
        print(
            f"Classeur : second modèle {second} ; extrait NOTES envoyé à Albert : {sent}."
        )
    try:
        lines = advise_operations(operations, ctx)
    except Exception:
        print("Avis du modèle : PROFILE_ADVICE_INDISPONIBLE: classeur indisponible")
        return
    for line in lines:
        print(line)


def _confirm_prompt(digest: str) -> bool:
    short = digest[:8]
    print(f"Empreinte : {digest}")
    print(f"Tapez CONFIRMER {short} pour approuver (refuser : autre chose)")
    line = sys.stdin.readline().strip()
    return line == f"CONFIRMER {short}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Contrôleur revue mémoire personnelle")
    parser.add_argument("profile_root", type=Path, help="Racine profil mémoire")
    parser.add_argument("review_id", help="Identifiant snapshot")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Après confirmation, appliquer au profil",
    )
    args = parser.parse_args()
    profile = PersonalMemoryProfile(args.profile_root)
    profile.activate()
    store = ReviewStore(args.profile_root)
    snap = store.resolve(args.review_id)
    print(f"Revue {snap.review_id}")
    for op in snap.operations:
        if op.get("op") == "delete" and op.get("statement"):
            print(
                f"Oubli cible : [{op.get('id')}] ({op.get('kind', '?')}) — {op['statement']}"
            )
    print(json.dumps(snap.operations, ensure_ascii=False, indent=2))
    warns = warnings_for_operations(snap.operations)
    if warns:
        print("Avertissements déterministes (relire avant CONFIRMER) :")
        for line in warns:
            print(f"  - {line}")
    _print_advisor(snap.operations)
    print(f"Profil attendu revision {snap.expected_revision} digest {snap.digest}")
    if not _confirm_prompt(snap.digest):
        print("Revue refusée.")
        return 2
    store.mark_human_confirmed(snap.review_id, f"CONFIRMER {snap.digest[:8]}")
    print("Revue confirmée.")
    if args.apply:
        profile.apply_review_replace(snap.review_id)
        print("Profil mis à jour.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ReviewError, Exception) as exc:
        print(f"ECHEC : {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
