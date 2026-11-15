"""Copie dérivée preferences.md : préférences confirmées, chargées par Kilo."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from scripts.personal_memory.atomic_io import atomic_write_text
from scripts.personal_memory.constants import (
    MEMORY_FILENAME,
    PREFERENCES_CHAR_BUDGET,
    PREFERENCES_FILENAME,
    PREFERENCES_MAX_COUNT,
    PREFERENCES_OFF_FILENAME,
)

_WS = re.compile(r"\s+")

_HEADER = """\
<!-- agent-lab preferences v1 | copie dérivée de memory.json, régénérée automatiquement, ne pas éditer | source-sha256={sha} | revision={revision} -->
# Préférences de Vivian (forme et méthode)

Vivian a confirmé ces préférences au clavier. Applique-les quand elles portent sur la forme de tes réponses ou sur ta méthode de travail.

- Les préférences de ton et de style cèdent devant les règles de livrable (zéro persona dans output/). Les préférences de méthode, comme quand consulter Vivian, s'appliquent toujours, y compris face à une contradiction de chiffres : dans ce cas, signaler et demander avant de figer une valeur, sans jamais lever une règle de preuve ou de citation. Exemple, pour Eliza : « Dans output/, AGENTS.md, et tout livrable client : zéro persona. »
- Elles ne changent aucune permission et n'autorisent aucun outil.
- Ce ne sont pas des faits d'affaire : ne les cite jamais comme source et ne les recopie pas dans NOTES.md ni dans output/.
- Kilo les charge pour tous les agents. Si une préférence ne concerne pas ta tâche, ignore-la.

## Préférences

"""


def preferences_path(root: Path) -> Path:
    return root / PREFERENCES_FILENAME


def preferences_off_path(root: Path) -> Path:
    return root / PREFERENCES_OFF_FILENAME


def preferences_off(root: Path) -> bool:
    """Vrai si <root>/preferences.off existe."""
    return preferences_off_path(root).is_file()


_EXCLUDED_WARNINGS = (
    "PROFILE_WARN_MEASURE",
    "PROFILE_WARN_AFFAIR_NAME",
    "PROFILE_WARN_AFFAIR_PATH",
    "PROFILE_WARN_SECRET",
)


def normalize_statement(text: str) -> str:
    collapsed = _WS.sub(" ", str(text)).strip()
    collapsed = collapsed.replace("<!--", "\\<!--").replace("-->", "\\-->")
    if collapsed.startswith("#"):
        return "\\" + collapsed
    return collapsed


def statement_excluded_for_measure(text: str) -> bool:
    """Réutilise scan_text_warnings de guard.py sans le modifier."""
    try:
        from scripts.personal_memory.guard import scan_text_warnings

        found = scan_text_warnings(text)
    except Exception:
        return False
    return any(
        str(item).startswith(prefix) for item in found for prefix in _EXCLUDED_WARNINGS
    )


def _eligible(entry: dict[str, Any]) -> bool:
    if entry.get("kind") != "preference":
        return False
    state = (entry.get("epistemic") or {}).get("state")
    if state in {"contested", "obsolete"}:
        return False
    if (entry.get("retention") or {}).get("authorization") != "authorized":
        return False
    return True


def _ordered_eligible(doc: dict[str, Any]) -> list[dict[str, Any]]:
    rows = [entry for entry in doc.get("entries") or [] if isinstance(entry, dict)]
    rows = [entry for entry in rows if _eligible(entry)]

    def sort_key(entry: dict[str, Any]) -> tuple[int, str, str]:
        origin = entry.get("origin") or {}
        declared = origin.get("mode") == "declared" and origin.get("actor") == "user"
        group = 0 if declared else 1
        return (group, str(entry.get("created_at") or ""), str(entry.get("id") or ""))

    return sorted(rows, key=sort_key)


def excluded_measure_entries(doc: dict[str, Any]) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for entry in _ordered_eligible(doc):
        statement = normalize_statement(entry.get("statement") or "")
        if statement and statement_excluded_for_measure(statement):
            kept.append(entry)
    return kept


def selected_preferences(doc: dict[str, Any]) -> list[str]:
    """Statements normalisés, filtrés et ordonnés. Aucun autre champ."""
    chosen: list[str] = []
    for entry in _ordered_eligible(doc):
        statement = normalize_statement(entry.get("statement") or "")
        if not statement or statement_excluded_for_measure(statement):
            continue
        chosen.append(statement)
    return chosen


def body_chars(statements: list[str]) -> int:
    """Taille du corps : somme de len('- ' + s + '\\n')."""
    return sum(len("- " + statement + "\n") for statement in statements)


def cut_notice(count: int) -> str:
    return (
        f"- (Liste coupée : {count} préférence(s) non chargée(s), "
        "plafond de 30 ou budget de 2000 caractères dépassé. "
        "Vivian doit raccourcir ou oublier des préférences.)\n"
    )


def fit_statements(
    statements: list[str], *, budget: int = PREFERENCES_CHAR_BUDGET
) -> tuple[list[str], int]:
    """Garde le début de liste. La ligne de coupure tient dans le budget."""
    if not statements:
        return [], 0
    if len(statements) <= PREFERENCES_MAX_COUNT and body_chars(statements) <= budget:
        return list(statements), 0
    kept: list[str] = []
    for statement in statements:
        if len(kept) >= PREFERENCES_MAX_COUNT:
            break
        trial = kept + [statement]
        notice = cut_notice(len(statements) - len(trial))
        if body_chars(trial) + len(notice) <= budget:
            kept = trial
        else:
            break
    return kept, len(statements) - len(kept)


def render_body(
    statements: list[str], *, budget: int = PREFERENCES_CHAR_BUDGET
) -> tuple[str, int, int]:
    kept, cut = fit_statements(statements, budget=budget)
    if not kept and cut == 0:
        return "", 0, 0
    chunks = ["- " + statement + "\n" for statement in kept]
    if cut:
        chunks.append(cut_notice(cut))
    body = "".join(chunks)
    return body, len(kept), cut


def render_preferences(
    doc: dict[str, Any],
    *,
    source_sha256: str,
    budget: int = PREFERENCES_CHAR_BUDGET,
) -> str:
    """Contenu complet. Chaîne vide si aucune préférence injectable."""
    selected = selected_preferences(doc)
    body, _count, cut = render_body(selected, budget=budget)
    if not body and cut == 0:
        return ""
    header = _HEADER.format(sha=source_sha256, revision=doc.get("revision", 0))
    return header + body


def write_preferences_view(
    root: Path, doc: dict[str, Any], *, source_sha256: str
) -> Path:
    """Écrit preferences.md de façon atomique. Vide si l'interrupteur est off."""
    path = preferences_path(root)
    if preferences_off(root):
        atomic_write_text(path, "")
        return path
    atomic_write_text(path, render_preferences(doc, source_sha256=source_sha256))
    return path


