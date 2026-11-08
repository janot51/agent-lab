#!/usr/bin/env python3
"""Contrôleur humain local M1 : affiche le snapshot exact et exige confirmation liée au digest."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scripts.personal_memory.engine import PersonalMemoryProfile
from scripts.personal_memory.review import ReviewError, ReviewStore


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
    snap = store.load(args.review_id)
    print(json.dumps(snap.operations, ensure_ascii=False, indent=2))
    print(f"Profil attendu revision {snap.expected_revision} digest {snap.digest}")
    if not _confirm_prompt(snap.digest):
        print("Revue refusée.")
        return 2
    store.mark_human_confirmed(args.review_id, f"CONFIRMER {snap.digest[:8]}")
    print("Revue confirmée.")
    if args.apply:
        profile.apply_review_replace(args.review_id)
        print("Profil mis à jour.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ReviewError, Exception) as exc:
        print(f"ECHEC : {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
