from __future__ import annotations

from typing import Any

from scripts.personal_memory.errors import CodedMemoryError
from scripts.personal_memory.guard import is_review_id


def prepare_forget_operation(entry_id: str, entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Construit l'opération delete pour une entrée profil existante."""
    eid = (entry_id or "").strip()
    if not eid:
        raise CodedMemoryError("FORGET_ENTRY_EMPTY", "entry_id requis")
    if is_review_id(eid):
        raise CodedMemoryError(
            "FORGET_ID_IS_REVIEW",
            "identifiant de revue refusé ; passer l'id d'entrée profil (pref-* ou obs-*)",
        )
    match = next((e for e in entries if e.get("id") == eid), None)
    if match is None:
        raise CodedMemoryError(
            "FORGET_ENTRY_NOT_FOUND",
            f"entrée profil absente : {eid}",
        )
    return {
        "op": "delete",
        "id": eid,
        "kind": match.get("kind"),
        "statement": match.get("statement"),
    }
