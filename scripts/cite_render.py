#!/usr/bin/env python3
"""
agent-lab :: cite_render.py  v1.0.0

Plan de rendu des citations numerotees pour l'export DOCX/PDF : numeros [n p.N],
extraits et tableau Sources. Reutilise check_citations et note_map, sans regex
nouvelle.

Usage
-----
  cite_render.py --file output/note.md --root . --json

Codes de sortie
---------------
  0 ok | 2 usage | 3 absent
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

VERSION = "1.0.0"

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from check_citations import (  # noqa: E402
    ANCHOR_RE,
    NUM_RE,
    canon,
    cite_label,
    citations_in,
    claim_numbers,
    draft_path,
    is_table_row,
    resolve_under_root,
    visible_lines,
)
from note_map import (  # noqa: E402
    SHORT_DATE_TAIL,
    _CLICKABLE_SOURCE,
    short_doc_name,
    truncate_label,
)

_SENTENCE_BREAKS = (". ", "; ", ": ")


def emit_json(data: dict[str, Any]) -> None:
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    sys.stdout.buffer.write(payload.encode("utf-8"))
    sys.stdout.buffer.flush()


def is_reprise_note(rel: str) -> bool:
    parts = rel.replace("\\", "/").lower().split("/")
    for index, part in enumerate(parts):
        if part != "output" or index + 1 >= len(parts):
            continue
        nxt = parts[index + 1]
        if nxt == "reprise" or nxt == "reprise.md":
            return True
    return False


def _path_without_page(label: str) -> str:
    if "#page:" in label:
        return label.split("#page:", 1)[0]
    return label


def _strip_md_suffix(path: str) -> str:
    if path.lower().endswith(".md"):
        return path[:-3]
    return path


def is_numberable_page_cite(bind_text: str, match) -> bool:
    if match.groupdict().get("page") is None:
        return False
    start, end = match.start(), match.end()
    if start <= 0 or end >= len(bind_text):
        return False
    if bind_text[start - 1] != "[" or bind_text[end] != "]":
        return False
    label = cite_label(match)
    if label.lower().endswith("#calcul") or label.endswith("#mail"):
        return False
    stem = _strip_md_suffix(_path_without_page(label)).lower()
    return any(stem.endswith(ext) for ext in _CLICKABLE_SOURCE)


def doc_key(label: str) -> str:
    path = _path_without_page(label).replace("\\", "/")
    if path.startswith("../"):
        path = path[3:]
    lowered = path.lower()
    if lowered.startswith("sources/"):
        path = "extracts/" + path[len("sources/") :] + ".md"
    else:
        path = lowered
    return path


class _Span:
    __slots__ = ("match", "start", "end")

    def __init__(self, match, start: int, end: int) -> None:
        self.match = match
        self.start = start
        self.end = end


def bound_numbers(line: str, spans: list[_Span], table: bool) -> list[tuple[Any, list[tuple[str, str]]]]:
    bound: list[tuple[Any, list[tuple[str, str]]]] = []
    prev_end = 0
    for index, span in enumerate(spans):
        before = claim_numbers(line[prev_end : span.start], table)
        if before:
            numbers = before
        elif index == len(spans) - 1:
            numbers = claim_numbers(line[span.end :], table)
        else:
            numbers = []
        bound.append((span.match, numbers))
        prev_end = span.end
    return bound


def _table_cells(line: str) -> list[str]:
    stripped = line.strip()
    if not stripped.startswith("|"):
        return [line]
    inner = stripped.strip("|")
    return [cell.strip() for cell in inner.split("|")]


def _ordered_matches(line: str) -> list[tuple[Any, str]]:
    if not is_table_row(line):
        return [(match, line) for match in citations_in(line)]
    out: list[tuple[Any, str]] = []
    for cell in _table_cells(line):
        if not cell or cell.replace("-", "").replace(":", "").strip() == "":
            continue
        for match in citations_in(cell):
            out.append((match, cell))
    return out


def _locate_bracketed(line: str, match, occurrence: int) -> tuple[str, int, int] | None:
    needle = match.group(0)
    found = 0
    pos = 0
    while pos < len(line):
        idx = line.find(needle, pos)
        if idx == -1:
            return None
        if (
            idx > 0
            and line[idx - 1] == "["
            and idx + len(needle) < len(line)
            and line[idx + len(needle)] == "]"
        ):
            if found == occurrence:
                return line[idx - 1 : idx + len(needle) + 1], idx, idx + len(needle)
            found += 1
        pos = idx + 1
    return None


def numbered_citations(text: str) -> list[dict[str, Any]]:
    keys: dict[str, int] = {}
    next_num = 1
    raw_rank: dict[str, int] = {}
    first_key_path: dict[str, str] = {}
    out: list[dict[str, Any]] = []

    for line_no, line in visible_lines(text):
        ordered = _ordered_matches(line)
        table = is_table_row(line)
        located_rows: list[tuple[Any, str, str, _Span]] = []
        needle_seen: dict[str, int] = {}
        for match, bind_text in ordered:
            if not is_numberable_page_cite(bind_text, match):
                continue
            needle = match.group(0)
            occ = needle_seen.get(needle, 0)
            located = _locate_bracketed(line, match, occ)
            needle_seen[needle] = occ + 1
            if located is None:
                continue
            raw, start, end = located
            span = _Span(match, start, end)
            located_rows.append((match, bind_text, raw, span))

        bound = bound_numbers(line, [row[3] for row in located_rows], table)
        bound_map = {match: nums for (match, _bt, _raw, _span), (_m, nums) in zip(located_rows, bound)}

        for match, _bind_text, raw, _span in located_rows:
            label = cite_label(match)
            key = doc_key(label)
            if key not in keys:
                keys[key] = next_num
                next_num += 1
                first_key_path[key] = _path_without_page(label)
            num = keys[key]
            rank = raw_rank.get(raw, 0)
            raw_rank[raw] = rank + 1
            page = int(match.group("page"))
            out.append(
                {
                    "raw": raw,
                    "rank": rank,
                    "num": num,
                    "key": first_key_path[key],
                    "page": page,
                    "label": label,
                    "line": line_no,
                    "line_text": line,
                    "numbers": bound_map.get(match, []),
                }
            )
    return out


def short_label(key: str) -> str:
    base_key = key.replace("\\", "/")
    name = short_doc_name(base_key)
    if len(name) >= 8 and any(ch.isalpha() for ch in name):
        return name
    stem = Path(base_key).name
    for suffix in (
        ".pdf.md",
        ".docx.md",
        ".doc.md",
        ".xlsx.md",
        ".xls.md",
        ".pptx.md",
        ".ppt.md",
    ):
        if stem.lower().endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    stem = stem.replace("_", " ")
    if stem.endswith(" (1)"):
        stem = stem[:-4]
    return truncate_label(stem, 40)


def _format_date_tail(tail: str) -> str:
    if not tail:
        return "—"
    out: list[str] = []
    for ch in tail:
        if ch.isdigit():
            if out and out[-1].isalpha():
                out.append(" ")
            out.append(ch)
        elif ch.isalpha():
            if out and out[-1].isdigit():
                out.append(" ")
            out.append(ch)
        else:
            out.append(ch)
    return "".join(out).strip() or "—"


def edition_of(key: str) -> str:
    name = Path(key.replace("\\", "/")).name
    for suffix in (".pdf.md", ".md"):
        if name.lower().endswith(suffix):
            name = name[: -len(suffix)]
            break
    match = SHORT_DATE_TAIL.search(name)
    if not match:
        return "—"
    return _format_date_tail(match.group(0))


def page_body(extract_path: Path, page: int) -> tuple[str, str]:
    if not extract_path.is_file():
        return "", ""
    text = extract_path.read_text(encoding="utf-8", errors="replace")
    matches = list(ANCHOR_RE.finditer(text))
    method = ""
    body = ""
    for index, match in enumerate(matches):
        if int(match.group("page")) != page:
            continue
        method = match.group("method") or ""
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[match.end() : end]
        break
    return body, method


def _clean_body(text: str) -> str:
    out = text
    while "<!--" in out:
        start = out.find("<!--")
        end = out.find("-->", start)
        if end == -1:
            break
        out = out[:start] + " " + out[end + 3 :]
    out = out.replace("|", " ")
    out = out.replace("#", " ")
    out = out.replace("**", "")
    parts = out.split()
    return " ".join(parts)


def _split_sentences(text: str) -> list[str]:
    if not text:
        return []
    sentences: list[str] = []
    cursor = 0
    while cursor < len(text):
        best = -1
        best_sep = ""
        for sep in _SENTENCE_BREAKS:
            pos = text.find(sep, cursor)
            if pos != -1 and (best == -1 or pos < best):
                best = pos
                best_sep = sep
        if best == -1:
            sentences.append(text[cursor:].strip())
            break
        sentences.append(text[cursor : best + len(best_sep)].strip())
        cursor = best + len(best_sep)
    return [s for s in sentences if s]


def _words_four_plus(line: str) -> set[str]:
    words: set[str] = set()
    for token in line.replace(",", " ").replace(".", " ").split():
        w = "".join(ch for ch in token if ch.isalpha())
        if len(w) >= 4:
            words.add(w.lower())
    return words


def excerpt_for(
    body: str,
    numbers: list[tuple[str, str]],
    line: str,
) -> str:
    cleaned = _clean_body(body)
    if not cleaned:
        return ""
    canon_nums = {c for _raw, c in numbers if c}
    sentences = _split_sentences(cleaned)
    chosen = ""
    if canon_nums:
        for sentence in sentences:
            for match in NUM_RE.finditer(sentence):
                value = canon(match.group(0))
                if value and value in canon_nums:
                    start, end = match.span()
                    chosen = sentence[:start] + "‹" + match.group(0) + "›" + sentence[end:]
                    break
            if chosen:
                break
    if not chosen:
        note_words = _words_four_plus(line)
        best = -1
        for sentence in sentences:
            overlap = len(note_words & _words_four_plus(sentence))
            if overlap > best:
                best = overlap
                chosen = sentence
        if not chosen and sentences:
            chosen = sentences[0]
    if not chosen:
        chosen = cleaned[:200]
    window = chosen
    if len(window) > 1000:
        window = window[:999].rsplit(" ", 1)[0] + "…"
    return window


def _pdf_title(root: Path, key: str) -> str:
    try:
        import pymupdf
    except ImportError:
        return "—"
    from open_source import resolve_pdf  # noqa: WPS433

    rel = key.replace("\\", "/")
    if not rel.startswith("extracts/"):
        return "—"
    target, _err = resolve_pdf(root, rel, 1)
    if target is None or not target.is_file():
        return "—"
    try:
        doc = pymupdf.open(str(target))
        title = (doc.metadata or {}).get("title") or ""
        doc.close()
    except Exception:
        return "—"
    title = title.strip()
    if not title or title.startswith("Microsoft Word -"):
        return "—"
    return title


def _office_tooltip(num: int, label_text: str, page: int, excerpt: str, a_confirmer: str) -> str:
    quote = f"« {excerpt} »" if excerpt else ""
    suffix = f" {a_confirmer}" if a_confirmer else ""
    text = f"[{num}] {label_text} · p.{page} — {quote}{suffix}".strip()
    if len(text) <= 255:
        return text
    cut = text[:254]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut + "…"


def render_plan(note: Path, root: Path, *, with_title: bool = False) -> dict[str, Any]:
    try:
        rel = note.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return {"skip": True, "cites": [], "sources": []}
    if is_reprise_note(rel):
        return {"skip": True, "cites": [], "sources": []}

    text = note.read_text(encoding="utf-8", errors="replace")
    numbered = numbered_citations(text)
    if not numbered:
        return {"skip": False, "cites": [], "sources": []}

    cite_entries: list[dict[str, Any]] = []
    pages_by_key: dict[str, set[int]] = {}
    label_by_key: dict[str, str] = {}
    short_counts: dict[str, int] = {}

    def label_for_key(canonical: str, display_path: str) -> str:
        if canonical in label_by_key:
            return label_by_key[canonical]
        base = short_label(display_path)
        short_counts[base] = short_counts.get(base, 0) + 1
        count = short_counts[base]
        label_text = base if count == 1 else f"{base} ({count})"
        label_by_key[canonical] = label_text
        return label_text

    for entry in numbered:
        key = doc_key(entry["label"])
        pages_by_key.setdefault(key, set()).add(entry["page"])
        label_text = label_for_key(key, entry["key"])

        extract = resolve_under_root(root, entry["label"].split("#", 1)[0])
        body, method = ("", "")
        if extract is not None:
            body, method = page_body(extract, entry["page"])
        excerpt = excerpt_for(body, entry["numbers"], entry["line_text"])
        a_confirmer = ""
        if method in ("vlm", "ocr"):
            a_confirmer = f"à confirmer ({method})"
        office = _office_tooltip(entry["num"], label_text, entry["page"], excerpt, a_confirmer)
        cite_entries.append(
            {
                "raw": entry["raw"],
                "rank": entry["rank"],
                "num": entry["num"],
                "key": entry["key"],
                "page": entry["page"],
                "label": label_text,
                "excerpt": excerpt,
                "method": method,
                "a_confirmer": a_confirmer,
                "office": office,
            }
        )

    sources: list[dict[str, Any]] = []
    num_to_key: dict[int, str] = {}
    path_by_num: dict[int, str] = {}
    for entry in numbered:
        num_to_key[entry["num"]] = doc_key(entry["label"])
        path_by_num[entry["num"]] = entry["key"]
    seen_nums: set[int] = set()
    for entry in numbered:
        num = entry["num"]
        if num in seen_nums:
            continue
        seen_nums.add(num)
        key = num_to_key[num]
        pages = sorted(pages_by_key.get(key, set()))
        pages_s = ", ".join(str(p) for p in pages)
        title = _pdf_title(root, path_by_num[num]) if with_title else "—"
        edition = edition_of(path_by_num[num])
        row: dict[str, Any] = {
            "num": num,
            "label": label_by_key.get(key, short_label(path_by_num[num])),
            "edition": edition,
            "pages": pages_s,
            "path": path_by_num[num],
        }
        if with_title:
            row["title"] = title
        sources.append(row)

    return {"skip": False, "cites": cite_entries, "sources": sources}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cite_render.py")
    parser.add_argument("--file", required=True, help="chemin output/*.md")
    parser.add_argument("--root", default=".", help="racine de l'affaire")
    parser.add_argument("--json", action="store_true", help="sortie JSON")
    parser.add_argument("--version", action="version", version=f"cite_render.py {VERSION}")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"affaire absente : {root}", file=sys.stderr)
        return 3
    path, rel_or_error = draft_path(root, args.file)
    if path is None:
        print(rel_or_error, file=sys.stderr)
        return 2
    if not path.is_file():
        print(f"fichier absent : {path}", file=sys.stderr)
        return 3

    started = time.perf_counter()
    plan = render_plan(path, root, with_title=False)
    elapsed = time.perf_counter() - started
    if args.json:
        emit_json(plan)
        print(f"cite_render: {elapsed:.3f} s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