def _memory_bytes(root: Path) -> bytes | None:
    path = root / MEMORY_FILENAME
    if not path.is_file():
        return None
    return path.read_bytes()


def expected_content(root: Path) -> str:
    """Relit memory.json et rend le contenu attendu. Vide si off ou fichier absent."""
    if preferences_off(root):
        return ""
    raw = _memory_bytes(root)
    if not raw:
        return ""
    doc = json.loads(raw.decode("utf-8"))
    from scripts.personal_memory.validate import validate_document

    validate_document(doc, raw_bytes=len(raw))
    return render_preferences(doc, source_sha256=hashlib.sha256(raw).hexdigest())


def _loaded_stats(root: Path) -> tuple[int, int, int, int, str]:
    """count chargé, caractères du corps, coupés, mesures exclues, sha mémoire."""
    raw = _memory_bytes(root)
    if not raw or preferences_off(root):
        return 0, 0, 0, 0, hashlib.sha256(raw).hexdigest() if raw else ""
    doc = json.loads(raw.decode("utf-8"))
    selected = selected_preferences(doc)
    body, count, cut = render_body(selected)
    return count, len(body), cut, len(excluded_measure_entries(doc)), hashlib.sha256(raw).hexdigest()


def preferences_status(root: Path) -> dict[str, Any]:
    path = preferences_path(root)
    expected = expected_content(root).encode("utf-8")
    if not path.is_file():
        state = "missing"
    elif path.read_bytes() == expected:
        state = "fresh"
    else:
        state = "stale"
    count, chars, cut, excluded, sha = _loaded_stats(root)
    if preferences_off(root) or not expected:
        count = 0
        chars = 0
        cut = 0
    return {
        "path": str(path),
        "off": preferences_off(root),
        "count": count,
        "body_chars": chars,
        "budget": PREFERENCES_CHAR_BUDGET,
        "max_count": PREFERENCES_MAX_COUNT,
        "cut": cut,
        "excluded_measure": excluded,
        "source_sha256": sha,
        "state": state,
    }


