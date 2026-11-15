#!/usr/bin/env python3
"""
agent-lab :: check_citations.py  v1.0.0

Controle mecanique, en lecture seule, d'un brouillon contre extracts/.

Pour chaque citation `extracts/<fichier>.md#page:N` (ou `../extracts/…` depuis
output/), le nombre colle a la citation doit figurer sur cette page. Un facteur
1000 (612 ecrit la ou la page porte 0,612) est un echec : on compare la valeur,
pas un ordre de grandeur. Une conversion SI se place apres la citation et n'est
pas recontrolee ici. Si le meta de l'extrait a des numbers pour cette page,
le nombre doit aussi egaler un span PDF (0,65 == 0.65). Sans ce champ, ou
sans entree pour la page, le controle reste textuel. Une citation `extracts/mail/….md#mail` n'a pas de page :
le nombre colle est un avertissement MAIL, memoire ou piece, jamais une mesure.
Une citation `extracts/….annot.md` sans fragment est un avertissement ANNOT :
le nombre colle a la ligne, commentaire de revue, jamais une mesure. Un chiffre
sur une autre ligne reste SANS_CITATION. Pas de fragment #annot.
Provenances externes : [Wn] est un avertissement WEB (source externe a confirmer,
URL rappelée depuis ## References externes). [MODELE] ou [MODÈLE] est un
avertissement MODELE (connaissance du modele a confirmer). Les [Wn] sans
definition valide dans ## References externes declenchent WEB_REF. Seul le
premier titre de niveau 2 « ## References externes » (visible, hors fences)
ouvre la section ; une definition Wn jamais citee [Wn] dans le corps declenche
un avertissement WEB_REF. Sur une ligne de definition Wn. sans citation REF,
les nombres restants apres retrait de l'URL et de la date sont des avertissements
WEB (pas SANS_CITATION). Les autres lignes de la section suivent le controle
habituel.
Une citation analysis/<script>.py#calcul ou ../analysis/<script>.py#calcul est un avertissement CALCUL :
le script doit exister, le nombre n'est pas relu sur une page.

Usage
-----
  check_citations.py --file output/note.md --root .
  check_citations.py --file NOTES.md --json

Codes de sortie
---------------
  0 nombres retrouves (avertissements possibles : vlm, wiki, mail, conclusion)
  1 a reprendre (fichier, page, nombre absent, valeur sans citation)
    La ligne lies=N/M est informative : elle ne change pas ce code.
  2 usage (pas output/*.md ni NOTES.md)
  3 fichier ou repertoire introuvable
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VERSION = "1.0.0"

NUM_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?")
ANCHOR_RE = re.compile(
    r"<!--\s*page:(?P<page>\d+)\s+method:(?P<method>\w+)(?P<rest>[^>]*)-->"
)
# `)` reste autorisé : des noms ECSS portent des parenthèses
# (`Rev.1(15February2017).pdf.md`). Un blanc dans le chemin n'est admis qu'entre
# crochets. Le `#page:` ou `#mail` borne la citation.
_CITE_PATH = r"(?:\.\./|\.\.\\)?extracts[/\\]"
_CITE_TIGHT = r"[^\s\]>\"']+?\.md"
_CITE_BRACKET = r"[^\]\r\n]+?\.md"
CITE_RE_BRACKET = re.compile(
    rf"(?<=\[)(?P<path>{_CITE_PATH}{_CITE_BRACKET})#page:(?P<page>\d+)(?=\])",
    re.IGNORECASE,
)
CITE_RE = re.compile(
    rf"(?P<path>{_CITE_PATH}{_CITE_TIGHT})#page:(?P<page>\d+)",
    re.IGNORECASE,
)
ANNOT_CITE_RE_BRACKET = re.compile(
    rf"(?<=\[)(?P<path>{_CITE_PATH}[^\]\r\n]+?\.annot\.md)(?=\])",
    re.IGNORECASE,
)
ANNOT_CITE_RE = re.compile(
    rf"(?P<path>{_CITE_PATH}[^\s\]>\"']+?\.annot\.md)(?![\w#])",
    re.IGNORECASE,
)
MAIL_CITE_RE_BRACKET = re.compile(
    rf"(?<=\[)(?P<path>{_CITE_PATH}mail[/\\][^\]\r\n]+?\.md)#mail\b(?=\])",
    re.IGNORECASE,
)
MAIL_CITE_RE = re.compile(
    rf"(?P<path>{_CITE_PATH}mail[/\\][^\s\]>\"']+?\.md)#mail\b",
    re.IGNORECASE,
)
MSG_CITE_RE_BRACKET = re.compile(
    rf"(?<=\[)(?P<path>{_CITE_PATH}[^\]\r\n]+?\.msg\.md)#mail\b(?=\])",
    re.IGNORECASE,
)
MSG_CITE_RE = re.compile(
    rf"(?P<path>{_CITE_PATH}[^\s\]>\"']+?\.msg\.md)#mail\b",
    re.IGNORECASE,
)
SOURCE_CITE_RE_BRACKET = re.compile(
    rf"(?<=\[)(?P<path>(?:\.\./|\.\.\\)?sources[/\\][^\]\r\n]+)#page:(?P<page>\d+)(?=\])",
    re.IGNORECASE,
)
SOURCE_CITE_RE = re.compile(
    rf"(?P<path>(?:\.\./|\.\.\\)?sources[/\\][^\s\]>\"']+)#page:(?P<page>\d+)",
    re.IGNORECASE,
)
ANALYSIS_CITE_RE_BRACKET = re.compile(
    rf"(?<=\[)(?P<path>(?:\.\./|\.\.\\)?analysis[/\\][^\]\r\n]+?\.py)#calcul\b(?=\])",
    re.IGNORECASE,
)
ANALYSIS_CITE_RE = re.compile(
    rf"(?P<path>(?:\.\./|\.\.\\)?analysis[/\\][^\s\]>\"']+?\.py)#calcul\b",
    re.IGNORECASE,
)
WEB_LABEL_RE = re.compile(r"\[W(\d+)\]", re.IGNORECASE)
MODELE_LABEL_RE = re.compile(r"\[(?:MODÈLE|MODELE)\]", re.IGNORECASE)
REF_EXTERNES_HEADING_RE = re.compile(
    r"^##\s+R[eé]f[eé]rences\s+externes\s*$",
    re.IGNORECASE,
)
HEADING_LTE2_RE = re.compile(r"^#{1,2}\s+\S")
WEB_DEF_HEAD_RE = re.compile(r"^W(\d+)\.\s+", re.IGNORECASE)
HTTP_URL_RE = re.compile(r"https?://\S+")
CONSULTE_LE_RE = re.compile(
    r"consult[eé]\s+le\s+(?P<date>\d{4}-\d{2}-\d{2})",
    re.IGNORECASE,
)

_CITE_MATCHERS: tuple[re.Pattern[str], ...] = (
    CITE_RE_BRACKET,
    CITE_RE,
    SOURCE_CITE_RE_BRACKET,
    SOURCE_CITE_RE,
    ANNOT_CITE_RE_BRACKET,
    ANNOT_CITE_RE,
    MAIL_CITE_RE_BRACKET,
    MAIL_CITE_RE,
    MSG_CITE_RE_BRACKET,
    MSG_CITE_RE,
    ANALYSIS_CITE_RE_BRACKET,
    ANALYSIS_CITE_RE,
)


def format_cite(rel: str, page: int) -> str:
    path = rel.replace("\\", "/").lstrip("./")
    return f"[{path}#page:{page}]"
FENCE_RE = re.compile(r"^\s*```")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{3,}")

# Plus long d'abord : « mA » avant « m » et « A ».
UNITS: tuple[str, ...] = tuple(
    sorted(
        {
            "pA", "nA", "µA", "μA", "uA", "mA", "kA", "A",
            "nV", "µV", "μV", "uV", "mV", "kV", "V",
            "pW", "nW", "µW", "μW", "uW", "mW", "kW", "W",
            "nm", "µm", "μm", "um", "mm", "cm", "km",
            "µg", "μg", "ug", "mg", "kg", "g",
            "GHz", "MHz", "kHz", "Hz",
            "°C", "℃", "K",
            "Ω", "ohm", "Ohms",
            "%", "dB", "dBm",
            "ns", "µs", "μs", "us", "ms", "s",
            "MPa", "kPa", "Pa", "mbar", "bar",
            "lm", "lx",
            "A/W", "W/A", "V/W", "W/V", "pW/rtHz", "W/Hz",
        },
        key=len,
        reverse=True,
    )
)

WEAK_METHODS = {"vlm", "ocr", "none"}


@dataclass
class Finding:
    level: str  # ok | violation | warning
    code: str
    path: str
    message: str
    line: int = 0
    value: str = ""

    def as_dict(self) -> dict[str, str | int]:
        return {
            "level": self.level,
            "code": self.code,
            "path": self.path,
            "line": self.line,
            "value": self.value,
            "message": self.message,
        }


@dataclass
class LineAnchor:
    kind: str  # cite | web | modele
    start: int
    end: int
    match: re.Match[str] | None = None
    web_id: str = ""


@dataclass
class WebDefinitions:
    definitions: dict[str, str]
    definition_lines: dict[str, int]
    section_bounds: tuple[int, int] | None
    ref_findings: list[Finding]


@dataclass
class Report:
    file: str
    findings: list[Finding] = field(default_factory=list)

    @property
    def violations(self) -> list[Finding]:
        return [f for f in self.findings if f.level == "violation"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.level == "warning"]


def canon(raw: str) -> str | None:
    tok = (
        raw.replace(" ", "")
        .replace("\u00a0", "")
        .replace("\u202f", "")
        .replace(",", ".")
        .lstrip("+")
    )
    try:
        return f"{float(tok):.6g}"
    except ValueError:
        return None


def is_decimal(raw: str) -> bool:
    return bool(re.search(r"[.,]\d", raw))


def has_unit_after(text: str, end: int) -> bool:
    rest = text[end:].lstrip(" \t\u00a0\u202f")
    for unit in UNITS:
        if not rest.startswith(unit):
            continue
        after = rest[len(unit) : len(unit) + 1]
        if after == "" or not after.isalnum():
            return True
    return False


def is_list_marker(text: str, match: re.Match[str]) -> bool:
    if is_decimal(match.group(0)):
        return False
    if text[: match.start()].strip() != "":
        return False
    return bool(re.match(r"\.(?!\d)", text[match.end() :]))


_IDENT_CHARS = set(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_./-"
)


def number_in_identifier(text: str, match: re.Match[str]) -> bool:
    """Vrai si le match est un segment d'un identifiant (ex. -10 dans ECSS-M-ST-10)."""
    start, end = match.start(), match.end()
    left = start
    while left > 0 and text[left - 1] in _IDENT_CHARS:
        left -= 1
    right = end
    while right < len(text) and text[right] in _IDENT_CHARS:
        right += 1
    token = text[left:right]
    return bool(token) and any(ch.isalpha() for ch in token)


