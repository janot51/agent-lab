"""Nombres lus sur les spans PyMuPDF d'une page déjà ouverte.

bbox en points PDF (72 dpi), origine haut-gauche, comme fitz.Rect.
Pas l'origine bas-gauche. Page 1-based, posée par l'appelant.
Seules les pages method:native sont conservées.
"""
from __future__ import annotations

import re
from typing import Any

NUM_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?")


def unit_suffix(text: str, end: int) -> str | None:
    """Unité collée au nombre, la plus longue d'abord, sinon None."""
    from check_citations import UNITS

    rest = text[end:].lstrip(" \t\u00a0\u202f")
    for unit in UNITS:
        if not rest.startswith(unit):
            continue
        after = rest[len(unit) : len(unit) + 1]
        if after == "" or not after.isalnum():
            return unit
    return None


def collect_page_numbers(page: Any) -> list[dict[str, Any]]:
    """Spans texte de la page. Pas de méthode : le filtre native est ensuite."""
    try:
        raw = page.get_text("dict") or {}
    except Exception:
        return []
    found: list[dict[str, Any]] = []
    for block in raw.get("blocks") or []:
        if block.get("type", 0) != 0:
            continue
        for line in block.get("lines") or []:
            for span in line.get("spans") or []:
                text = span.get("text") or ""
                bbox = span.get("bbox")
                if not text or not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
                    continue
                box = [round(float(value), 2) for value in bbox]
                for match in NUM_RE.finditer(text):
                    found.append(
                        {
                            "text": match.group(0),
                            "unit": unit_suffix(text, match.end()),
                            "bbox": box,
                        }
                    )
    return found


def native_numbers(
    spans_by_page: dict[int, list[dict[str, Any]]],
    methods: dict[int, str],
) -> list[dict[str, Any]]:
    """Garde les spans des pages native. layout, none et vlm : rien, pas de bbox."""
    kept: list[dict[str, Any]] = []
    for page in sorted(spans_by_page):
        if methods.get(page) != "native":
            continue
        for entry in spans_by_page[page]:
            bbox = entry.get("bbox")
            text = entry.get("text") or ""
            if not text or not isinstance(bbox, list) or len(bbox) != 4:
                continue
            kept.append(
                {
                    "page": page,
                    "text": text,
                    "unit": entry.get("unit"),
                    "bbox": bbox,
                    "origin": "pdf",
                    "method": "native",
                }
            )
    return kept
