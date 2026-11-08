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
)


class SelectionError(Exception):
    pass


def _normalize_code(value: str) -> str:
    value = (value or "").strip()
    if len(value) > TOPIC_PURPOSE_MAX_LEN:
        raise SelectionError("code requête trop long")
    if re.search(r"[/\\]|\.{2,}|https?://", value, re.I):
        raise SelectionError("requête interdite")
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


def select_entries(
    entries: list[dict[str, Any]],
    *,
    topic_code: str,
    purpose_code: str,
    max_chars: int,
    session_budget_remaining: int,
) -> tuple[list[dict[str, Any]], int]:
    topic = _normalize_code(topic_code)
    purpose = _normalize_code(purpose_code)
    pool = []
    for e in entries:
        state = (e.get("epistemic") or {}).get("state")
        if state in {"contested", "obsolete"}:
            continue
        if e.get("retention", {}).get("authorization") != "authorized":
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
    cap_chars = min(max_chars, MAX_CONTEXT_CHARS, session_budget_remaining)
    picked: list[dict[str, Any]] = []
    used = 0
    for raw in pool[: MAX_CONTEXT_ENTRIES * 2]:
        if len(picked) >= MAX_CONTEXT_ENTRIES:
            break
        frag = expose_entry(raw)
        size = _entry_size(frag)
        if used + size > cap_chars:
            continue
        picked.append(frag)
        used += size
    if not purpose:
        pass
    return picked, used


def assert_exposed_only(payload: dict[str, Any] | list[Any]) -> None:
    forbidden = {
        "profile_id",
        "review_digest",
        "review_ref",
        "event_ref",
        "revisions",
        "retention",
        "created_at",
        "updated_at",
        "authorized_at",
    }

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for key, val in obj.items():
                if key in forbidden:
                    raise SelectionError(f"métadonnée interdite dans contexte : {key}")
                walk(val)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(payload)