def claim_numbers(text: str, table: bool) -> list[tuple[str, str]]:
    """(texte brut, valeur canonique) des nombres qui sont des affirmations."""
    found: list[tuple[str, str]] = []
    for match in NUM_RE.finditer(text):
        raw = match.group(0)
        if is_list_marker(text, match):
            continue
        if number_in_identifier(text, match):
            continue
        value = canon(raw)
        if value is None:
            continue
        if table or is_decimal(raw) or has_unit_after(text, match.end()):
            found.append((raw, value))
    return found


def page_numbers(body: str, disputed: str) -> set[str]:
    blob = body if not disputed else f"{body}\n{disputed}"
    values: set[str] = set()
    for raw in NUM_RE.findall(blob):
        value = canon(raw)
        if value is not None:
            values.add(value)
    return values


def split_pages(text: str) -> dict[int, dict[str, str | set[str]]]:
    matches = list(ANCHOR_RE.finditer(text))
    pages: dict[int, dict[str, str | set[str]]] = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        rest = match.group("rest") or ""
        disputed_match = re.search(r"vlm_disputed:([^\s>]*)", rest)
        disputed = disputed_match.group(1) if disputed_match else ""
        body = text[match.end() : end]
        pages[int(match.group("page"))] = {
            "method": match.group("method"),
            "disputed": disputed,
            "numbers": page_numbers(body, disputed),
        }
    return pages


