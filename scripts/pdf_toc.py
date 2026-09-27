"""TOC PyMuPDF. Uniquement doc.get_toc(). Pas de titre inventé depuis le Markdown.

Page 1-based. Liste vide si le PDF n'a pas d'outline, y compris un scan.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def entries(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    kept: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) < 3:
            continue
        try:
            level = int(item[0])
            page = int(item[2])
        except (TypeError, ValueError):
            continue
        title = " ".join(str(item[1]).split())
        if level < 1 or page < 1 or not title:
            continue
        kept.append({"level": level, "title": title, "page": page})
    return kept


def toc_of(path: Path) -> list[dict[str, Any]]:
    import pymupdf

    try:
        doc = pymupdf.open(path)
    except Exception:
        return []
    try:
        return entries(doc.get_toc() or [])
    except Exception:
        return []
    finally:
        doc.close()


def _fold(text: str) -> str:
    return " ".join(text.casefold().split())


def _pick(toc: list[dict[str, Any]], query: str) -> int | None:
    folded = [_fold(str(item.get("title") or "")) for item in toc]
    for predicate in (
        lambda title: title == query,
        lambda title: title.startswith(query),
        lambda title: query in title,
    ):
        hits = [index for index, title in enumerate(folded) if title and predicate(title)]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            return -1
    return None


def _cover(
    toc: list[dict[str, Any]], index: int, page_count: int | None
) -> tuple[int, int]:
    start = int(toc[index]["page"])
    level = int(toc[index]["level"])
    end: int | None = None
    for item in toc[index + 1 :]:
        if int(item["level"]) <= level:
            end = int(item["page"]) - 1
            break
    if end is None:
        end = page_count if isinstance(page_count, int) and page_count >= start else start
    if end < start:
        end = start
    return start, end


def format_section(meta: dict[str, Any], section: str) -> str:
    """Une ligne. N'invente pas de plage si le TOC est vide ou l'entrée absente."""
    toc = meta.get("toc") if isinstance(meta, dict) else None
    if not isinstance(toc, list) or not toc:
        return "pas de toc"
    query = _fold(section)
    if not query:
        return "pas de toc"
    picked = _pick(toc, query)
    if picked is None:
        return "section absente du toc"
    if picked < 0:
        return "section ambigue"
    page_count = meta.get("pages") if meta.get("unit_name", "pages") == "pages" else None
    if not isinstance(page_count, int):
        page_count = None
    start, end = _cover(toc, picked, page_count)
    title = toc[picked]["title"]
    if start == end:
        return f"{title} : page {start}"
    return f"{title} : pages {start}-{end}"


def _meta_path(root: Path, in_dir: str, file_arg: str) -> Path:
    raw = file_arg.replace("\\", "/").lstrip("./")
    prefix = in_dir.strip("/\\").replace("\\", "/") + "/"
    rel = raw[len(prefix) :] if raw.startswith(prefix) else raw
    return root / "extracts" / f"{rel}.meta.json"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="pdf_toc.py",
        description="Lit le TOC déjà écrit dans le meta. N'extrait pas.",
    )
    ap.add_argument("--file", required=True)
    ap.add_argument("--section", required=True)
    ap.add_argument("--in", dest="in_dir", default="sources")
    ap.add_argument("--root", default=".")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    meta_path = _meta_path(root, args.in_dir, args.file)
    if not meta_path.is_file():
        line = "pas de toc"
    else:
        try:
            payload = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = {}
        line = format_section(payload if isinstance(payload, dict) else {}, args.section)
    sys.stdout.buffer.write((line + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
