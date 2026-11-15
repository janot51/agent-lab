from __future__ import annotations

import json
import os
import re
import unicodedata
from typing import Any, Iterable

from scripts.personal_memory.affair_registry import (
    affair_names_diagnostic,
    known_affair_name_tokens,
)
from scripts.personal_memory.canon import nfc
from scripts.personal_memory.errors import CodedMemoryError
from scripts.personal_memory.workspace import under_lab_project

# extracts/ et output/ sont des dossiers d'affaire. sources/ seulement
# s'il est suivi d'un fichier (extension) ou d'un sous-dossier, pas le mot
# « sources/références ».
_AFFAIR_REL = re.compile(
    r"(?:^|[\s\"'(\[])(?:extracts|output)[/\\]\S+"
    # sources/chemin (ascii) ; pas « sources/références ».
    r"|(?:^|[\s\"'(\[])sources[/\\][A-Za-z0-9._\-]+(?![\wÀ-ÖØ-öø-ÿ])",
    re.I,
)
_AFFAIR_MARKERS = re.compile(
    r"(?:^|[\s\"'(\[])(?:[\w.-]+[/\\])+(?:NOTES\.md|AGENTS\.md)"
    r"|(?:^|[\s\"'(\[])\.\.[/\\]"
    r"|(?:^|[\s\"'(\[])\.[/\\](?:extracts|sources|output)"
    r"|#page:"
    r"|[/\\]\.\.[/\\]"
    r"|(?:^|[\s\"'(])~/[^\s]+",
    re.I,
)
_SEGMENT_DIR = re.compile(
    r"(?:^|[\s\"'(\[/\\])(?:extracts|output)[/\\]\S+"
    r"|(?:^|[\s\"'(\[/\\])sources[/\\][A-Za-z0-9._\-]+(?![\wÀ-ÖØ-öø-ÿ])",
    re.I,
)
_STRONG_IN_URL = re.compile(
    r"(?:NOTES|AGENTS)\.md|#page:|[/\\]\.\.[/\\]",
    re.I,
)
_UNC = re.compile(r"\\\\[^\s\\]+\\[^\s]+")
_REL_HOME = re.compile(
    r"(?:^|[\s\"'(\[])(?:Users|home)[/\\]\S+",
    re.I,
)
_WIN_ABS = re.compile(r"\b[A-Za-z]:[/\\]\S+")
_UNIX_ABS = re.compile(
    r"/(?:home|Users|mnt|srv|data|var|opt|private|tmp)/\S+",
    re.I,
)
_URL = re.compile(r"https?://\S+", re.I)

_LETTERS = (
    "un|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|"
    "quatorze|quinze|seize|vingt|trente|quarante|cinquante|cent"
)
_UNIT_WORD = (
    r"milliwatts?|kilowatts?|megawatts?|watts?"
    r"|millivolts?|kilovolts?|volts?"
    r"|ampères?|amperes?"
    r"|millisecondes?|secondes?"
    r"|gigahertz|mégahertz|megahertz|kilohertz"
    r"|euros?"
    r"|kWh|mW|kW|kV|mV|mA|mK|GHz|MHz|kHz|dBm|dB"
    r"|°C|degC|EUR|k€|€|%|kg|mm|cm|ms|µs|μs|bars?|ohms?|Ω|Go|To|Mo|tr/min"
    r"|Hz"
)
# Unité d'une lettre : seulement après un chiffre, pas après « un » ou « deux ».
_UNIT_LETTER = r"W|V|A|K|N|s"
_NUM_DIGIT = (
    r"(?:"
    r"\d{1,3}(?:[\s\u00a0]\d{3})+(?:[.,]\d+)?"
    r"|\d+(?:[.,]\d+)?"
    r")"
)
_NUM_LETTER = rf"(?:{_LETTERS})"
# (?<![\w.,]) devant le nombre : 3W, 0.5W collés. (?!\w) après l'unité.
_MEASURE_WITH_UNIT = re.compile(
    rf"(?<![\w.,]){_NUM_DIGIT}\s*(?:{_UNIT_WORD}|{_UNIT_LETTER})(?!\w)"
    rf"|(?<![\w.,]){_NUM_LETTER}\s*(?:{_UNIT_WORD})(?!\w)",
    re.I,
)

_SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9]{8,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{10,}\b", re.I),
    re.compile(r"(?i)(api[_-]?key|password|secret)\s*[=:]\s*\S+"),
    re.compile(r"(?i)\bmot de passe\s*:"),
    re.compile(r"(?i)\btoken\s*="),
    re.compile(r"\bxoxb-[A-Za-z0-9-]{8,}"),
    re.compile(r"\bglpat-[A-Za-z0-9\-_]{8,}"),
    re.compile(r"\bAIza[0-9A-Za-z\-_]{8,}"),
)

_TOKEN = re.compile(r"[\wÀ-ÖØ-öø-ÿ]+", re.UNICODE)

REVIEW_ID_PREFIX = "review-demo-"


def is_review_id(token: str) -> bool:
    return (token or "").strip().startswith(REVIEW_ID_PREFIX)


def _fold_accents(text: str) -> str:
    raw = nfc(text).replace("ı", "i").replace("İ", "I")
    nfd = unicodedata.normalize("NFKD", raw)
    folded = "".join(c for c in nfd if not unicodedata.combining(c)).casefold()
    # 0rion facultatif : le zéro se lit comme o pour les noms seulement.
    return folded.replace("0", "o")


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
    folded = _fold_accents(text)
    hits: list[str] = []
    for name in names:
        if not name:
            continue
        needle = _fold_accents(name)
        if len(needle) < 2:
            continue
        pattern = re.compile(rf"(?<!\w){re.escape(needle)}s?(?!\w)")
        if pattern.search(folded):
            hits.append(name)
    return hits


def _format_known_affair_hits(hits: Iterable[str]) -> str:
    return ", ".join(sorted(hits)[:5])


def _raise(code: str, message: str) -> None:
    raise CodedMemoryError(code, message)


def _scan_affair_paths(text: str) -> bool:
    raw = (text or "").strip()
    if not raw:
        return False
    # Ces marqueurs restent des chemins même au milieu d'une URL.
    if _STRONG_IN_URL.search(raw) or _UNC.search(raw):
        return True
    blob = _URL.sub(" ", raw)
    if _AFFAIR_REL.search(blob) or _SEGMENT_DIR.search(blob):
        return True
    if _AFFAIR_MARKERS.search(blob):
        return True
    if _WIN_ABS.search(blob) or _UNIX_ABS.search(blob) or _REL_HOME.search(blob):
        return True
    return False


def check_affair_path_fields(*parts: str) -> None:
    for part in parts:
        text = (part or "").strip()
        if text and _scan_affair_paths(text):
            _raise(
                "PROFILE_GUARD_AFFAIR_PATH",
                "contenu ou chemin d'affaire interdit ; "
                "noter le fait dans NOTES.md de l'affaire via agent_lab_doc",
            )


def _mcp_registry_blind(via_mcp: bool) -> bool:
    """MCP sans projet .agent-lab ou sans aucun nom connu : on ne peut pas trier."""
    if not via_mcp:
        return False
    if not under_lab_project():
        return True
    return not known_affair_name_tokens()


def lesson_required(
    origin: dict[str, Any] | None,
    *,
    via_mcp: bool = False,
    trusted_human: bool = False,
) -> bool:
    """Leçon exigée pour un agent. Seul trusted_human, posé par le contrôleur, en dispense."""
    origin = origin or {}
    if (
        trusted_human
        and not via_mcp
        and origin.get("mode") == "declared"
        and origin.get("actor") == "user"
    ):
        return False
    if _mcp_registry_blind(via_mcp):
        return True
    if not under_lab_project():
        return False
    return True