def extract_meta_path(extract: Path) -> Path:
    stem = extract.name[:-3] if extract.name.endswith(".md") else extract.name
    return extract.with_name(stem + ".meta.json")


def span_values(payload: dict[str, Any] | None, page_no: int) -> set[str] | None:
    """Valeurs canon des spans PDF de cette page.

    None si le meta n'a pas de numbers pour la page : le contrôle reste textuel.
    """
    if not isinstance(payload, dict) or "numbers" not in payload:
        return None
    entries = payload.get("numbers")
    if not isinstance(entries, list):
        return None
    values: set[str] = set()
    seen = False
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("page") != page_no:
            continue
        if entry.get("origin") != "pdf" or entry.get("method") != "native":
            continue
        bbox = entry.get("bbox")
        if not isinstance(bbox, list) or len(bbox) != 4:
            continue
        seen = True
        value = canon(str(entry.get("text") or ""))
        if value is not None:
            values.add(value)
    if not seen:
        return None
    return values


def resolve_under_root(root: Path, raw: str) -> Path | None:
    rel = raw.replace("\\", "/").strip()
    if rel.startswith("../"):
        rel = rel[3:]
    rel = rel.lstrip("/")
    if rel.startswith("sources/"):
        rel = "extracts/" + rel[len("sources/") :] + ".md"
    if not rel.startswith("extracts/") or not rel.endswith(".md"):
        return None
    if any(part == ".." for part in rel.split("/")):
        return None
    path = (root / rel).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        return None
    return path


