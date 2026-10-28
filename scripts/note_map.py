#!/usr/bin/env python3
"""
agent-lab :: note_map.py

Carte mentale déterministe d'une note output/*.md : structure, citations,
héritage, agrégats. Sortie JSON pour l'extension VS Code.

Usage
-----
  note_map.py --file output/note.md --root . --json

Codes de sortie
---------------
  0 ok | 2 usage | 3 absent
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VERSION = "1.0.0"

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from check_citations import (  # noqa: E402
    ANALYSIS_CITE_RE_BRACKET,
    ANNOT_CITE_RE_BRACKET,
    CITE_RE_BRACKET,
    FENCE_RE,
    MAIL_CITE_RE_BRACKET,
    SOURCE_CITE_RE_BRACKET,
    TABLE_SEP_RE,
)

_BRACKET_MATCHERS: tuple[re.Pattern[str], ...] = (
    CITE_RE_BRACKET,
    SOURCE_CITE_RE_BRACKET,
    ANNOT_CITE_RE_BRACKET,
    MAIL_CITE_RE_BRACKET,
    ANALYSIS_CITE_RE_BRACKET,
)

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")
META_LINE_RE = re.compile(r"^\*\*.+\*\*")
LIST_ITEM_RE = re.compile(r"^\s*([-*]|\d+\.)\s+(.+)$")
TABLE_ROW_RE = re.compile(r"^\s*\|")
HR_RE = re.compile(r"^\s*---+\s*$")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)

PDF_EXTRACT_SUFFIX = ".pdf.md"
_CLICKABLE_EXTRACT = (
    ".pdf.md",
    ".docx.md",
    ".doc.md",
    ".xlsx.md",
    ".xls.md",
    ".pptx.md",
    ".ppt.md",
)
_CLICKABLE_SOURCE = (".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt")
SHORT_DATE_TAIL = re.compile(r"\d{1,2}[A-Z][a-z]+\d{4}$", re.IGNORECASE)


def emit_json(data: dict[str, Any]) -> None:
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    sys.stdout.buffer.write(payload.encode("utf-8"))
    sys.stdout.buffer.flush()


def normalize_rel(path: str) -> str:
    return path.replace("\\", "/").lstrip("./")


def is_output_md_under_root(file_path: Path, root: Path) -> bool:
    try:
        rel = file_path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    parts = rel.parts
    if len(parts) < 2 or parts[0].lower() != "output":
        return False
    return rel.suffix.lower() == ".md"


def short_doc_name(path: str) -> str:
    base = Path(path.replace("\\", "/")).name
    for suffix in (PDF_EXTRACT_SUFFIX, ".md", ".pdf"):
        if base.lower().endswith(suffix.lower()):
            base = base[: -len(suffix)]
            break
    for sep in ("-Rev", ".Rev", "_Rev", "_", " ", "("):
        idx = base.lower().find(sep.lower())
        if idx > 0:
            base = base[:idx]
            break
    base = SHORT_DATE_TAIL.sub("", base).rstrip("-._")
    return base or path


def strip_cites_from_text(text: str) -> str:
    out = text
    for pat in _BRACKET_MATCHERS:
        out = pat.sub("", out)
    out = HTML_COMMENT_RE.sub(" ", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"\1", out)
    out = re.sub(r"__([^_]+)__", r"\1", out)
    out = re.sub(r"`([^`]+)`", r"\1", out)
    out = re.sub(r"\s+", " ", out).strip()
    if out.endswith(":"):
        out = out[:-1].rstrip()
    return out


def first_sentence(text: str) -> str:
    cleaned = strip_cites_from_text(text)
    if len(cleaned) <= 90:
        return truncate_label(cleaned, 90)
    for sep in (". ", " ; ", " : "):
        pos = cleaned.find(sep, 20)
        if pos != -1:
            return truncate_label(cleaned[: pos + 1].strip(), 90)
    return truncate_label(cleaned, 90)


def truncate_label(text: str, max_len: int = 90) -> str:
    t = text.strip()
    if len(t) <= max_len:
        return t
    cut = t[: max_len - 1].rsplit(" ", 1)[0]
    if not cut:
        cut = t[: max_len - 1]
    return cut + "…"


def cite_type(path: str) -> str:
    p = normalize_rel(path).lower()
    if p.endswith(".annot.md"):
        return "annot"
    if "#calcul" in p or p.endswith(".py#calcul"):
        return "calcul"
    if "#mail" in p or "/mail/" in p:
        return "mail"
    if p.startswith("sources/") and ".pdf" in p:
        return "pdf"
    if p.endswith(PDF_EXTRACT_SUFFIX) or ".pdf.md" in p:
        return "pdf"
    if p.startswith("extracts/"):
        return "extract"
    return "extract"


def is_clickable_pdf_cite(raw: str, cite_kind: str) -> bool:
    if cite_kind in ("calcul", "mail", "annot"):
        return False
    inner = raw.strip()
    if not inner.startswith("[") or not inner.endswith("]"):
        return False
    body = inner[1:-1]
    p = body.split("#", 1)[0].replace("\\", "/").lower()
    if "/sources/" in p or p.startswith("sources/"):
        return p.endswith(_CLICKABLE_SOURCE)
    if "/extracts/" in p or p.startswith("../extracts/") or p.startswith("extracts/"):
        return p.endswith(_CLICKABLE_EXTRACT)
    return False


def extract_citations(text: str) -> list[dict[str, Any]]:
    found: list[tuple[int, dict[str, Any]]] = []
    for pat in _BRACKET_MATCHERS:
        for m in pat.finditer(text):
            full = "[" + m.group(0) + "]"
            path = m.group("path").replace("\\", "/")
            if path.startswith("../"):
                path = path[3:]
            page: int | None = None
            if "page" in m.groupdict() and m.group("page") is not None:
                page = int(m.group("page"))
            kind = cite_type(m.group(0))
            found.append(
                (
                    m.start(),
                    {
                        "raw": full,
                        "path": path,
                        "page": page,
                        "type": kind,
                        "clickable": is_clickable_pdf_cite(full, kind),
                    },
                )
            )
    found.sort(key=lambda x: x[0])
    # dédoublonner raw identiques en gardant l'ordre
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for _pos, cite in found:
        if cite["raw"] in seen:
            continue
        seen.add(cite["raw"])
        out.append(cite)
    return out


@dataclass
class DocRegistry:
    _paths: dict[str, str] = field(default_factory=dict)
    _short: dict[str, str] = field(default_factory=dict)
    _counter: int = 0

    def doc_id(self, path: str) -> str:
        norm = normalize_rel(path)
        for did, p in self._paths.items():
            if p == norm:
                return did
        self._counter += 1
        did = f"D{self._counter}"
        self._paths[did] = norm
        self._short[did] = short_doc_name(norm)
        return did

    def to_dict(self) -> dict[str, dict[str, str]]:
        return {
            did: {"short": self._short[did], "path": self._paths[did]}
            for did in sorted(self._paths.keys(), key=lambda x: int(x[1:]))
        }

    def enrich_cites(self, cites: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for c in cites:
            did = self.doc_id(c["path"].split("#")[0])
            out.append({**c, "doc": did})
        return out


@dataclass
class Node:
    id: str
    kind: str
    label: str
    cites: list[dict[str, Any]] = field(default_factory=list)
    inherited: bool = False
    children: list[Node] = field(default_factory=list)
    agg: list[dict[str, Any]] = field(default_factory=list)
    warn: str | None = None

    _id_seq: int = 0

    def to_dict(self, registry: DocRegistry) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "label": self.label,
            "cites": registry.enrich_cites(self.cites),
            "inherited": self.inherited,
            "agg": self.agg,
            "warn": self.warn,
            "children": [c.to_dict(registry) for c in self.children],
        }


class Builder:
    def __init__(self) -> None:
        self._nid = 0
        self.registry = DocRegistry()
        self.root: Node | None = None
        self._section_stack: list[Node] = []
        self._last_cites: list[dict[str, Any]] = []
        self._in_fence = False
        self._root_label: str | None = None

    def _next_id(self) -> str:
        self._nid += 1
        return f"n{self._nid}"

    def _current_parent(self) -> Node:
        if self._section_stack:
            return self._section_stack[-1]
        assert self.root is not None
        return self.root

    def _add_child(self, node: Node) -> None:
        self._current_parent().children.append(node)

    def _reset_last_cites(self) -> None:
        self._last_cites = []

    def _apply_inheritance(self, cites: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
        if cites:
            return cites, False
        if self._last_cites:
            return list(self._last_cites), True
        return [], False

    def _finish_sections_to_level(self, level: int) -> None:
        while self._section_stack:
            top = self._section_stack[-1]
            lvl = getattr(top, "_level", 2)
            if lvl >= level:
                self._finalize_section(top)
                self._section_stack.pop()
            else:
                break

    def _collect_agg(self, node: Node) -> Counter[tuple[str, int | None, str]]:
        counts: Counter[tuple[str, int | None, str]] = Counter()
        if not node.inherited:
            for c in node.cites:
                did = self.registry.doc_id(c["path"].split("#")[0])
                counts[(did, c.get("page"), c["raw"])] += 1
        for ch in node.children:
            for key, n in self._collect_agg(ch).items():
                counts[key] += n
        return counts

    def _agg_list(self, node: Node) -> list[dict[str, Any]]:
        raw_counts: Counter[tuple[str, int | None]] = Counter()
        raw_by_key: dict[tuple[str, int | None], str] = {}
        for (did, page, raw), n in self._collect_agg(node).items():
            key = (did, page)
            raw_counts[key] += n
            raw_by_key[key] = raw
        items: list[dict[str, Any]] = []
        for (did, page), count in sorted(raw_counts.items(), key=lambda x: (x[0][0], x[0][1] or 0)):
            items.append(
                {
                    "doc": did,
                    "page": page,
                    "count": count,
                    "raw": raw_by_key[(did, page)],
                }
            )
        return items

    def _section_has_content(self, node: Node) -> bool:
        if node.children:
            return True
        if node.cites and not node.inherited:
            return True
        return False

    def _finalize_section(self, node: Node) -> None:
        node.agg = self._agg_list(node)
        if self._section_has_content(node) and not node.agg and node.kind == "section":
            node.warn = "sans_citation"

    def parse_lines(self, lines: list[str], default_title: str) -> None:
        self.root = Node(self._next_id(), "root", default_title)
        i = 0
        while i < len(lines):
            line = lines[i].rstrip("\n\r")
            if FENCE_RE.match(line):
                self._in_fence = not self._in_fence
                i += 1
                continue
            if self._in_fence:
                i += 1
                continue
            if HR_RE.match(line) or (line.strip().startswith("<!--") and line.strip().endswith("-->")):
                i += 1
                continue
            if META_LINE_RE.match(line):
                i += 1
                continue
            hm = HEADING_RE.match(line)
            if hm:
                level = len(hm.group(1))
                title = strip_cites_from_text(hm.group(2).strip())
                if level == 1 and self._root_label is None:
                    self._root_label = title
                    self.root.label = title
                    self._reset_last_cites()
                    i += 1
                    continue
                self._finish_sections_to_level(level)
                sec = Node(self._next_id(), "section", title)
                sec._level = level  # type: ignore[attr-defined]
                if level == 1:
                    self.root.children.append(sec)
                    self._section_stack = [sec]
                else:
                    self._add_child(sec)
                    self._section_stack.append(sec)
                self._reset_last_cites()
                i += 1
                continue
            if TABLE_ROW_RE.match(line):
                i = self._parse_table(lines, i)
                continue
            lm = LIST_ITEM_RE.match(line)
            if lm:
                i = self._parse_list_item(lines, i, lm.group(2))
                continue
            if line.strip():
                i = self._parse_paragraph(lines, i)
                continue
            i += 1
        while self._section_stack:
            self._finalize_section(self._section_stack.pop())
        self.root.agg = self._agg_list(self.root)
        if self._section_has_content(self.root) and not self.root.agg:
            pass  # root warn only if needed; plan says sections 1 and 7

    def _parse_paragraph(self, lines: list[str], start: int) -> int:
        parts: list[str] = []
        i = start
        while i < len(lines):
            line = lines[i].rstrip("\n\r")
            if not line.strip():
                break
            if FENCE_RE.match(line) or HEADING_RE.match(line) or TABLE_ROW_RE.match(line):
                break
            if LIST_ITEM_RE.match(line):
                break
            parts.append(line.strip())
            i += 1
        text = " ".join(parts)
        cites = extract_citations(text)
        if cites:
            self._last_cites = cites
        label = first_sentence(text)
        node = Node(self._next_id(), "para", label, cites=cites, inherited=False)
        self._add_child(node)
        return i

    def _parse_list_item(self, lines: list[str], start: int, first: str) -> int:
        parts = [first]
        i = start + 1
        while i < len(lines):
            line = lines[i]
            if line.startswith("  ") or line.startswith("\t"):
                parts.append(line.strip())
                i += 1
                continue
            if LIST_ITEM_RE.match(line) or HEADING_RE.match(line) or TABLE_ROW_RE.match(line):
                break
            if not line.strip():
                break
            if FENCE_RE.match(line):
                break
            parts.append(line.strip())
            i += 1
        text = " ".join(parts)
        cites = extract_citations(text)
        cites, inherited = self._apply_inheritance(cites)
        label = truncate_label(strip_cites_from_text(text), 90)
        node = Node(self._next_id(), "item", label, cites=cites, inherited=inherited)
        self._add_child(node)
        return i

    def _parse_table(self, lines: list[str], start: int) -> int:
        i = start
        if not TABLE_ROW_RE.match(lines[i]):
            return start + 1
        header = lines[i]
        i += 1
        if i < len(lines) and TABLE_SEP_RE.match(lines[i]):
            i += 1
        while i < len(lines) and TABLE_ROW_RE.match(lines[i]):
            row_line = lines[i].rstrip("\n\r")
            if TABLE_SEP_RE.match(row_line):
                i += 1
                continue
            cells = [c.strip() for c in row_line.strip().strip("|").split("|")]
            text = " ".join(cells)
            cites = extract_citations(text)
            cites, inherited = self._apply_inheritance(cites)
            label = truncate_label(cells[0] if cells else row_line, 90)
            node = Node(self._next_id(), "row", label, cites=cites, inherited=inherited)
            self._add_child(node)
            i += 1
        return i

    def build(self, file_rel: str) -> dict[str, Any]:
        assert self.root is not None
        return {
            "version": 1,
            "file": file_rel.replace("\\", "/"),
            "docs": self.registry.to_dict(),
            "root": self.root.to_dict(self.registry),
        }


def build_map(md_path: Path, root: Path) -> dict[str, Any]:
    text = md_path.read_text(encoding="utf-8", errors="replace")
    rel = md_path.resolve().relative_to(root.resolve()).as_posix()
    default_title = md_path.stem
    b = Builder()
    b.parse_lines(text.splitlines(keepends=True), default_title)
    return b.build(rel)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="note_map.py")
    parser.add_argument("--file", required=True, help="chemin output/*.md")
    parser.add_argument("--root", default=".", help="racine de l'affaire")
    parser.add_argument("--json", action="store_true", help="sortie JSON")
    parser.add_argument("--version", action="version", version=f"note_map.py {VERSION}")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"affaire absente : {root}", file=sys.stderr)
        return 3
    file_arg = Path(args.file)
    md_path = file_arg if file_arg.is_absolute() else (root / file_arg)
    try:
        rel_check = md_path.resolve().relative_to(root.resolve())
    except ValueError:
        print("usage : seuls les fichiers sous output/*.md", file=sys.stderr)
        return 2
    parts = rel_check.parts
    if len(parts) < 2 or parts[0].lower() != "output" or rel_check.suffix.lower() != ".md":
        print("usage : seuls les fichiers sous output/*.md", file=sys.stderr)
        return 2
    if not md_path.is_file():
        print(f"fichier absent : {md_path}", file=sys.stderr)
        return 3
    data = build_map(md_path, root)
    if args.json:
        emit_json(data)
    else:
        emit_json(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
