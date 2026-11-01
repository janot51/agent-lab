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

ASTERISK_NOTE = (
    "* après un numéro de citation [n p.N*] (Word, PDF, aperçu) : valeur à confirmer "
    "sur la source (méthode vlm, ocr, none ou vlm contesté)."
)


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


# --------------------------------------------------------------------------- #
# Bloc « Sources et méthodes » genere par sources_table.py dans output/*.md
# --------------------------------------------------------------------------- #
import re  # noqa: E402

BLOCK_BEGIN_RE = re.compile(
    r"^<!-- agent-lab:sources debut(?: sha:(?P<sha>[0-9a-f]{12}))? -->\s*$"
)
BLOCK_END_RE = re.compile(r"^<!-- agent-lab:sources fin -->\s*$")


def sources_block_spans(lines: list[str]) -> tuple[list[tuple[int, int]], bool]:
    """Index 0-bases (debut, fin) inclusifs de chaque bloc complet.

    Le booleen vaut True si un marqueur de debut n'a pas de fin : le bloc est
    alors ignore (rien n'est exclu du controle) et sources_table refuse d'ecrire.
    """
    spans: list[tuple[int, int]] = []
    open_at: int | None = None
    broken = False
    for index, line in enumerate(lines):
        if open_at is None:
            if BLOCK_BEGIN_RE.match(line):
                open_at = index
            elif BLOCK_END_RE.match(line):
                broken = True
        elif BLOCK_END_RE.match(line):
            spans.append((open_at, index))
            open_at = None
        elif BLOCK_BEGIN_RE.match(line):
            broken = True
    if open_at is not None:
        broken = True
    return spans, broken


def sources_block_line_numbers(text: str) -> set[int]:
    """Numeros de ligne 1-bases couverts par un bloc complet."""
    spans, _broken = sources_block_spans(text.splitlines())
    covered: set[int] = set()
    for start, end in spans:
        covered.update(range(start + 1, end + 2))
    return covered


def strip_sources_block(text: str) -> str:
    """Texte sans les blocs complets (export Word/PDF : pas de doublon)."""
    lines = text.splitlines(keepends=True)
    spans, _broken = sources_block_spans([ln.rstrip("\r\n") for ln in lines])
    if not spans:
        return text
    drop: set[int] = set()
    for start, end in spans:
        drop.update(range(start, end + 1))
    return "".join(line for index, line in enumerate(lines) if index not in drop)
