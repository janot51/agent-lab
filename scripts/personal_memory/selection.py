from __future__ import annotations

import re
from typing import Any

from scripts.personal_memory.constants import (
    EXPOSED_ORIGIN_KEYS,
    FORBIDDEN_EXPOSED_KEYS,
    MAX_CONTEXT_CHARS,
    MAX_CONTEXT_ENTRIES,
    SESSION_SELECTION_CHAR_BUDGET,
    TOPIC_PURPOSE_MAX_LEN,
    VALID_PURPOSE_CODES,
)

_OPAQUE_ID = re.compile(r"^[a-z][a-z0-9_-]{0,63}$", re.I)


class SelectionError(Exception):
    pass


def _normalize_code(value: str) -> str:
    value = (value or "").strip()
    if len(value) > TOPIC_PURPOSE_MAX_LEN:
        raise SelectionError("code requête trop long")
    if re.search(r"[/\\]|\.{2,}|https?://|file:", value, re.I):
        raise SelectionError("requête interdite")
    return value


def _sanitize_opaque(value: str) -> str:
    if not _OPAQUE_ID.match(value):
        raise SelectionError("identifiant opaque invalide")
    return value


def expose_entry(entry: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in (
        "id",
        "kind",
        "statement",
        "domain",
        "context_summary",
        "uncertainty",
        "links",
        "review_after",
    ):
        if key in entry:
            if key == "id":
                out[key] = _sanitize_opaque(entry[key])
            elif key == "links":
                out[key] = [_sanitize_opaque(x) for x in entry.get("links", [])]
            else:
                out[key] = entry[key]
    origin = entry.get("origin") or {}
    out["origin"] = {k: origin[k] for k in EXPOSED_ORIGIN_KEYS if k in origin}
    ep = entry.get("epistemic") or {}
    out["epistemic"] = {k: ep[k] for k in ("state", "reason") if k in ep}
    evidence = entry.get("evidence") or []
    out["evidence"] = []
    for ev in evidence:
        item = {}
        for k in ("summary", "assistance", "independent_of_memory_reuse"):
            if k in ev:
                item[k] = ev[k]
        if item:
            out["evidence"].append(item)
    return out


def _entry_size(entry: dict[str, Any]) -> int:
    import json

    return len(json.dumps(entry, ensure_ascii=False))


def _purpose_allows(entry: dict[str, Any], purpose: str) -> bool:
    if not purpose:
        return True
    if purpose not in VALID_PURPOSE_CODES:
        raise SelectionError("purpose_code invalide")
    kind = entry.get("kind")
    if purpose == "read":
        return True
    if purpose == "preference":
        return kind == "preference"
    if purpose == "observation":
        return kind == "observation"
    if purpose == "recall":
        return True
    return True


def select_entries(
    entries: list[dict[str, Any]],
    *,
    topic_code: str,
    purpose_code: str,
    max_chars: int,
    session_new_chars_used: int,
    session_seen_ids: set[str],
) -> tuple[list[dict[str, Any]], int, int]:
    topic = _normalize_code(topic_code)
    purpose = _normalize_code(purpose_code)
    pool = []
    for e in entries:
        state = (e.get("epistemic") or {}).get("state")
        if state in {"contested", "obsolete"}:
            continue
        if e.get("retention", {}).get("authorization") != "authorized":
            continue
        if not _purpose_allows(e, purpose):
            continue
        hay = " ".join(
            filter(
                None,
                [
                    e.get("statement", ""),
                    e.get("domain", ""),
                    e.get("context_summary", ""),
                ],
            )
        ).casefold()
        if topic and topic.casefold() not in hay:
            continue
        pool.append(e)
    pool.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
    cap_chars = min(max_chars, MAX_CONTEXT_CHARS)
    picked: list[dict[str, Any]] = []
    charged = 0
    new_chars = 0
    for raw in pool:
        if len(picked) >= MAX_CONTEXT_ENTRIES:
            break
        frag = expose_entry(raw)
        size = _entry_size(frag)
        if size > cap_chars:
            continue
        eid = raw["id"]
        is_new = eid not in session_seen_ids
        incremental = size if is_new else 0
        if is_new and session_new_chars_used + new_chars + incremental > SESSION_SELECTION_CHAR_BUDGET:
            continue
        if charged + size > cap_chars:
            continue
        picked.append(frag)
        charged += size
        if is_new:
            new_chars += incremental
    return picked, charged, new_chars


def assert_exposed_only(payload: dict[str, Any] | list[Any]) -> None:
    allowed_top = {
        "id",
        "kind",
        "statement",
        "domain",
        "context_summary",
        "uncertainty",
        "links",
        "review_after",
        "origin",
        "epistemic",
        "evidence",
    }
    allowed_origin = set(EXPOSED_ORIGIN_KEYS)
    allowed_epistemic = {"state", "reason"}
    allowed_evidence = {"summary", "assistance", "independent_of_memory_reuse"}

    def walk(obj: Any, *, in_origin: bool = False, in_epistemic: bool = False, in_evidence: bool = False) -> None:
        if isinstance(obj, dict):
            for key, val in obj.items():
                if key in FORBIDDEN_EXPOSED_KEYS:
                    raise SelectionError(f"métadonnée interdite dans contexte : {key}")
                if not (in_origin or in_epistemic or in_evidence):
                    if key not in allowed_top:
                        raise SelectionError(f"champ hors liste fermée : {key}")
                if key == "origin":
                    walk(val, in_origin=True)
                elif key == "epistemic":
                    walk(val, in_epistemic=True)
                elif key == "evidence":
                    if isinstance(val, list):
                        for item in val:
                            walk(item, in_evidence=True)
                elif in_origin and key not in allowed_origin:
                    raise SelectionError(f"champ origin interdit : {key}")
                elif in_epistemic and key not in allowed_epistemic:
                    raise SelectionError(f"champ epistemic interdit : {key}")
                elif in_evidence and key not in allowed_evidence:
                    raise SelectionError(f"champ evidence interdit : {key}")
                elif isinstance(val, (dict, list)):
                    walk(val, in_origin=in_origin, in_epistemic=in_epistemic, in_evidence=in_evidence)
        elif isinstance(obj, list) and not in_evidence:
            for item in obj:
                walk(item, in_origin=in_origin, in_epistemic=in_epistemic, in_evidence=in_evidence)

    walk(payload)
