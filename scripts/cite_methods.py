#!/usr/bin/env python3
"""
agent-lab :: cite_methods.py  v1.0.0

Source unique de la legende des methodes d'extraction et de la regle
« a confirmer ». check_citations, cite_render, sources_table, write_office et
l'apercu VS Code (via le JSON de cite_render) lisent ces textes ici : aucun
autre module ne redefinit un libelle de methode.

La methode vient de l'ancre de l'extrait `<!-- page:N method:X vlm_disputed:… -->`
ecrite par extract.py. Elle n'est jamais deduite ni ecrite par un LLM.
"""
from __future__ import annotations

from typing import Iterable

VERSION = "1.0.0"

# Methodes qui exigent une seconde lecture sur la source.
WEAK_METHODS = frozenset({"vlm", "ocr", "none"})

STATUS_RELIABLE = "fiable"
STATUS_CHECK = "à confirmer"

# Cle de legende d'une page vlm contestee (vlm_disputed non vide).
DISPUTED_KEY = "vlm contesté"
OFFICE_METHODS = ("python-docx", "python-pptx", "calamine", "csv", "text")

# Ordre d'affichage stable. (cle, texte). Une seule definition.
LEGEND: tuple[tuple[str, str], ...] = (
    ("native", "texte lu directement dans le PDF, fiable"),
    ("layout", "texte reconstruit par analyse de mise en page, fiable mais ordre possiblement modifié"),
    ("vlm", "page lue par un modèle de vision, à confirmer sur la source"),
    (DISPUTED_KEY, "désaccord entre la lecture vision et le texte natif, à vérifier impérativement"),
    ("ocr", "couche texte produite par un OCR tiers, à confirmer sur la source"),
    ("none", "aucun texte extrait, à confirmer sur la source"),
    (
        "python-docx, python-pptx, calamine, csv, text",
        "lecture directe d'un fichier Office ou texte, fiable",
    ),
)

ASTERISK_NOTE = "* après un numéro de citation : valeur à confirmer sur la source (méthode vlm, ocr, none ou vlm contesté)."


def needs_confirmation(method: str, disputed: str = "") -> bool:
    """Regle partagee : vlm, ocr, none, ou toute page vlm_disputed."""
    return (method or "") in WEAK_METHODS or bool((disputed or "").strip())


def status_of(method: str, disputed: str = "") -> str:
    return STATUS_CHECK if needs_confirmation(method, disputed) else STATUS_RELIABLE


def method_display(method: str, disputed: str = "") -> str:
    """Libelle court de la methode d'une page : « vlm contesté » si disputed."""
    if (disputed or "").strip():
        return DISPUTED_KEY if method in ("", "vlm") else f"{method} contesté"
    return method or "—"


def legend_key(method: str, disputed: str = "") -> str:
    shown = method_display(method, disputed)
    if shown == DISPUTED_KEY:
        return DISPUTED_KEY
    if method in OFFICE_METHODS:
        return LEGEND[-1][0]
    return method


def legend_entries(used: Iterable[tuple[str, str]] | None = None) -> list[dict[str, str]]:
    """Entrees de legende, dans l'ordre de LEGEND.

    `used` = couples (method, disputed) reellement cites. None = legende complete.
    Une methode inconnue de LEGEND est listee telle quelle, en fin.
    """
    known = {key for key, _text in LEGEND}
    if used is None:
        return [{"key": key, "text": text} for key, text in LEGEND]
    keys: list[str] = []
    for method, disputed in used:
        key = legend_key(method, disputed)
        if key and key != "—" and key not in keys:
            keys.append(key)
    out = [{"key": key, "text": text} for key, text in LEGEND if key in keys]
    for key in keys:
        if key not in known:
            out.append({"key": key, "text": "méthode non documentée, à confirmer sur la source"})
    return out


def a_confirmer_text(method: str, disputed: str = "") -> str:
    """Texte d'infobulle, vide si fiable. Ex. « à confirmer (vlm) »."""
    if not needs_confirmation(method, disputed):
        return ""
    return f"{STATUS_CHECK} ({method_display(method, disputed)})"