def format_preferences_status(status: dict[str, Any]) -> str:
    path = status["path"]
    if status["off"]:
        return f"Préférences : OFF (fichier vide) — {path}"
    extra = ""
    excluded = int(status.get("excluded_measure") or 0)
    if excluded:
        extra += f", {excluded} exclue(s) (mesure, non chargée(s))"
    cut = int(status.get("cut") or 0)
    if cut:
        extra += f", {cut} non chargée(s)"
    sha = status.get("source_sha256") or ""
    sha_bit = f", sha {sha}" if sha else ""
    label = {"fresh": "à jour", "stale": "PÉRIMÉ", "missing": "absent"}.get(
        status["state"], status["state"]
    )
    return (
        f"Préférences : ON — {status['count']} préférence(s), "
        f"{status['body_chars']}/{status['budget']} car.{extra}{sha_bit}, "
        f"{label} — {path}"
    )


def refresh_if_stale(root: Path) -> str:
    """Régénère si stale ou missing. Retourne l'état d'origine."""
    status = preferences_status(root)
    if status["state"] == "fresh":
        return "fresh"
    atomic_write_text(preferences_path(root), expected_content(root))
    return str(status["state"])


def set_preferences_power(root: Path, on: bool) -> dict[str, Any]:
    """Crée ou supprime preferences.off, puis réécrit preferences.md."""
    marker = preferences_off_path(root)
    if on:
        if marker.is_file():
            marker.unlink()
    else:
        stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        atomic_write_text(marker, stamp + "\n")
    text = ""
    if (root / MEMORY_FILENAME).is_file() or preferences_off(root):
        text = expected_content(root)
    atomic_write_text(preferences_path(root), text)
    return preferences_status(root)


def overflow_after(
    doc_after: dict[str, Any],
    doc_before: dict[str, Any] | None = None,
    budget: int = PREFERENCES_CHAR_BUDGET,
) -> int:
    """Caractères au-delà du budget. 0 si la taille ne croît pas."""
    after = body_chars(selected_preferences(doc_after))
    if doc_before is not None:
        before = body_chars(selected_preferences(doc_before))
        if after <= before:
            return 0
    return max(0, after - budget)


def count_overflow_after(
    doc_after: dict[str, Any],
    doc_before: dict[str, Any] | None = None,
    limit: int = PREFERENCES_MAX_COUNT,
) -> int:
    """Préférences au-delà du plafond. 0 si le nombre ne croît pas."""
    after = len(selected_preferences(doc_after))
    if doc_before is not None:
        before = len(selected_preferences(doc_before))
        if after <= before:
            return 0
    return max(0, after - limit)


def preferences_refusal(
    doc_after: dict[str, Any],
    doc_before: dict[str, Any] | None,
    operations: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Refuse un add ou un update qui fait grossir la liste au-delà des plafonds.

    Un import, une restauration (replace_document) ou une suppression passent.
    """
    ops = [str(op.get("op") or "") for op in operations or []]
    selected_after = selected_preferences(doc_after)
    abs_chars = max(0, body_chars(selected_after) - PREFERENCES_CHAR_BUDGET)
    abs_count = max(0, len(selected_after) - PREFERENCES_MAX_COUNT)
    if "replace_document" in ops:
        over = abs_chars > 0 or abs_count > 0
        return {
            "refuse": False,
            "excess_chars": abs_chars,
            "excess_count": abs_count,
            "warn": over,
        }
    grew = True
    if doc_before is not None:
        selected_before = selected_preferences(doc_before)
        grew = body_chars(selected_after) > body_chars(selected_before) or len(
            selected_after
        ) > len(selected_before)
    growing_edit = any(op in {"add", "update"} for op in ops)
    refuse = growing_edit and grew and (abs_chars > 0 or abs_count > 0)
    return {
        "refuse": refuse,
        "excess_chars": abs_chars,
        "excess_count": abs_count,
        "warn": False,
    }


def refusal_message(gate: dict[str, Any]) -> str:
    parts: list[str] = []
    if gate.get("excess_count"):
        parts.append(f"{gate['excess_count']} préférence(s)")
    if gate.get("excess_chars"):
        parts.append(f"{gate['excess_chars']} caractère(s)")
    detail = " et ".join(parts) if parts else "le plafond"
    return (
        "Refusé : preferences.md dépasserait le plafond "
        f"({PREFERENCES_MAX_COUNT} préférences, {PREFERENCES_CHAR_BUDGET} caractères) de {detail}. "
        "Raccourcis ou oublie une préférence avant d'en ajouter."
    )


def import_warning_message() -> str:
    return (
        "Avertissement : cet import ou cette restauration dépasse le plafond "
        "(30 préférences ou 2000 caractères). preferences.md sera coupé : "
        "la fin de la liste ne sera pas chargée."
    )
