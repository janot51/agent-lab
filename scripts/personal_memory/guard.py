from __future__ import annotations

import os
import re
from typing import Iterable

from scripts.personal_memory.affair_registry import known_affair_name_tokens
from scripts.personal_memory.canon import nfc
from scripts.personal_memory.errors import CodedMemoryError

_AFFAIR_PATH = re.compile(
    r"(extracts/|sources/|NOTES\.md|output/|AGENTS\.md|\.\./|\\\\|#page:)",
    re.I,
)

_MEASURE_WITH_UNIT = re.compile(
    r"(?<!\w)"
    r"(?:\d+[\s\u00a0.,]?\d*)"
    r"\s*"
    r"(?:W|mW|kW|V|mV|K|mK|°C|degC|Hz|kHz|MHz|k€|€|EUR|%|kg|g|mm|cm|m)\b",
    re.I,
)

_SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9]{8,}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{10,}\b", re.I),
    re.compile(r"(?i)(api[_-]?key|password|secret)\s*[=:]\s*\S+"),
)

_TOKEN = re.compile(r"[\wÀ-ÖØ-öø-ÿ]+", re.UNICODE)

REVIEW_ID_PREFIX = "review-demo-"


def is_review_id(token: str) -> bool:
    return (token or "").strip().startswith(REVIEW_ID_PREFIX)


def _lesson_overlap_threshold() -> float:
    raw = os.environ.get("AGENT_LAB_MEMORY_LESSON_OVERLAP_MAX", "0.3").strip()
    try:
        return float(raw)
    except ValueError:
        return 0.3


def _tokenize(text: str) -> list[str]:
    return [m.group(0).casefold() for m in _TOKEN.finditer(nfc(text))]


def _word_set(text: str) -> set[str]:
    return set(_tokenize(text))


def _trigrams(tokens: list[str]) -> set[tuple[str, str, str]]:
    if len(tokens) < 3:
        return set()
    return {tuple(tokens[i : i + 3]) for i in range(len(tokens) - 2)}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def _affair_names_in_text(text: str, names: Iterable[str]) -> list[str]:
    folded = nfc(text).casefold()
    hits: list[str] = []
    for name in names:
        if not name:
            continue
        needle = nfc(name).casefold()
        if len(needle) < 2:
            continue
        pattern = re.compile(rf"(?<!\w){re.escape(needle)}(?!\w)", re.I)
        if pattern.search(folded):
            hits.append(name)
    return hits


def _raise(code: str, message: str) -> None:
    raise CodedMemoryError(code, message)


def check_affair_path_fields(*parts: str) -> None:
    for part in parts:
        text = (part or "").strip()
        if text and _AFFAIR_PATH.search(text):
            _raise(
                "PROFILE_GUARD_AFFAIR_PATH",
                "contenu ou chemin d'affaire interdit ; "
                "noter le fait dans NOTES.md de l'affaire via agent_lab_doc",
            )


def check_profile_statement(
    statement: str,
    *,
    kind: str,
    extra_text: str = "",
    source_sentence: str | None = None,
) -> None:
    """Refuse les faits d'affaire dans le profil. Valide leçon ≠ fait si source fournie."""
    blob = " ".join(x for x in (statement, extra_text) if x).strip()
    check_affair_path_fields(statement, extra_text)
    for pat in _SECRET_PATTERNS:
        if pat.search(blob):
            _raise(
                "PROFILE_GUARD_SECRET",
                "contenu sensible détecté ; ne pas mettre au profil global",
            )
    names = known_affair_name_tokens()
    if _affair_names_in_text(blob, names):
        _raise(
            "PROFILE_GUARD_AFFAIR_NAME",
            "nom d'affaire connu détecté ; consigner dans NOTES.md via agent_lab_doc",
        )
    if _MEASURE_WITH_UNIT.search(blob):
        _raise(
            "PROFILE_GUARD_BUSINESS_FACT",
            "mesure ou valeur d'affaire détectée ; consigner dans NOTES.md via agent_lab_doc",
        )
    if kind == "observation" and (source_sentence or "").strip():
        validate_lesson_not_fact(statement, source_sentence.strip(), affair_names=names)


def validate_lesson_not_fact(
    lesson: str,
    source_sentence: str,
    *,
    affair_names: frozenset[str] | None = None,
) -> None:
    """La leçon générale ne doit pas recopier la source."""
    names = affair_names if affair_names is not None else known_affair_name_tokens()
    lesson_tokens = _tokenize(lesson)
    source_tokens = _tokenize(source_sentence)
    shared_tri = _trigrams(lesson_tokens) & _trigrams(source_tokens)
    if shared_tri:
        _raise(
            "PROFILE_GUARD_LESSON_OVERLAP",
            "la leçon recopie la source (trigramme commun) ; généraliser sans fait",
        )
    if _jaccard(_word_set(lesson), _word_set(source_sentence)) > _lesson_overlap_threshold():
        _raise(
            "PROFILE_GUARD_LESSON_OVERLAP",
            "chevauchement lexical trop fort avec la source ; formuler une leçon générale",
        )
    if _affair_names_in_text(lesson, names):
        _raise(
            "PROFILE_GUARD_LESSON_ENTITY",
            "la leçon contient un nom d'affaire ; retirer l'entité",
        )
    if _MEASURE_WITH_UNIT.search(lesson):
        _raise(
            "PROFILE_GUARD_LESSON_ENTITY",
            "la leçon contient une mesure chiffrée ; retirer le fait",
        )


def scan_text_warnings(text: str) -> list[str]:
    """Avertissements déterministes avant CONFIRMER (relecture humaine)."""
    warnings: list[str] = []
    blob = (text or "").strip()
    if not blob:
        return warnings
    if _AFFAIR_PATH.search(blob):
        warnings.append("PROFILE_WARN_AFFAIR_PATH: chemin ou artefact d'affaire")
    if _MEASURE_WITH_UNIT.search(blob):
        warnings.append("PROFILE_WARN_MEASURE: valeur avec unité détectée")
    hits = _affair_names_in_text(blob, known_affair_name_tokens())
    if hits:
        warnings.append(
            "PROFILE_WARN_AFFAIR_NAME: nom d'affaire connu (" + ", ".join(sorted(hits)[:5]) + ")"
        )
    for pat in _SECRET_PATTERNS:
        if pat.search(blob):
            warnings.append("PROFILE_WARN_SECRET: motif sensible")
            break
    return warnings


def warnings_for_operations(operations: list[dict]) -> list[str]:
    rows: list[str] = []
    seen: set[str] = set()
    for op in operations or []:
        if op.get("op") == "add":
            entry = op.get("entry") or {}
            stmt = entry.get("statement") or ""
            for w in scan_text_warnings(stmt):
                if w not in seen:
                    seen.add(w)
                    rows.append(w)
        elif op.get("op") == "update" and op.get("statement"):
            for w in scan_text_warnings(str(op["statement"])):
                if w not in seen:
                    seen.add(w)
                    rows.append(w)
        elif op.get("op") == "delete" and op.get("statement"):
            continue
    return rows