def resolve_analysis_script(root: Path, raw: str) -> Path | None:
    rel = raw.replace("\\", "/").strip()
    if rel.startswith("../"):
        rel = rel[3:]
    rel = rel.lstrip("/")
    if any(part == ".." for part in rel.split("/")):
        return None
    if not rel.startswith("analysis/") or not rel.endswith(".py"):
        return None
    path = (root / rel).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        return None
    return path


def draft_path(root: Path, file_arg: str) -> tuple[Path | None, str]:
    raw = Path(file_arg)
    path = raw if raw.is_absolute() else root / raw
    try:
        path = path.resolve()
        rel = path.relative_to(root.resolve())
    except (OSError, ValueError):
        return None, "hors de l'affaire"
    rel_s = rel.as_posix()
    if path.suffix.lower() != ".md":
        return None, "le controle vise un fichier .md"
    if rel_s != "NOTES.md" and not rel_s.startswith("output/"):
        return None, "le controle vise output/*.md ou NOTES.md"
    return path, rel_s


def strip_front_matter(text: str) -> str:
    if not text.startswith("---"):
        return text
    end = text.find("\n---", 3)
    if end == -1:
        return text
    # Conserve les sauts de ligne pour que les numeros de ligne restent vrais.
    head = text[: end + 4]
    return ("\n" * head.count("\n")) + text[end + 4 :]


def visible_lines(text: str) -> list[tuple[int, str]]:
    """Lignes hors front matter et hors blocs ```."""
    text = strip_front_matter(text)
    lines = text.splitlines()
    visible: list[tuple[int, str]] = []
    fenced = False
    for number, line in enumerate(lines, start=1):
        if FENCE_RE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        if line.strip():
            visible.append((number, line))
    return visible


def is_table_row(line: str) -> bool:
    stripped = line.strip()
    if not stripped.startswith("|"):
        return False
    return TABLE_SEP_RE.match(stripped) is None


def citations_in(line: str) -> list[re.Match[str]]:
    found = [match for pattern in _CITE_MATCHERS for match in pattern.finditer(line)]
    found.sort(key=lambda match: match.start())
    # Deux motifs peuvent se chevaucher si un chemin est mal forme : on garde
    # le premier et on saute ceux qui commencent dans son emprise.
    kept: list[re.Match[str]] = []
    cursor = -1
    for match in found:
        if match.start() < cursor:
            continue
        kept.append(match)
        cursor = match.end()
    return kept


def line_anchors(line: str) -> list[LineAnchor]:
    anchors: list[LineAnchor] = []
    for match in citations_in(line):
        anchors.append(
            LineAnchor(kind="cite", start=match.start(), end=match.end(), match=match)
        )
    for match in WEB_LABEL_RE.finditer(line):
        anchors.append(
            LineAnchor(
                kind="web",
                start=match.start(),
                end=match.end(),
                web_id=f"W{match.group(1)}",
            )
        )
    for match in MODELE_LABEL_RE.finditer(line):
        anchors.append(
            LineAnchor(kind="modele", start=match.start(), end=match.end())
        )
    anchors.sort(key=lambda anchor: anchor.start)
    return anchors


def bind_anchors(
    line: str, anchors: list[LineAnchor], table: bool
) -> list[tuple[LineAnchor, list[tuple[str, str]]]]:
    bound: list[tuple[LineAnchor, list[tuple[str, str]]]] = []
    prev_end = 0
    for index, anchor in enumerate(anchors):
        before = claim_numbers(line[prev_end : anchor.start], table)
        if before:
            numbers = before
        elif index == len(anchors) - 1:
            numbers = claim_numbers(line[anchor.end :], table)
        else:
            numbers = []
        bound.append((anchor, numbers))
        prev_end = anchor.end
    return bound


def ref_externes_section_bounds(text: str) -> tuple[int, int] | None:
    """Bornes inclusives (numéros de ligne) via visible_lines, hors fences."""
    visible = visible_lines(text)
    start: int | None = None
    for line_no, line in visible:
        if REF_EXTERNES_HEADING_RE.match(line.strip()):
            start = line_no
            break
    if start is None:
        return None
    end = start
    for line_no, line in visible:
        if line_no <= start:
            continue
        if HEADING_LTE2_RE.match(line):
            break
        end = line_no
    return (start, end)


def line_in_ref_externes_section(
    line_no: int, bounds: tuple[int, int] | None
) -> bool:
    if bounds is None:
        return False
    start, end = bounds
    return start <= line_no <= end


def skip_ref_externes_definition_line(line: str) -> bool:
    stripped = line.strip()
    return bool(WEB_DEF_HEAD_RE.match(stripped)) and not citations_in(line)