def check_profile_statement(
    statement: str,
    *,
    kind: str,
    extra_text: str = "",
    source_sentence: str | None = None,
    origin: dict[str, Any] | None = None,
    via_mcp: bool = False,
    trusted_human: bool = False,
    enforce_lesson: bool = False,
    strict_measure: bool = False,
) -> None:
    """Refuse les faits d'affaire. Une mesure seule, sans nom ni chemin, n'est qu'un avertissement."""
    if via_mcp and origin:
        if origin.get("mode") == "declared" and origin.get("actor") == "user":
            _raise(
                "PROFILE_GUARD_ORIGIN_FORGED",
                "seul le contrôleur humain peut marquer origin declared/user",
            )
    blob = " ".join(x for x in (statement, extra_text) if x).strip()
    check_affair_path_fields(statement, extra_text)
    for pat in _SECRET_PATTERNS:
        if pat.search(blob):
            _raise(
                "PROFILE_GUARD_SECRET",
                "contenu sensible détecté ; ne pas mettre au profil global",
            )
    names = known_affair_name_tokens()
    hits = _affair_names_in_text(blob, names)
    if hits:
        _raise(
            "PROFILE_GUARD_AFFAIR_NAME",
            "nom d'affaire connu détecté ("
            + _format_known_affair_hits(hits)
            + ") ; consigner dans NOTES.md via agent_lab_doc",
        )
    if _MEASURE_WITH_UNIT.search(blob) and (
        strict_measure or _mcp_registry_blind(via_mcp) or _scan_affair_paths(blob)
    ):
        _raise(
            "PROFILE_GUARD_BUSINESS_FACT",
            "mesure ou valeur d'affaire détectée ; consigner dans NOTES.md via agent_lab_doc",
        )
    if (
        _trusted_declare(origin, via_mcp=via_mcp, trusted_human=trusted_human)
        and kind == "preference"
        and (enforce_lesson or (source_sentence or "").strip())
    ):
        if (source_sentence or "").strip() and _declared_copy_allowed(
            statement, source_sentence
        ):
            return
        if _que_after_marker_or_verb(statement):
            _raise(
                "PROFILE_GUARD_LESSON_OVERLAP",
                "déclaration refusée : « que » ou « qu' » suit le marqueur. "
                "Par exemple : « je préfère être tutoyé », « je veux bien qu'on… ».",
            )
        _raise(
            "PROFILE_GUARD_LESSON_OVERLAP",
            "déclaration refusée : la phrase doit être la préférence tapée, "
            "sans « que » juste après le marqueur ou après noter/dire",
        )
    if enforce_lesson and lesson_required(
        origin, via_mcp=via_mcp, trusted_human=trusted_human
    ):
        if not (source_sentence or "").strip():
            _raise(
                "PROFILE_GUARD_LESSON_REQUIRED",
                "source_sentence requise pour une proposition d'agent (projet .agent-lab, ou appel MCP sans projet ou sans registre de noms)",
            )
        validate_lesson_not_fact(
            statement,
            source_sentence.strip(),
            affair_names=names,
            allow_overlap=False,
        )
    elif (source_sentence or "").strip() and kind in {"observation", "preference"}:
        validate_lesson_not_fact(
            statement,
            source_sentence.strip(),
            affair_names=names,
            allow_overlap=False,
        )


_PREF_STARTS = (
    "je prefere",
    "je veux",
    "je n'aime pas",
    "j'aimerais bien",
    "j'aimerais",
    "j'aime",
    "retiens que je",
    "j'ai besoin",
)


def _preference_marker(source: str) -> bool:
    """La source commence par une préférence de première personne."""
    folded = _pref_folded(source)
    return any(folded.startswith(marker) for marker in _PREF_STARTS)


def _norm_spaces(text: str) -> str:
    return " ".join((text or "").split())


def _pref_folded(text: str) -> str:
    folded = _fold_accents(_norm_spaces(text))
    for ch in ("’", "‘", "`", "´"):
        folded = folded.replace(ch, "'")
    return folded


def _matched_marker(folded: str) -> str | None:
    for marker in sorted(_PREF_STARTS, key=len, reverse=True):
        if folded.startswith(marker):
            return marker
    return None


def _rest_after_marker(folded: str) -> str | None:
    marker = _matched_marker(folded)
    if marker is None:
        return None
    return folded[len(marker) :].lstrip()


