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
import hashlib
import json
import re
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
    bind_anchors,
    canon,
    cite_label,
    citations_in,
    draft_path,
    extract_meta_path,
    is_table_row,
    line_anchors,
    resolve_under_root,
    visible_lines,
)
from cite_methods import (  # noqa: E402
    ASTERISK_NOTE,
    a_confirmer_text,
    legend_entries,
    method_display,
    sources_block_line_numbers,
    status_of,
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


def bound_numbers(
    line: str, table: bool, cites: list[Any] | None = None
) -> dict[Any, list[tuple[str, str]]]:
    """Même découpage que check() : [Wn] et [MODÈLE] coupent la liaison."""
    ordered = cites if cites is not None else citations_in(line)
    bound: dict[Any, list[tuple[str, str]]] = {}
    if not ordered:
        return bound
    anchors = line_anchors(line)
    cite_by_span = {(m.start(), m.end()): m for m in ordered}
    for anchor, numbers in bind_anchors(line, anchors, table):
        if anchor.kind != "cite" or anchor.match is None:
            continue
        key = cite_by_span.get((anchor.start, anchor.end))
        if key is not None:
            bound[key] = numbers
    return bound


def numbered_citations(text: str) -> list[dict[str, Any]]:
    keys: dict[str, int] = {}
    next_num = 1
    raw_rank: dict[str, int] = {}
    first_key_path: dict[str, str] = {}
    out: list[dict[str, Any]] = []

    generated = sources_block_line_numbers(text)
    for line_no, line in visible_lines(text):
        if line_no in generated:
            continue
        table = is_table_row(line)
        cites = citations_in(line)
        bound_map = bound_numbers(line, table, cites)

        for match in cites:
            if not is_numberable_page_cite(line, match):
                continue
            start, end = match.start(), match.end()
            if start <= 0 or end >= len(line):
                continue
            if line[start - 1] != "[" or line[end] != "]":
                continue
            raw = line[start - 1 : end + 1]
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


def page_info(extract_path: Path, page: int) -> dict[str, Any]:
    """Corps, methode et vlm_disputed de l'ancre `page` de l'extrait.

    resolved : "ok", "fichier absent" ou "page absente". Rien n'est devine :
    sans ancre, la methode reste vide.
    """
    info: dict[str, Any] = {"body": "", "method": "", "disputed": "", "resolved": "ok"}
    if not extract_path.is_file():
        info["resolved"] = "fichier absent"
        return info
    text = extract_path.read_text(encoding="utf-8", errors="replace")
    matches = list(ANCHOR_RE.finditer(text))
    for index, match in enumerate(matches):
        if int(match.group("page")) != page:
            continue
        info["method"] = match.group("method") or ""
        rest = match.group("rest") or ""
        disputed = re.search(r"vlm_disputed:([^\s>]*)", rest)
        info["disputed"] = disputed.group(1) if disputed else ""
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        info["body"] = text[match.end() : end]
        return info
    info["resolved"] = "page absente"
    return info


def page_body(extract_path: Path, page: int) -> tuple[str, str]:
    info = page_info(extract_path, page)
    return info["body"], info["method"]


def _short_sha(value: Any) -> str:
    return value[:8] if isinstance(value, str) and len(value) >= 8 else "—"


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def document_trace(root: Path, key: str) -> dict[str, Any]:
    """Metadonnees de debogage d'un extrait, lues dans son .meta.json.

    stale vaut True si le sha256 du meta ne correspond plus a sources/<source>,
    False s'il correspond, None si on ne peut pas le savoir (meta ou source absents).
    """
    out: dict[str, Any] = {
        "sha8": "—",
        "extracted_at": "—",
        "extractor": "—",
        "stale": None,
    }
    extract = resolve_under_root(root, key)
    if extract is None:
        return out
    meta_path = extract_meta_path(extract)
    if not meta_path.is_file():
        return out
    try:
        payload = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return out
    if not isinstance(payload, dict):
        return out
    recorded = payload.get("sha256")
    out["sha8"] = _short_sha(recorded)
    stamp = payload.get("extracted_at")
    if isinstance(stamp, str) and stamp:
        out["extracted_at"] = stamp[:10]
    extractor = payload.get("extractor") or payload.get("produced_by")
    if isinstance(extractor, str) and extractor:
        out["extractor"] = extractor
    source = payload.get("source")
    if isinstance(recorded, str) and recorded and isinstance(source, str) and source:
        origin = (root / "sources" / source).resolve()
        try:
            origin.relative_to(root.resolve())
        except ValueError:
            return out
        if origin.is_file():
            out["stale"] = _file_sha256(origin) != recorded
    return out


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


def _empty_plan(skip: bool) -> dict[str, Any]:
    return {
        "skip": skip,
        "cites": [],
        "sources": [],
        "source_pages": [],
        "legend": [],
        "asterisk_note": ASTERISK_NOTE,
    }


def render_plan(
    note: Path,
    root: Path,
    *,
    with_title: bool = False,
    with_trace: bool = False,
) -> dict[str, Any]:
    """Plan de rendu des citations numerotees. Source unique des tables Sources.

    with_trace ajoute `documents` (sha8, date d'extraction, extracteur, perime) :
    lit les .meta.json et hache les sources, donc reserve a l'export et au bloc.
    """
    try:
        rel = note.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return _empty_plan(True)
    if is_reprise_note(rel):
        return _empty_plan(True)

    text = note.read_text(encoding="utf-8", errors="replace")
    numbered = numbered_citations(text)
    if not numbered:
        plan = _empty_plan(False)
        if with_trace:
            plan["documents"] = []
        return plan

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
        if extract is not None:
            info = page_info(extract, entry["page"])
        else:
            info = {"body": "", "method": "", "disputed": "", "resolved": "fichier absent"}
        body, method, disputed = info["body"], info["method"], info["disputed"]
        excerpt = excerpt_for(body, entry["numbers"], entry["line_text"])
        a_confirmer = a_confirmer_text(method, disputed) if info["resolved"] == "ok" else ""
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
                "disputed": disputed,
                "method_label": method_display(method, disputed),
                "status": status_of(method, disputed) if info["resolved"] == "ok" else "non résolu",
                "resolved": info["resolved"],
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

    # Une ligne par couple document + page, dans l'ordre des numeros puis des pages.
    row_by_num = {row["num"]: row for row in sources}
    seen_pages: dict[tuple[int, int], dict[str, Any]] = {}
    for cite in cite_entries:
        pair = (cite["num"], cite["page"])
        if pair in seen_pages:
            continue
        doc = row_by_num[cite["num"]]
        page_row: dict[str, Any] = {
            "num": cite["num"],
            "label": doc["label"],
            "edition": doc["edition"],
            "page": cite["page"],
            "method": cite["method"],
            "disputed": cite["disputed"],
            "method_label": cite["method_label"],
            "status": cite["status"],
            "resolved": cite["resolved"],
            "path": doc["path"],
        }
        if with_title:
            page_row["title"] = doc.get("title", "—")
        seen_pages[pair] = page_row
    source_pages = [seen_pages[pair] for pair in sorted(seen_pages)]
    legend = legend_entries(
        (row["method"], row["disputed"]) for row in source_pages if row["resolved"] == "ok"
    )
    plan: dict[str, Any] = {
        "skip": False,
        "cites": cite_entries,
        "sources": sources,
        "source_pages": source_pages,
        "legend": legend,
        "asterisk_note": ASTERISK_NOTE,
    }
    if with_trace:
        plan["documents"] = [
            {"num": row["num"], "label": row["label"], "path": row["path"], **document_trace(root, row["path"])}
            for row in sources
        ]
    return plan


def status_cell(row: dict[str, Any]) -> str:
    """Statut affiche d'une ligne source_pages : fiable, a confirmer, non resolu (raison)."""
    status = str(row.get("status") or "")
    resolved = row.get("resolved")
    if resolved not in (None, "ok"):
        return f"{status} ({resolved})"
    return status


def trace_lines(plan: dict[str, Any]) -> list[str]:
    """Lignes de trace (sans puce) : documents, comptes par methode, non resolus.

    Partage par le bloc Sources du .md et l'annexe Traçabilite Word/PDF.
    Demande render_plan(..., with_trace=True).
    """
    lines: list[str] = []
    rows = plan.get("source_pages") or []
    docs = plan.get("documents") or []
    for doc in docs:
        if doc["sha8"] == doc["extracted_at"] == doc["extractor"] == "—":
            lines.append(f"[{doc['num']}] {doc['label']} : métadonnées d'extraction absentes")
            continue
        lines.append(
            f"[{doc['num']}] {doc['label']} : source sha {doc['sha8']}, "
            f"extrait le {doc['extracted_at']}, {doc['extractor']}"
        )
    counts: dict[str, int] = {}
    for row in rows:
        if row.get("resolved") == "ok":
            counts[row["method_label"]] = counts.get(row["method_label"], 0) + 1
    if counts:
        lines.append(
            "Pages citées par méthode : "
            + ", ".join(f"{key} {value}" for key, value in counts.items())
        )
    unresolved = [
        f"[{row['num']}] {row['label']} p.{row['page']} : {row['resolved']}"
        for row in rows
        if row.get("resolved") not in (None, "ok")
    ]
    unresolved += [
        f"[{doc['num']}] {doc['label']} : extrait périmé" for doc in docs if doc.get("stale") is True
    ]
    lines.append("Citations non résolues : " + ("; ".join(unresolved) if unresolved else "aucune"))
    return lines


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
