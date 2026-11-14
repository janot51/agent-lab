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


def _review_is_declared(snap) -> bool:
    from scripts.personal_memory.review import snapshot_is_declared

    return snapshot_is_declared(
        {
            "origin_channel": getattr(snap, "origin_channel", ""),
            "operations": snap.operations,
        }
    )


def _require_tty() -> bool:
    """Vrai seulement si stdin est un terminal. Les tests remplacent cette fonction."""
    if sys.stdin.isatty():
        return True
    print("Refusé : stdin n'est pas un terminal.", file=sys.stderr)
    return False


def _prepare_typed_phrase(raw: str) -> tuple[str, str | None]:
    """Phrase prête à enregistrer, ou un motif de refus.

    U+200D et U+00AD sont retirés. Les autres Cf, les Cc et les séquences
    de terminal sont refusés. CONFIRMER n'est refusé que suivi d'un groupe
    hexadécimal. Une empreinte continue de 8 caractères ne compte que si
    elle contient une lettre a-f.
    """
    import re
    import unicodedata

    from scripts.personal_memory.advisor import _ANSI, _OSC, _fold_for_compare

    kept = raw.replace("\u200d", "").replace("\u00ad", "")
    for ch in kept:
        category = unicodedata.category(ch)
        if category == "Cc":
            return "", "caractère de contrôle"
        if category == "Cf":
            return "", "caractère de format"
    if _ANSI.search(kept) or _OSC.search(kept):
        return "", "séquence de terminal"
    folded = _fold_for_compare(kept)
    if re.search(
        r"CONFIRMER\s*[0-9a-fA-F](?:\s*[0-9a-fA-F]){3,}",
        folded,
        re.IGNORECASE,
    ):
        return "", "confirmation et empreinte"
    hex_run = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{8,}(?![0-9A-Fa-f])")
    for blob in (kept, folded):
        for match in hex_run.finditer(blob):
            if re.search(r"[a-fA-F]", match.group(0)):
                return "", "empreinte"
    return " ".join(kept.split()), None


def _safe(value: object) -> str:
    """Échappe Cc, Cf hors U+200D/U+00AD, et la plage C1 d'une donnée stockée."""
    import unicodedata

    raw = value if isinstance(value, str) else str(value)
    out: list[str] = []
    for ch in raw:
        code = ord(ch)
        category = unicodedata.category(ch)
        if 0x80 <= code <= 0x9F or category == "Cc" or (
            category == "Cf" and ch not in ("\u200d", "\u00ad")
        ):
            out.append(f"\\u{code:04x}")
        else:
            out.append(ch)
    return "".join(out)


def _phrase_embeds_digest(phrase: str, digest: str) -> bool:
    compact = "".join(phrase.split()).casefold()
    return digest[:8].casefold() in compact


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
    ReviewStore(args.profile_root).purge_unapplied_declarations()
    print("Phrase à déclarer (une ligne) :")
    raw = sys.stdin.readline()
    if raw == "":
        print("Déclaration interrompue.", file=sys.stderr)
        return 1
    if raw.endswith("\n"):
        raw = raw[:-1]
    if raw.endswith("\r"):
        raw = raw[:-1]
    phrase, blocked = _prepare_typed_phrase(raw)
    if blocked:
        print(f"Déclaration refusée : {blocked}.", file=sys.stderr)
        return 1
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
        print(f"ECHEC : {_safe(exc)}")
        return 1
    rid = profile.create_review_from_candidates(origin_channel="declare")
    applied = False
    try:
        snap = ReviewStore(args.profile_root).resolve(rid)
        if _phrase_embeds_digest(phrase, snap.digest):
            print(
                "Déclaration refusée : la phrase contient l'empreinte.",
                file=sys.stderr,
            )
            return 1
        print(f"Déclaration : {_safe(phrase)}")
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
    store = ReviewStore(args.profile_root)
    if not _require_tty():
        return 1
    removed = store.purge_unapplied_declarations()
    if args.review_id in removed:
        print(
            "Revue d'origine déclarée : --apply ne l'applique pas. "
            "Seule la commande declare, dans la même exécution, enregistre cette phrase.",
            file=sys.stderr,
        )
        return 1
    profile = PersonalMemoryProfile(args.profile_root)
    profile.activate()
    snap = store.resolve(args.review_id)
    if args.apply and _review_is_declared(snap):
        print(
            "Revue d'origine déclarée : --apply ne l'applique pas. "
            "Seule la commande declare, dans la même exécution, enregistre cette phrase.",
            file=sys.stderr,
        )
        return 1
    if args.apply:
        from scripts.personal_memory.review import declared_entries_missing

        missing = declared_entries_missing(snap.operations, profile.load())
        if missing:
            labels = [
                str(row.get("statement") or row.get("id") or "entrée")
                for row in missing
            ]
            shown = " ; ".join(_safe(label) for label in labels[:3])
            if len(labels) > 3:
                shown += f" ; et {len(labels) - 3} autre(s)"
            kind = (
                "Import refusé"
                if any(
                    isinstance(op, dict) and op.get("op") == "import_metadata"
                    for op in snap.operations
                )
                else "Restauration refusée"
            )
            print(
                f"{kind} : la préférence déclarée « {shown} » figure parmi "
                "les identifiants oubliés. La revue est conservée.",
                file=sys.stderr,
            )
            return 1
    print(f"Revue {snap.review_id}")
    for op in snap.operations:
        if op.get("op") == "delete" and op.get("statement"):
            print(
                "Oubli cible : "
                f"[{_safe(op.get('id'))}] ({_safe(op.get('kind', '?'))}) — "
                f"{_safe(op['statement'])}"
            )
    print(_safe(json.dumps(snap.operations, ensure_ascii=False, indent=2)))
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
        print(f"ECHEC : {_safe(exc)}", file=sys.stderr)
        raise SystemExit(1) from exc