def definition_line_claim_text(line: str) -> str:
    text = line.strip()
    text = HTTP_URL_RE.sub("", text)
    text = CONSULTE_LE_RE.sub("", text)
    return text


def web_warnings_on_definition_line(
    line_no: int,
    line: str,
    web_defs: dict[str, str],
) -> list[Finding]:
    stripped = line.strip()
    head = WEB_DEF_HEAD_RE.match(stripped)
    if not head:
        return []
    web_id = f"W{head.group(1)}"
    url = web_url_for(web_id, web_defs)
    findings: list[Finding] = []
    for raw, _value in claim_numbers(definition_line_claim_text(line), False):
        findings.append(
            Finding(
                level="warning",
                code="WEB",
                path=url,
                line=line_no,
                value=raw,
                message="source externe — à confirmer",
            )
        )
    return findings


def web_ref_on_definition_with_citation(
    line_no: int, line: str, file_path: str
) -> Finding | None:
    stripped = line.strip()
    head = WEB_DEF_HEAD_RE.match(stripped)
    if not head or not citations_in(line):
        return None
    web_id = f"W{head.group(1)}"
    return Finding(
        level="violation",
        code="WEB_REF",
        path=file_path,
        line=line_no,
        message=(
            f"{web_id} : la definition References externes ne doit pas "
            "porter de citation extracts/"
        ),
    )


def parse_web_definitions(text: str, file_path: str) -> WebDefinitions:
    bounds = ref_externes_section_bounds(text)
    definitions: dict[str, str] = {}
    definition_lines: dict[str, int] = {}
    ref_findings: list[Finding] = []
    if bounds is None:
        return WebDefinitions(definitions, definition_lines, None, ref_findings)

    start, end = bounds
    seen_ids: set[str] = set()
    for line_no, line in visible_lines(text):
        if line_no <= start or line_no > end:
            continue
        stripped = line.strip()
        if not stripped:
            continue
        head = WEB_DEF_HEAD_RE.match(stripped)
        if not head:
            continue
        web_id = f"W{head.group(1)}"
        if web_id in seen_ids:
            ref_findings.append(
                Finding(
                    level="violation",
                    code="WEB_REF",
                    path=file_path,
                    line=line_no,
                    message=f"{web_id} defini deux fois dans References externes",
                )
            )
        seen_ids.add(web_id)
        url_match = HTTP_URL_RE.search(line)
        date_match = CONSULTE_LE_RE.search(line)
        url = url_match.group(0) if url_match else ""
        if not url or not date_match:
            ref_findings.append(
                Finding(
                    level="violation",
                    code="WEB_REF",
                    path=file_path,
                    line=line_no,
                    message=(
                        f"{web_id} : definition incomplete "
                        "(URL http(s):// et date consulte le AAAA-MM-JJ requises)"
                    ),
                )
            )
        elif url:
            try:
                host = urllib.parse.urlsplit(url).hostname or ""
            except ValueError:
                ref_findings.append(
                    Finding(
                        level="violation",
                        code="WEB_REF",
                        path=file_path,
                        line=line_no,
                        message=f"{web_id} : URL invalide, pas une source verifiable",
                    )
                )
            else:
                if _is_local_host(host):
                    ref_findings.append(
                        Finding(
                            level="violation",
                            code="WEB_REF",
                            path=file_path,
                            line=line_no,
                            message=f"{web_id} : URL locale, pas une source verifiable",
                        )
                    )
        definitions[web_id] = url
        definition_lines[web_id] = line_no
    return WebDefinitions(definitions, definition_lines, bounds, ref_findings)


def web_url_for(web_id: str, web_defs: dict[str, str]) -> str:
    url = web_defs.get(web_id, "")
    return url if url else "(URL non definie dans References externes)"


def _is_local_host(host: str) -> bool:
    host = host.rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        return bool(ip.is_loopback or ip.is_unspecified)
    except ValueError:
        pass
    return re.fullmatch(r"127(\.[0-9]*)+", host) is not None


def is_conclusion(extract: Path) -> bool:
    """Couche conclusion : NOTES ou output d'une autre affaire, a confirmer."""
    try:
        head = extract.read_text(encoding="utf-8", errors="replace")[:2048]
    except OSError:
        return False
    return re.search(r"(?m)^layer:\s*conclusion\s*$", head) is not None


def cite_label(match: re.Match[str]) -> str:
    path = match.group("path").replace("\\", "/")
    if path.startswith("../"):
        path = path[3:]
    if match.group(0).lower().endswith("#calcul"):
        return f"{path}#calcul"
    if path.lower().endswith(".annot.md") and not match.groupdict().get("page"):
        return path
    page = match.groupdict().get("page")
    if not page:
        return f"{path}#mail"
    if path.startswith("sources/"):
        path = "extracts/" + path[len("sources/") :] + ".md"
    return f"{path}#page:{page}"


