#!/usr/bin/env python3
"""Banc du classeur consultatif. Sans --live : aucun appel réseau.

À lancer par janot51, avec sa clé, seulement s'il veut mesurer le modèle :
  AGENT_LAB_MEMORY_ADVISOR_BASE_URL=... ALBERT_API_KEY=... \\
    python scripts/eval_memory_advisor.py --live
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_HOME = Path(__file__).resolve().parent.parent
if str(_HOME) not in sys.path:
    sys.path.insert(0, str(_HOME))

from scripts.personal_memory.advisor import advise_operations  # noqa: E402

PHRASES = _HOME / "tests" / "fixtures" / "personal_memory" / "advisor_eval.json"
_CODE = {
    "profil": "PROFILE_ADVICE_PROFIL",
    "affaire": "PROFILE_ADVICE_AFFAIRE",
    "zone_grise": "PROFILE_ADVICE_ZONE_GRISE",
}


def load_phrases(path: Path = PHRASES) -> list[dict]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    if len(rows) < 40:
        raise SystemExit(f"banc trop court : {len(rows)}")
    return rows


def score(phrases: list[dict], lines_by_id: dict[str, str]) -> dict[str, int]:
    """Détections : affaire bien classée. Faux signalements : profil classé affaire."""
    hits = 0
    false_alarms = 0
    missed = 0
    for row in phrases:
        code = lines_by_id.get(row["id"], "")
        if row["label"] == "affaire" and "PROFILE_ADVICE_AFFAIRE" in code:
            hits += 1
        elif row["label"] == "affaire":
            missed += 1
        if row["label"] == "profil" and "PROFILE_ADVICE_AFFAIRE" in code:
            false_alarms += 1
    return {"detections": hits, "manques": missed, "faux_signalements": false_alarms}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Banc classeur mémoire (consultatif)")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Appelle l'API Albert. Sans ce drapeau, aucun réseau.",
    )
    args = parser.parse_args(argv)
    phrases = load_phrases()
    if not args.live:
        print(
            f"Banc non exécuté ({len(phrases)} phrases). "
            "Pas d'appel API. Relancer avec --live et la clé Albert."
        )
        return 0
    lines_by_id: dict[str, str] = {}
    for row in phrases:
        ops = [{"op": "add", "entry": {"statement": row["text"], "id": row["id"]}}]
        advice = advise_operations(ops, {"names": ["Orion", "Vega"], "notes_excerpt": ""})
        lines_by_id[row["id"]] = " ".join(advice)
        print(f"{row['id']} attendu={row['label']} avis={lines_by_id[row['id']]}")
    print(json.dumps(score(phrases, lines_by_id), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
