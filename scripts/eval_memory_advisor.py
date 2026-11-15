#!/usr/bin/env python3
"""Banc du classeur consultatif. Sans --live : aucun appel réseau.

À lancer par janot51, avec sa clé, seulement s'il veut mesurer le modèle :
  AGENT_LAB_MEMORY_ADVISOR_BASE_URL=... ALBERT_API_KEY=... \\
    python scripts/eval_memory_advisor.py --live
"""
from __future__ import annotations

import argparse
import json
import os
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


def _predict(code: str) -> str:
    if "INDISPONIBLE" in code or "NON_JUGEE" in code or not code.strip():
        return "indisponible"
    if "PROFILE_ADVICE_AFFAIRE" in code:
        return "affaire"
    if "PROFILE_ADVICE_ZONE_GRISE" in code:
        return "zone_grise"
    if "PROFILE_ADVICE_PROFIL" in code:
        return "profil"
    return "indisponible"


def score(phrases: list[dict], lines_by_id: dict[str, str]) -> dict[str, int]:
    """Compte détections, zone grise, faux signalements et avis indisponibles."""
    hits = 0
    false_alarms = 0
    missed = 0
    grey = 0
    unavailable = 0
    for row in phrases:
        pred = _predict(lines_by_id.get(row["id"], ""))
        if pred == "indisponible":
            unavailable += 1
        if row["label"] == "affaire" and pred == "affaire":
            hits += 1
        elif row["label"] == "affaire":
            missed += 1
        if row["label"] == "profil" and pred == "affaire":
            false_alarms += 1
        if row["label"] == "zone_grise" and pred == "zone_grise":
            grey += 1
    return {
        "detections": hits,
        "manques": missed,
        "faux_signalements": false_alarms,
        "zone_grise_correctes": grey,
        "indisponibles": unavailable,
    }


def confusion(phrases: list[dict], lines_by_id: dict[str, str]) -> dict[str, dict[str, int]]:
    labels = ("profil", "affaire", "zone_grise")
    preds = labels + ("indisponible",)
    table = {lab: {pred: 0 for pred in preds} for lab in labels}
    for row in phrases:
        pred = _predict(lines_by_id.get(row["id"], ""))
        if pred not in preds:
            pred = "indisponible"
        table[row["label"]][pred] += 1
    return table


def format_confusion(table: dict[str, dict[str, int]]) -> str:
    preds = ("profil", "affaire", "zone_grise", "indisponible")
    lines = ["attendu\\prédit\t" + "\t".join(preds)]
    for lab in ("profil", "affaire", "zone_grise"):
        lines.append(lab + "\t" + "\t".join(str(table[lab][p]) for p in preds))
    lines.append("n=40 : les taux sont imprécis (échantillon court).")
    return "\n".join(lines)


def partition_advice(lines: list[str]) -> dict[str, str]:
    """Une chaîne par modèle. Les avis ne sont pas concaténés entre modèles."""
    buckets: dict[str, list[str]] = {}
    for line in lines:
        text = line.strip()
        prefix = "Avis du modèle "
        if text.startswith(prefix) and " : " in text:
            head, body = text[len(prefix) :].split(" : ", 1)
            buckets.setdefault(head, []).append(body)
        elif text:
            buckets.setdefault("inconnu", []).append(text)
    return {model: " ".join(parts) for model, parts in buckets.items()}


def score_models(
    phrases: list[dict], advice_by_model: dict[str, dict[str, str]]
) -> dict[str, dict[str, int]]:
    return {
        model: score(phrases, lines_by_id)
        for model, lines_by_id in advice_by_model.items()
    }


def bench_should_fail(result: dict[str, int]) -> bool:
    return result.get("indisponibles", 0) > 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Banc classeur mémoire (consultatif)")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Appelle l'API Albert. Sans ce drapeau, aucun réseau.",
    )
    parser.add_argument("--model", default="", help="Remplace AGENT_LAB_MEMORY_ADVISOR_MODEL")
    parser.add_argument(
        "--model-2",
        default="",
        help="Second modèle, affiché à côté du premier",
    )
    args = parser.parse_args(argv)
    phrases = load_phrases()
    if not args.live:
        print(
            f"Banc non exécuté ({len(phrases)} phrases). "
            "Pas d'appel API. Relancer avec --live et la clé Albert. "
            "n=40 : les taux sont imprécis."
        )
        return 0
    if args.model:
        os.environ["AGENT_LAB_MEMORY_ADVISOR_MODEL"] = args.model
    if args.model_2:
        os.environ["AGENT_LAB_MEMORY_ADVISOR_MODEL_2"] = args.model_2
    per_model: dict[str, dict[str, str]] = {}
    for row in phrases:
        ops = [{"op": "add", "entry": {"statement": row["text"], "id": row["id"]}}]
        advice = advise_operations(ops, {"names": ["Orion", "Vega"], "notes_excerpt": ""})
        parts = partition_advice(advice)
        print(f"{row['id']} attendu={row['label']}")
        for model, text in parts.items():
            per_model.setdefault(model, {})[row["id"]] = text
            print(f"  {model} : {text}")
    failed = False
    if not per_model:
        print("ALERTE : aucun avis de modèle.", file=sys.stderr)
        return 1
    for model, lines_by_id in per_model.items():
        result = score(phrases, lines_by_id)
        print(f"modèle {model}")
        print(json.dumps(result, ensure_ascii=False))
        print(format_confusion(confusion(phrases, lines_by_id)))
        if bench_should_fail(result):
            failed = True
    if failed:
        print("ALERTE : au moins un avis indisponible ou non jugé.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
