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
    """Tout le classeur est non bloquant, y compris un module ou un NOTES.md cassé."""
    try:
        from scripts.personal_memory import advisor as adv
    except Exception:
        print("Avis indisponible")
        return
    try:
        if not adv.advisor_enabled():
            return
        print(
            "Classeur actif : si la clé et l'URL sont acceptées, "
            "l'extrait de NOTES.md part avec les phrases à classer."
        )
        ctx = adv.load_affair_context()
        clause = adv.notes_send_clause(ctx)
        print(f"Classeur : modèle {adv._model()} ; {clause}.")
        second = adv._model_2()
        if second:
            print(f"Classeur : second modèle {second} ; {clause}.")
        for line in adv.advise_operations(operations, ctx):
            print(line)
    except Exception:
        print("Avis indisponible")


def _require_tty() -> bool:
    """Vrai seulement si stdin est un terminal. Les tests remplacent cette fonction."""
    if sys.stdin.isatty():
        return True
    print("Refusé : stdin n'est pas un terminal.", file=sys.stderr)
    return False


def _blocked_typed_phrase(phrase: str) -> str | None:
    """Refuse la phrase telle quelle. Ne retire pas le motif."""
    import re
    import unicodedata

    from scripts.personal_memory.advisor import (
        _ANSI,
        _DIGEST,
        _OSC,
        _SPLIT_HEX,
        _fold_for_compare,
    )

    for ch in phrase:
        if ch == " ":
            continue
        if unicodedata.category(ch) in {"Cc", "Cf"}:
            return "caractère de contrôle"
    if _ANSI.search(phrase) or _OSC.search(phrase):
        return "séquence de terminal"
    folded = _fold_for_compare(phrase)
    if re.search(r"CONFIRMER", folded, re.IGNORECASE):
        return "mot de confirmation"
    if _DIGEST.search(phrase) or _DIGEST.search(folded):
        return "empreinte"
    for blob in (phrase, folded):
        for match in _SPLIT_HEX.finditer(blob):
            digits = re.sub(r"\s+", "", match.group(0))
            if len(digits) >= 8:
                return "empreinte"
    return None


def _confirm_prompt(digest: str) -> bool:
    short = digest[:8]
    print(f"Empreinte : {digest}")
    print(f"Tapez CONFIRMER {short} pour approuver (refuser : autre chose)")
    line = sys.stdin.readline().strip()
    return line == f"CONFIRMER {short}"


def _declare_main(argv: list[str]) -> int:
    """Saisie clavier d'une préférence. Seul chemin qui pose trusted_human."""
    from scripts.personal_memory.errors import CodedMemoryError
    from scripts.personal_memory.ids import entry_id_for_candidate
    from scripts.personal_memory.store import utc_now

    parser = argparse.ArgumentParser(
        prog="personal_memory_control.py declare",
        description="Déclarer une préférence tapée au clavier",
    )
    parser.add_argument("profile_root", type=Path)
    args = parser.parse_args(argv)
    if not _require_tty():
        return 1
    print("Phrase à déclarer (une ligne) :")
    raw = sys.stdin.readline()
    if raw == "":
        print("Déclaration interrompue.", file=sys.stderr)
        return 1
    if raw.endswith("\n"):
        raw = raw[:-1]
    if raw.endswith("\r"):
        raw = raw[:-1]
    blocked = _blocked_typed_phrase(raw)
    if blocked:
        print(f"Déclaration refusée : {blocked}.", file=sys.stderr)
        return 1
    phrase = " ".join(raw.split())
    if not phrase:
        print("Déclaration refusée : phrase vide.", file=sys.stderr)
        return 1
    profile = PersonalMemoryProfile(args.profile_root)
    profile.activate()
    now = utc_now()
    entry = {
        "id": entry_id_for_candidate("preference", phrase),
        "kind": "preference",
        "origin": {"mode": "declared", "actor": "user", "event_ref": "declare-humain"},
        "statement": phrase,
        "epistemic": {"state": "hypothesis", "reason": "déclarée au contrôleur"},
        "created_at": now,
        "updated_at": now,
        "domain": "déclaration",
        "uncertainty": "low",
    }
    try:
        profile._propose_declared(entry, source_sentence=phrase)
    except CodedMemoryError as exc:
        print(f"ECHEC : {exc}")
        return 1
    rid = profile.create_review_from_candidates(origin_channel="declare")
    applied = False
    try:
        snap = ReviewStore(args.profile_root).resolve(rid)
        print(f"Déclaration : {phrase}")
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
        ReviewStore(args.profile_root).mark_human_confirmed(
            snap.review_id, f"CONFIRMER {snap.digest[:8]}"
        )
        profile.apply_review_replace(snap.review_id)
        applied = True
        print("Préférence enregistrée.")
        return 0
    except (KeyboardInterrupt, EOFError):
        print("Déclaration interrompue.", file=sys.stderr)
        return 1
    finally:
        if not applied:
            ReviewStore(args.profile_root).delete(rid)


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "declare":
        return _declare_main(sys.argv[2:])
    parser = argparse.ArgumentParser(description="Contrôleur revue mémoire personnelle")
    parser.add_argument("profile_root", type=Path, help="Racine profil mémoire")
    parser.add_argument("review_id", help="Identifiant snapshot")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Après confirmation, appliquer au profil",
    )
    args = parser.parse_args()
    if args.apply and not _require_tty():
        return 1
    profile = PersonalMemoryProfile(args.profile_root)
    profile.activate()
    store = ReviewStore(args.profile_root)
    snap = store.resolve(args.review_id)
    if args.apply and snap.origin_channel == "declare":
        print(
            "Revue issue de declare : elle ne s'applique que dans cette même commande.",
            file=sys.stderr,
        )
        return 1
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