def check(root: Path, file_arg: str) -> tuple[Report | None, int, str]:
    path, rel_or_error = draft_path(root, file_arg)
    if path is None:
        return None, 2, rel_or_error
    if not path.is_file():
        return None, 3, f"fichier introuvable : {rel_or_error}"

    report = Report(file=rel_or_error)
    text = path.read_text(encoding="utf-8", errors="replace")
    cache: dict[Path, dict[int, dict[str, str | set[str]]] | None] = {}
    metas: dict[Path, dict[str, Any] | None] = {}

    def pages_of(extract: Path) -> dict[int, dict[str, str | set[str]]] | None:
        if extract not in cache:
            if not extract.is_file():
                cache[extract] = None
            else:
                cache[extract] = split_pages(
                    extract.read_text(encoding="utf-8", errors="replace")
                )
        return cache[extract]

    def meta_of(extract: Path) -> dict[str, Any] | None:
        if extract not in metas:
            meta_path = extract_meta_path(extract)
            if not meta_path.is_file():
                metas[extract] = None
            else:
                try:
                    payload = json.loads(meta_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    metas[extract] = None
                else:
                    metas[extract] = payload if isinstance(payload, dict) else None
        return metas[extract]

    web_info = parse_web_definitions(text, rel_or_error)
    report.findings.extend(web_info.ref_findings)
    web_defs = web_info.definitions
    ref_bounds = web_info.section_bounds
    used_web_labels: set[str] = set()

    for line_no, line in visible_lines(text):
        if line_in_ref_externes_section(line_no, ref_bounds):
            cite_on_def = web_ref_on_definition_with_citation(
                line_no, line, rel_or_error
            )
            if cite_on_def is not None:
                report.findings.append(cite_on_def)
            if skip_ref_externes_definition_line(line):
                report.findings.extend(
                    web_warnings_on_definition_line(line_no, line, web_defs)
                )
                continue
        table = is_table_row(line)
        anchors = line_anchors(line)
        if not anchors:
            for raw, _value in claim_numbers(line, table):
                report.findings.append(
                    Finding(
                        level="violation",
                        code="SANS_CITATION",
                        path=rel_or_error,
                        line=line_no,
                        value=raw,
                        message="valeur sans citation extracts/…md#page:N",
                    )
                )
            continue

        bound = bind_anchors(line, anchors, table)

        for anchor, numbers in bound:
            if anchor.kind == "web":
                used_web_labels.add(anchor.web_id)
                url = web_url_for(anchor.web_id, web_defs)
                if anchor.web_id not in web_defs:
                    report.findings.append(
                        Finding(
                            level="violation",
                            code="WEB_REF",
                            path=rel_or_error,
                            line=line_no,
                            message=(
                                f"{anchor.web_id} absent de ## References externes "
                                f"— {url}"
                            ),
                        )
                    )
                if numbers:
                    for raw, _value in numbers:
                        report.findings.append(
                            Finding(
                                level="warning",
                                code="WEB",
                                path=url,
                                line=line_no,
                                value=raw,
                                message="source externe — à confirmer",
                            )
                        )
                else:
                    report.findings.append(
                        Finding(
                            level="warning",
                            code="WEB",
                            path=url,
                            line=line_no,
                            message="source externe — à confirmer",
                        )
                    )
                continue
            if anchor.kind == "modele":
                if numbers:
                    for raw, _value in numbers:
                        report.findings.append(
                            Finding(
                                level="warning",
                                code="MODELE",
                                path=rel_or_error,
                                line=line_no,
                                value=raw,
                                message="connaissance du modèle — à confirmer",
                            )
                        )
                else:
                    report.findings.append(
                        Finding(
                            level="warning",
                            code="MODELE",
                            path=rel_or_error,
                            line=line_no,
                            message="connaissance du modèle — à confirmer",
                        )
                    )
                continue

            match = anchor.match
            assert match is not None
            label = cite_label(match)
            if match.group(0).lower().endswith("#calcul"):
                script = resolve_analysis_script(root, match.group("path"))
                if script is None or not script.is_file():
                    report.findings.append(
                        Finding(
                            level="violation",
                            code="FICHIER",
                            path=label,
                            line=line_no,
                            message="script d'analyse introuvable",
                        )
                    )
                    continue
                if not numbers:
                    report.findings.append(
                        Finding(
                            level="warning",
                            code="SANS_VALEUR",
                            path=label,
                            line=line_no,
                            message="citation calcul sans nombre colle",
                        )
                    )
                    continue
                for raw, _value in numbers:
                    report.findings.append(
                        Finding(
                            level="warning",
                            code="CALCUL",
                            path=label,
                            line=line_no,
                            value=raw,
                            message="nombre calcule, pas une mesure de la page",
                        )
                    )
                continue
            raw_path = match.group("path").replace("\\", "/")
            if raw_path.lower().endswith(".annot.md") and not match.groupdict().get("page"):
                extract = resolve_under_root(root, match.group("path"))
                if extract is None or not extract.is_file():
                    report.findings.append(
                        Finding(
                            level="violation",
                            code="FICHIER",
                            path=label,
                            line=line_no,
                            message="commentaire introuvable",
                        )
                    )
                    continue
                for raw, _value in numbers:
                    report.findings.append(
                        Finding(
                            level="warning",
                            code="ANNOT",
                            path=label,
                            line=line_no,
                            value=raw,
                            message="commentaire de revue, pas une mesure",
                        )
                    )
                continue
            extract = resolve_under_root(root, match.group("path"))
            if not match.groupdict().get("page"):
                if extract is None or not extract.is_file():
                    report.findings.append(
                        Finding(
                            level="violation",
                            code="FICHIER",
                            path=label,
                            line=line_no,
                            message="extrait mail introuvable",
                        )
                    )
                    continue
                if not numbers:
                    report.findings.append(
                        Finding(
                            level="warning",
                            code="SANS_VALEUR",
                            path=label,
                            line=line_no,
                            message="citation mail sans nombre colle",
                        )
                    )
                    continue
                for raw, _value in numbers:
                    report.findings.append(
                        Finding(
                            level="warning",
                            code="MAIL",
                            path=label,
                            line=line_no,
                            value=raw,
                            message="nombre colle a un mail, pas une mesure",
                        )
                    )
                continue
            page_no = int(match.group("page"))
            if extract is None:
                report.findings.append(
                    Finding(
                        level="violation",
                        code="FICHIER",
                        path=label,
                        line=line_no,
                        message="citation hors extracts/",
                    )
                )
                continue
            wiki = "/wiki/" in extract.as_posix().replace("\\", "/")
            conclusion = is_conclusion(extract)
            loaded = pages_of(extract)
            if loaded is None:
                report.findings.append(
                    Finding(
                        level="violation",
                        code="FICHIER",
                        path=label,
                        line=line_no,
                        message="extrait introuvable",
                    )
                )
                continue
            page = loaded.get(page_no)
            if page is None:
                report.findings.append(
                    Finding(
                        level="violation",
                        code="PAGE",
                        path=label,
                        line=line_no,
                        message="ancre page absente de l'extrait",
                    )
                )
                continue
            if not numbers:
                report.findings.append(
                    Finding(
                        level="warning",
                        code="SANS_VALEUR",
                        path=label,
                        line=line_no,
                        message="citation sans nombre colle",
                    )
                )
                continue
            method = str(page["method"])
            disputed = str(page["disputed"])
            weak = method in WEAK_METHODS or bool(disputed)
            present: set[str] = page["numbers"]  # type: ignore[assignment]
            spans = span_values(meta_of(extract), page_no)
            for raw, value in numbers:
                if value not in present:
                    report.findings.append(
                        Finding(
                            level="violation",
                            code="ABSENT",
                            path=label,
                            line=line_no,
                            value=raw,
                            message=(
                                f"nombre absent de la page (method:{method})"
                                + (" ; memoire wiki" if wiki else "")
                                + (" ; conclusion datee" if conclusion else "")
                            ),
                        )
                    )
                    continue
                if spans is not None and value not in spans:
                    report.findings.append(
                        Finding(
                            level="violation",
                            code="ABSENT",
                            path=label,
                            line=line_no,
                            value=raw,
                            message=(
                                f"nombre absent des spans de la page (method:{method})"
                                + (" ; memoire wiki" if wiki else "")
                                + (" ; conclusion datee" if conclusion else "")
                            ),
                        )
                    )
                    continue
                if wiki:
                    report.findings.append(
                        Finding(
                            level="warning",
                            code="WIKI",
                            path=label,
                            line=line_no,
                            value=raw,
                            message=f"nombre present, memoire wiki (method:{method})",
                        )
                    )
                elif conclusion:
                    report.findings.append(
                        Finding(
                            level="warning",
                            code="CONCLUSION",
                            path=label,
                            line=line_no,
                            value=raw,
                            message=f"nombre present, conclusion datee (method:{method})",
                        )
                    )
                elif weak:
                    extra = f" vlm_disputed:{disputed}" if disputed else ""
                    report.findings.append(
                        Finding(
                            level="warning",
                            code="A_CONFIRMER",
                            path=label,
                            line=line_no,
                            value=raw,
                            message=f"nombre present, page method:{method}{extra}",
                        )
                    )
                else:
                    report.findings.append(
                        Finding(
                            level="ok",
                            code="OK",
                            path=label,
                            line=line_no,
                            value=raw,
                            message=f"nombre present (method:{method})",
                        )
                    )
    for web_id in web_defs:
        if web_id not in used_web_labels:
            report.findings.append(
                Finding(
                    level="warning",
                    code="WEB_REF",
                    path=rel_or_error,
                    line=web_info.definition_lines.get(web_id, 0),
                    message=(
                        f"{web_id} : reference externe definie "
                        "mais jamais citee [Wn] dans le corps"
                    ),
                )
            )
    return report, 0, ""


def binding_counts(report: Report) -> dict[str, int]:
    """Taux informatif. Ne change ni le verdict ni le code de sortie.

    lies = nombres retrouvés sur la page (OK, A_CONFIRMER, WIKI, CONCLUSION).
    FICHIER, MAIL, ANNOT, CALCUL, WEB, MODELE et SANS_VALEUR restent hors ratio.
    """
    lies = sum(1 for f in report.findings if f.code in {"OK", "A_CONFIRMER", "WIKI", "CONCLUSION"})
    absents = sum(1 for f in report.findings if f.code == "ABSENT")
    sans = sum(1 for f in report.findings if f.code == "SANS_CITATION")
    pages = sum(1 for f in report.findings if f.code == "PAGE")
    web = sum(1 for f in report.findings if f.code == "WEB")
    modele = sum(1 for f in report.findings if f.code == "MODELE")
    return {
        "lies": lies,
        "checked": lies + absents + sans + pages,
        "absents": absents,
        "sans_citation": sans,
        "pages_introuvables": pages,
        "web": web,
        "modele": modele,
    }


def binding_line(report: Report) -> str:
    counts = binding_counts(report)
    return (
        f"lies={counts['lies']}/{counts['checked']}  "
        f"absents={counts['absents']}  "
        f"sans_citation={counts['sans_citation']}  "
        f"pages_introuvables={counts['pages_introuvables']}  "
        f"web={counts['web']}  "
        f"modele={counts['modele']}  "
        f"chiffres sans etiquette : {counts['sans_citation']}"
    )


def verdict(report: Report) -> str:
    n_v, n_w = len(report.violations), len(report.warnings)
    if n_v:
        return f"A REPRENDRE : {n_v} defaut(s), {n_w} avertissement(s)."
    if n_w:
        return f"NOMBRES RETROUVES, {n_w} avertissement(s)."
    if not any(f.code == "OK" for f in report.findings):
        return "NOMBRES RETROUVES. Aucune valeur chiffrée citée ni nue."
    return "NOMBRES RETROUVES."


def render(report: Report) -> str:
    lines = [f"check_citations {VERSION} — {report.file}", ""]
    ok = [f for f in report.findings if f.level == "ok"]
    rest = [f for f in report.findings if f.level != "ok"]
    shown_ok = ok[:40]
    for finding in shown_ok + rest:
        loc = f"L{finding.line} " if finding.line else ""
        value = f"{finding.value} → " if finding.value else ""
        lines.append(
            f"[{finding.code}] {loc}{value}{finding.path} — {finding.message}"
        )
    if len(ok) > len(shown_ok):
        lines.append(f"… {len(ok) - len(shown_ok)} autre(s) OK omis")
    if not report.findings:
        lines.append("aucune valeur chiffrée citée ni nue")
    lines.append("")
    lines.append(verdict(report))
    lines.append(binding_line(report))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="check_citations.py",
        description="Controle les citations d'un brouillon contre extracts/.",
    )
    ap.add_argument("--file", required=True, help="output/*.md ou NOTES.md")
    ap.add_argument("--root", default=".", help="racine de l'affaire")
    ap.add_argument("--json", action="store_true", help="rapport machine sur stdout")
    ap.add_argument("--version", action="version", version=f"check_citations.py {VERSION}")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"repertoire introuvable : {root}", file=sys.stderr)
        return 3

    report, code, error = check(root, args.file)
    if report is None:
        print(error, file=sys.stderr)
        return code

    if args.json:
        print(
            json.dumps(
                {
                    "tool": f"check_citations.py {VERSION}",
                    "file": report.file,
                    "findings": [f.as_dict() for f in report.findings],
                    "verdict": verdict(report),
                    "binding": binding_counts(report),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(render(report))
    return 1 if report.violations else 0


if __name__ == "__main__":
    sys.exit(main())