def _que_after_marker_or_verb(text: str) -> bool:
    """« que » ou « qu' » juste après le marqueur, ou après noter/dire.

    « j'aimerais bien » se comporte comme « je veux bien » : le mot bien
    sépare le souhait de « qu' ».
    """
    folded = _pref_folded(text)
    marker = _matched_marker(folded)
    if marker is None:
        return False
    rest = folded[len(marker) :].lstrip()
    glued = (
        rest == "que"
        or rest.startswith("que ")
        or rest.startswith("que,")
        or rest.startswith("qu'")
    )
    if glued and not marker.endswith(" bien"):
        return True
    return re.search(r"(?<!\w)(?:noter|dire)\s+qu(?:e\b|')", rest) is not None


def _trusted_declare(
    origin: dict[str, Any] | None,
    *,
    via_mcp: bool,
    trusted_human: bool,
) -> bool:
    if via_mcp or not trusted_human:
        return False
    origin = origin or {}
    return origin.get("mode") == "declared" and origin.get("actor") == "user"


def _declared_copy_allowed(statement: str, source: str) -> bool:
    """Recopie du canal humain : phrase tapée, marqueur, sans fait introduit par que."""
    if _norm_spaces(statement) != _norm_spaces(source):
        return False
    if not _preference_marker(statement):
        return False
    if _que_after_marker_or_verb(statement):
        return False
    if _scan_affair_paths(statement):
        return False
    if _affair_names_in_text(statement, known_affair_name_tokens()):
        return False
    return True


def validate_lesson_not_fact(
    lesson: str,
    source_sentence: str,
    *,
    affair_names: frozenset[str] | None = None,
    allow_overlap: bool = False,
) -> None:
    names = affair_names if affair_names is not None else known_affair_name_tokens()
    if not allow_overlap:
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


_KEPT_FORMAT = frozenset({"\u200d", "\u00ad"})
_ALLOWED_WHITESPACE = frozenset("\n\r\t")


def _control_char_rejected(text: str, *, allow_whitespace: bool = False) -> bool:
    """Cc, Cf hors U+200D et U+00AD, et la plage C1.

    Hors énoncé et hors id, \\n, \\r et \\t restent admis. Ils sont échappés
    à l'affichage.
    """
    import unicodedata

    for ch in text or "":
        if allow_whitespace and ch in _ALLOWED_WHITESPACE:
            continue
        if 0x80 <= ord(ch) <= 0x9F:
            return True
        if ch in _KEPT_FORMAT:
            continue
        if unicodedata.category(ch) in {"Cc", "Cf"}:
            return True
    return False


def _strip_leading_bom(entry: dict[str, Any]) -> None:
    """U+FEFF en tête de champ est retiré, pas refusé."""

    def _strip(value: object) -> object:
        if isinstance(value, str):
            return value.lstrip("\ufeff")
        return value

    for key in ("id", "statement", "domain", "context_summary"):
        if key in entry:
            entry[key] = _strip(entry.get(key))
    epistemic = entry.get("epistemic")
    if isinstance(epistemic, dict) and "reason" in epistemic:
        epistemic["reason"] = _strip(epistemic.get("reason"))
    for evidence in entry.get("evidence") or []:
        if isinstance(evidence, dict) and "summary" in evidence:
            evidence["summary"] = _strip(evidence.get("summary"))


def _text_fields(entry: dict[str, Any]) -> list[str]:
    fields = [
        str(entry.get("statement") or ""),
        str(entry.get("domain") or ""),
        str(entry.get("context_summary") or ""),
    ]
    epistemic = entry.get("epistemic")
    if isinstance(epistemic, dict):
        fields.append(str(epistemic.get("reason") or ""))
    for evidence in entry.get("evidence") or []:
        if isinstance(evidence, dict):
            fields.append(str(evidence.get("summary") or ""))
    return fields


