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
from scripts.personal_memory.memory_home import resolve_cli_profile_root  # noqa: E402
from scripts.personal_memory.preferences_view import (  # noqa: E402
    format_preferences_status,
    import_warning_message,
    preferences_refusal,
    preferences_status,
    refresh_if_stale,
    refusal_message,
    set_preferences_power,
)
from scripts.personal_memory.review import (  # noqa: E402
    ReviewError,
    ReviewStore,
    apply_operations,
)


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


def _resolve_profile_root(raw: Path) -> Path | None:
    try:
        return resolve_cli_profile_root(str(raw))
    except ValueError as exc:
        print(f"ECHEC : {_safe(exc)}", file=sys.stderr)
        return None


def _preferences_gate(profile: PersonalMemoryProfile, snap) -> dict | None:
    """None si la revue est déjà illégale : le flux existant tranche."""
    try:
        doc = profile.load()
        after = apply_operations(
            doc,
            snap.operations,
            review_ref=snap.review_id,
            review_digest=snap.digest,
        )
    except Exception:
        return None
    return preferences_refusal(after, doc, snap.operations)


def _refuse_preferences_if_needed(profile: PersonalMemoryProfile, snap) -> int | None:
    gate = _preferences_gate(profile, snap)
    if gate is None:
        return None
    if gate["refuse"]:
        print(refusal_message(gate), file=sys.stderr)
        return 1
    if gate["warn"]:
        print(import_warning_message())
    return None


def _print_preferences_line(profile: PersonalMemoryProfile) -> None:
    err = getattr(profile.store, "last_preferences_error", None)
    if err:
        print(
            "Attention : preferences.md non régénéré "
            f"({_safe(err)}). Lance : python scripts/personal_memory_control.py "
            f'preferences "{_safe(profile.root)}" status --fix'
        )
        return
    try:
        status = preferences_status(profile.root)
    except Exception as exc:
        print(f"Attention : état des préférences illisible ({_safe(exc)}).")
        return
    print(_safe(format_preferences_status(status)))


def _preferences_main(argv: list[str]) -> int:
    """off | on | status [--fix]. Pas de TTY : ne modifie pas memory.json."""
    parser = argparse.ArgumentParser(
        prog="personal_memory_control.py preferences",
        description="Interrupteur et état de preferences.md",
    )
    parser.add_argument(
        "profile_root",
        type=Path,
        help="Chemin du profil ou profile_id (ex. person-demo-vivian)",
    )
    parser.add_argument("action", choices=("off", "on", "status"))
    parser.add_argument(
        "--fix",
        action="store_true",
        help="Avec status, régénère preferences.md s'il est périmé",
    )
    args = parser.parse_args(argv)
    if args.fix and args.action != "status":
        print("ECHEC : --fix ne s'emploie qu'avec status.", file=sys.stderr)
        return 1
    profile_root = _resolve_profile_root(args.profile_root)
    if profile_root is None:
        return 1
    if not (profile_root / "memory.json").is_file():
        print("ECHEC : profil introuvable.", file=sys.stderr)
        return 1
    if args.action == "off":
        status = set_preferences_power(profile_root, on=False)
    elif args.action == "on":
        status = set_preferences_power(profile_root, on=True)
    else:
        if args.fix:
            refresh_if_stale(profile_root)
        status = preferences_status(profile_root)
    print(_safe(format_preferences_status(status)))
    return 0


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
    parser.add_argument(
        "profile_root",
        type=Path,
        help="Chemin du profil ou profile_id (ex. person-demo-vivian)",
    )
    args = parser.parse_args(argv)
    profile_root = _resolve_profile_root(args.profile_root)
    if profile_root is None:
        return 1
    if not _require_tty():
        return 1
    ReviewStore(profile_root).purge_unapplied_declarations()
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
    profile = PersonalMemoryProfile(profile_root)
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
        snap = ReviewStore(profile_root).resolve(rid)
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
        blocked = _refuse_preferences_if_needed(profile, snap)
        if blocked:
            return blocked
        if not _confirm_prompt(snap.digest):
            print("Revue refusée.")
            return 2
        ReviewStore(profile_root).mark_human_confirmed(
            snap.review_id, f"CONFIRMER {snap.digest[:8]}"
        )
        profile.apply_review_replace(snap.review_id, from_declare=True)
        applied = True
        print("Préférence enregistrée.")
        _print_preferences_line(profile)
        return 0
    except (KeyboardInterrupt, EOFError):
        print("Déclaration interrompue.", file=sys.stderr)
        return 1
    finally:
        if not applied:
            ReviewStore(profile_root).delete(rid)


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "declare":
        return _declare_main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "preferences":
        return _preferences_main(sys.argv[2:])
    parser = argparse.ArgumentParser(description="Contrôleur revue mémoire personnelle")
    parser.add_argument(
        "profile_root",
        type=Path,
        help="Chemin du profil ou profile_id (ex. person-demo-vivian)",
    )
    parser.add_argument("review_id", help="Identifiant snapshot")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Après confirmation, appliquer au profil",
    )
    args = parser.parse_args()
    profile_root = _resolve_profile_root(args.profile_root)
    if profile_root is None:
        return 1
    store = ReviewStore(profile_root)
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
    profile = PersonalMemoryProfile(profile_root)
    profile.activate()
    snap = store.resolve(args.review_id)
    reason = store.block_reason(snap, profile.load())
    if reason:
        print(_safe(reason), file=sys.stderr)
        return 1
    print(f"Revue {snap.review_id}")
    for op in snap.operations:
        if op.get("op") == "delete" and op.get("statement"):
            print(
                "Oubli cible : "
                f"[{_safe(op.get('id'))}] ({_safe(op.get('kind', '?'))}) — "
                f"{_safe(op['statement'])}"
            )
    for line in json.dumps(snap.operations, ensure_ascii=False, indent=2).splitlines():
        print(_safe(line))
    warns = warnings_for_operations(snap.operations)
    if warns:
        print("Avertissements déterministes (relire avant CONFIRMER) :")
        for line in warns:
            print(f"  - {line}")
    _print_advisor(snap.operations)
    print(f"Profil attendu revision {snap.expected_revision} digest {snap.digest}")
    blocked = _refuse_preferences_if_needed(profile, snap)
    if blocked:
        return blocked
    if not _confirm_prompt(snap.digest):
        print("Revue refusée.")
        return 2
    store.mark_human_confirmed(snap.review_id, f"CONFIRMER {snap.digest[:8]}")
    print("Revue confirmée.")
    if args.apply:
        profile.apply_review_replace(snap.review_id)
        print("Profil mis à jour.")
        _print_preferences_line(profile)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ReviewError, Exception) as exc:
        print(f"ECHEC : {_safe(exc)}", file=sys.stderr)
        raise SystemExit(1) from exc