def _meta_strings(entry: dict[str, Any]) -> list[str]:
    rows: list[str] = []
    for key in ("id", "domain", "context_summary"):
        if entry.get(key):
            rows.append(str(entry[key]))
    epi = entry.get("epistemic") or {}
    if isinstance(epi, dict) and epi.get("reason"):
        rows.append(str(epi["reason"]))
    for ev in entry.get("evidence") or []:
        if isinstance(ev, dict) and ev.get("summary"):
            rows.append(str(ev["summary"]))
    return rows


def guard_entry(
    entry: dict[str, Any],
    *,
    source_sentence: str | None = None,
    via_mcp: bool = False,
    trusted_human: bool = False,
    enforce_lesson: bool = False,
) -> None:
    """Contrôle le statement (mesure seule = avertissement) et les champs texte annexes."""
    _strip_leading_bom(entry)
    if _control_char_rejected(str(entry.get("statement") or "")) or _control_char_rejected(
        str(entry.get("id") or "")
    ):
        _raise(
            "PROFILE_GUARD_CONTROL",
            "caractère de contrôle interdit dans le profil",
        )
    annexes = _text_fields(entry)[1:]
    for text in annexes:
        if _control_char_rejected(text, allow_whitespace=True):
            _raise(
                "PROFILE_GUARD_CONTROL",
                "caractère de contrôle interdit dans le profil",
            )
    kind = str(entry.get("kind") or "preference")
    origin = entry.get("origin") if isinstance(entry.get("origin"), dict) else None
    check_profile_statement(
        str(entry.get("statement") or ""),
        kind=kind,
        extra_text="",
        source_sentence=None,
        origin=origin,
        via_mcp=via_mcp,
        trusted_human=trusted_human,
        enforce_lesson=False,
        strict_measure=False,
    )
    for text in _meta_strings(entry):
        check_profile_statement(
            text,
            kind=kind,
            strict_measure=True,
            enforce_lesson=False,
            via_mcp=via_mcp,
        )
    if enforce_lesson or (source_sentence or "").strip():
        check_profile_statement(
            str(entry.get("statement") or ""),
            kind=kind,
            source_sentence=source_sentence,
            origin=origin,
            via_mcp=via_mcp,
            trusted_human=trusted_human,
            enforce_lesson=enforce_lesson,
            strict_measure=False,
        )


def validate_import_document(document: dict[str, Any]) -> None:
    """Refuse un import dont une entrée viole le garde-fou. Une mesure seule ne bloque pas."""
    blocked: list[dict[str, str]] = []
    for entry in document.get("entries") or []:
        if not isinstance(entry, dict):
            continue
        try:
            guard_entry(entry, enforce_lesson=False)
        except CodedMemoryError as exc:
            blocked.append({"id": str(entry.get("id", "")), "code": exc.code})
    if blocked:
        _raise(
            "IMPORT_GUARD_BLOCKED",
            "import refusé : " + json.dumps(blocked, ensure_ascii=False),
        )


def scan_text_warnings(text: str) -> list[str]:
    warnings: list[str] = []
    blob = (text or "").strip()
    if not blob:
        return warnings
    if _scan_affair_paths(blob):
        warnings.append("PROFILE_WARN_AFFAIR_PATH: chemin ou artefact d'affaire")
    if _MEASURE_WITH_UNIT.search(blob):
        warnings.append("PROFILE_WARN_MEASURE: valeur avec unité détectée")
    hits = _affair_names_in_text(blob, known_affair_name_tokens())
    if hits:
        warnings.append(
            "PROFILE_WARN_AFFAIR_NAME: nom d'affaire connu ("
            + _format_known_affair_hits(hits)
            + ")"
        )
    for pat in _SECRET_PATTERNS:
        if pat.search(blob):
            warnings.append("PROFILE_WARN_SECRET: motif sensible")
            break
    return warnings


def global_profile_warnings() -> list[str]:
    diag = affair_names_diagnostic()
    if diag.warning:
        return [diag.warning]
    return []


def warnings_for_operations(operations: list[dict]) -> list[str]:
    rows: list[str] = []
    seen: set[str] = set()
    for w in global_profile_warnings():
        if w not in seen:
            seen.add(w)
            rows.append(w)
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
    return rows
