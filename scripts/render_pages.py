#!/usr/bin/env python3
"""
agent-lab :: render_pages.py  v2.1.0

Rasterise UNE SELECTION de pages d'un PDF de sources/ vers des PNG dans
extracts/. Complement ponctuel de pymupdf4llm : le Markdown d'extrait n'est
jamais reecrit. pages (index de feuille PDF) OU figure (legende dans
l'extrait / le PDF) : l'un des deux est obligatoire. all / * / un dump du
PDF sont refuses. Un numero de figure n'est pas un numero de page.

Usage
-----
  render_pages.py --file sources/spec.pdf --pages 4 --root .
  render_pages.py --file spec.pdf --pages 3-5,8 --dpi 200 --root .
  render_pages.py --file spec.pdf --figure 2 --root .
  render_pages.py --file spec.pdf --figure "tableau 3" --root .

Codes de sortie
---------------
  0 ok (ou PNG deja present, non reecrit)
  2 usage (pages/figure manquant, all/*, syntaxe, legende introuvable
    ou ambigue, pas un PDF, hors sources/)
  3 fichier absent
  4 dependance (pymupdf)
  6 pages hors bornes
Un PNG deja la, et pas plus vieux que le PDF, est reutilise. dpi et un
contenu different ne le remplacent pas. --force seulement si l'utilisateur
demande de remplacer.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

VERSION = "2.1.0"
DEFAULT_DPI = 200
MIN_DPI = 72
MAX_DPI = 300
MAX_PAGES = 8
MAGIC_ALL = {"all", "*", "tout"}
PAGE_ANCHOR_RE = re.compile(r"<!--\s*page:(\d+)\s+method:\w+[^>]*-->")
FIGURE_QUERY_RE = re.compile(
    r"^(?:(?P<kind>figures?|fig\.?|tableaux?|tables?|tabs?\.?|"
    r"sch[eé]mas?|diagrammes?|diagrams?|graphiques?|graphs?|charts?)\s+)?"
    r"((?:n[o°]|nos?)\.?\s*)?"
    r"(?P<number>\d+[a-z]?|\d+\s*\(\s*[a-z]\s*\))$",
    re.IGNORECASE,
)
KIND_GROUPS = {
    "figure": ("figure", "figures", "fig.", "fig"),
    "table": ("tableau", "tableaux", "table", "tables", "tab.", "tab"),
    "schema": ("schema", "schemas", "schéma", "schémas"),
    "diagram": ("diagramme", "diagrammes", "diagram", "diagrams"),
    "graph": ("graphique", "graphiques", "graph", "graphs", "chart", "charts"),
}
KIND_ALIASES = {
    "figure": "figure",
    "figures": "figure",
    "fig": "figure",
    "fig.": "figure",
    "tableau": "table",
    "tableaux": "table",
    "table": "table",
    "tables": "table",
    "tab": "table",
    "tab.": "table",
    "schema": "schema",
    "schemas": "schema",
    "schéma": "schema",
    "schémas": "schema",
    "diagramme": "diagram",
    "diagrammes": "diagram",
    "diagram": "diagram",
    "diagrams": "diagram",
    "graphique": "graph",
    "graphiques": "graph",
    "graph": "graph",
    "graphs": "graph",
    "chart": "graph",
    "charts": "graph",
}


def fail(code: int, message: str) -> int:
    print(message, file=sys.stderr)
    return code


def _fs_name_key(name: str) -> str:
    key = unicodedata.normalize("NFC", name)
    if os.name == "nt":
        return key.casefold()
    return key


def existing_file(path: Path) -> Path | None:
    if path.is_file():
        return path.resolve()
    parent = path.parent
    if not parent.is_dir():
        return None
    wanted = _fs_name_key(path.name)
    matches = [
        child
        for child in parent.iterdir()
        if child.is_file() and _fs_name_key(child.name) == wanted
    ]
    if len(matches) == 1:
        return matches[0].resolve()
    return None


def parse_pages(raw: str) -> tuple[list[int] | None, str]:
    text = (raw or "").strip()
    if not text:
        return None, (
            "pages est obligatoire si figure est vide. pages = index de "
            "feuille PDF (ex. 4 ou 3-5,8), jamais un numero de figure."
        )
    if text.casefold() in MAGIC_ALL:
        return None, (
            "pages='all' / '*' refuse : on ne rasterise que les pages nommees "
            "dans le prompt, jamais un PDF entier."
        )
    pages: list[int] = []
    for chunk in text.split(","):
        part = chunk.strip()
        if not part:
            return None, f"syntaxe pages invalide : {raw!r}."
        if "-" in part:
            left, right = part.split("-", 1)
            if not left.strip().isdigit() or not right.strip().isdigit():
                return None, f"syntaxe pages invalide : {part!r}."
            start, end = int(left), int(right)
            if start < 1 or end < 1 or start > end:
                return None, f"plage invalide : {part!r} (1-based, debut <= fin)."
            pages.extend(range(start, end + 1))
        else:
            if not part.isdigit():
                return None, f"syntaxe pages invalide : {part!r}."
            number = int(part)
            if number < 1:
                return None, "les numeros de page sont 1-based."
            pages.append(number)
    unique = sorted(dict.fromkeys(pages))
    if len(unique) > MAX_PAGES:
        return None, (
            f"{len(unique)} pages demandees, plafond {MAX_PAGES} par appel. "
            "C'est un geste cible, pas un dump."
        )
    return unique, ""


def _fold_spaces(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("\u00a0", " ").replace("\u202f", " ").replace("\u2009", " ")
    return text


def parse_figure_query(raw: str) -> tuple[str | None, str | None, str]:
    text = _fold_spaces(raw).strip().strip("\"'")
    if not text:
        return None, None, "figure est vide."
    if text.casefold() in MAGIC_ALL:
        return None, None, "figure='all' / '*' refuse."
    match = FIGURE_QUERY_RE.fullmatch(text)
    if not match:
        return None, None, (
            f"figure invalide : {raw!r}. Exemples : '2', 'Fig. 2', "
            "'tableau 3', 'schema 1', 'diagramme 4', 'graphique 5'."
        )
    kind_raw = (match.group("kind") or "figure").casefold()
    kind = KIND_ALIASES.get(kind_raw)
    if kind is None:
        return None, None, f"type de legende inconnu : {kind_raw!r}."
    number = re.sub(r"\s+", "", match.group("number").casefold())
    return kind, number, ""


def _kind_regex(kind: str) -> str:
    parts = sorted(
        {re.escape(name) for name in KIND_GROUPS[kind]},
        key=len,
        reverse=True,
    )
    return "(?:%s)" % "|".join(parts)


def _number_regex(number: str) -> str:
    match = re.fullmatch(r"(\d+)(?:\(([a-z])\)|([a-z]))?", number.casefold())
    assert match is not None
    digits, paren, letter = match.group(1), match.group(2), match.group(3)
    suffix = paren or letter
    if suffix:
        return (
            rf"(?<![\d.]){re.escape(digits)}\s*\(?\s*{re.escape(suffix)}\s*\)?"
            r"(?!\.?\d)"
        )
    return (
        rf"(?<![\d.]){re.escape(digits)}(?:\s*\(\s*[a-z]\s*\)|[a-z])?(?!\.?\d)"
    )


def _hit_score(text: str, start: int) -> int:
    line_start = text.rfind("\n", 0, start) + 1
    prefix = text[line_start:start]
    stripped = re.sub(r"^[\s>*#\-0-9.\)]*(?:\*{1,2}|_{1,2})?", "", prefix)
    if stripped.strip() == "":
        return 3
    return 1


def _snippet_at(text: str, start: int, width: int = 120) -> str:
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", start)
    if line_end < 0:
        line_end = len(text)
    line = " ".join(text[line_start:line_end].split())
    if len(line) > width:
        return line[: width - 1] + "…"
    return line


def scan_caption_text(
    text: str, kind: str, number: str
) -> tuple[int, str]:
    """Meilleur score (0 si rien) et extrait de ligne pour un bloc de page."""
    body = _fold_spaces(text)
    pattern = re.compile(
        rf"(?i){_kind_regex(kind)}\s*(?:(?:n[o°]|nos?)\.?\s*)?{_number_regex(number)}"
    )
    best = 0
    snippet = ""
    for match in pattern.finditer(body):
        score = _hit_score(body, match.start())
        if score > best:
            best = score
            snippet = _snippet_at(body, match.start())
            if best == 3:
                break
    return best, snippet


def pages_from_extract(markdown: str) -> dict[int, str]:
    parts = PAGE_ANCHOR_RE.split(markdown or "")
    out: dict[int, str] = {}
    index = 1
    while index + 1 < len(parts):
        out[int(parts[index])] = parts[index + 1]
        index += 2
    return out


def extract_md_path(root: Path, pdf: Path) -> Path:
    rel = pdf.relative_to((root / "sources").resolve()).as_posix()
    return (root / "extracts" / f"{rel}.md").resolve()


def locate_caption(
    query: str,
    extract_text: str = "",
    pdf_pages: dict[int, str] | None = None,
) -> tuple[list[int] | None, list[dict[str, Any]], str]:
    kind, number, err = parse_figure_query(query)
    if err or kind is None or number is None:
        return None, [], err
    scores: dict[int, int] = {}
    snippets: dict[int, str] = {}
    sources: list[tuple[dict[int, str], str]] = []
    extract_pages = pages_from_extract(extract_text)
    if extract_pages:
        sources.append((extract_pages, "extrait"))
    if pdf_pages:
        sources.append((pdf_pages, "pdf"))
    for bodies, _origin in sources:
        for page, body in bodies.items():
            score, snippet = scan_caption_text(body, kind, number)
            if score <= 0:
                continue
            if score > scores.get(page, 0):
                scores[page] = score
                snippets[page] = snippet
    hits = [
        {"page": page, "score": scores[page], "snippet": snippets[page]}
        for page in sorted(scores)
    ]
    if not hits:
        return None, [], (
            f"aucune legende {kind} {number} dans le PDF ni dans l'extrait. "
            "Si l'utilisateur a nomme une PAGE PDF, relancer avec pages=. "
            "Si c'est bien une figure : doc_extract d'abord (vlm=auto si scan), "
            f"puis figure={query!r}. Ne pas copier le numero de figure dans pages."
        )
    best = max(item["score"] for item in hits)
    winners = [item["page"] for item in hits if item["score"] == best]
    if best == 1 and len(winners) > 1:
        listed = ", ".join(f"p{p}" for p in winners)
        return None, hits, (
            f"plusieurs mentions de {kind} {number} ({listed}), aucune legende "
            "en tete de ligne. Preciser la page PDF, ou relancer avec une "
            "legende plus precise."
        )
    if len(winners) > 1:
        span = max(winners) - min(winners) + 1
        if span != len(winners) or len(winners) > 2:
            listed = ", ".join(f"p{p}" for p in winners)
            return None, hits, (
                f"{kind} {number} apparait en {listed}. Preciser la page PDF."
            )
    if len(winners) > MAX_PAGES:
        return None, hits, f"{len(winners)} pages, plafond {MAX_PAGES}."
    return winners, hits, ""


def figure_confusion_warning(
    rendered: list[int], extract_text: str, pdf_pages: dict[int, str]
) -> str:
    """Si pages=N et la figure N est ailleurs : l'agent a probablement confondu."""
    if len(rendered) != 1:
        return ""
    page = rendered[0]
    found, hits, _ = locate_caption(str(page), extract_text, pdf_pages)
    if not found:
        return ""
    caption_pages = [item["page"] for item in hits if item["score"] >= 2]
    if not caption_pages or page in caption_pages:
        return ""
    where = ", ".join(f"p{p}" for p in caption_pages)
    return (
        f"ATTENTION FIGURE ≠ PAGE : la legende « Figure {page} » est en {where}, "
        f"pas en page {page}. Si l'utilisateur a demande la FIGURE {page}, "
        f"ignore ce PNG et relance IMMEDIATEMENT avec figure='{page}' "
        f"(interdit : pages='{page}'). Si l'utilisateur a demande la PAGE PDF "
        f"{page}, ignore cet avertissement."
    )


def resolve_pdf(raw: str, root: Path) -> tuple[Path | None, str]:
    name = (raw or "").strip().replace("\\", "/")
    if not name:
        return None, "fournir file=sources/<nom>.pdf (ou le nom seul)."
    if name.startswith("/") or (len(name) >= 2 and name[1] == ":"):
        return None, "file doit etre relatif a l'affaire, pas un chemin absolu."
    parts = [p for p in name.split("/") if p]
    if not parts or ".." in parts:
        return None, "file hors affaire : '..' refuse."
    sources = (root / "sources").resolve()
    if parts[0] == "sources":
        rel_parts = parts[1:]
    else:
        rel_parts = parts
    if not rel_parts:
        return None, "file doit etre un PDF sous sources/."
    candidate = existing_file(root / "sources" / "/".join(rel_parts))
    if candidate is None and parts[0] == "sources":
        candidate = existing_file(root / name)
    if candidate is None:
        return None, f"fichier absent : sources/{'/'.join(rel_parts)}"
    try:
        candidate.relative_to(sources)
    except ValueError:
        return None, "file doit etre un PDF sous sources/."
    if candidate.suffix.lower() != ".pdf":
        return None, f"PDF seulement (recu {candidate.suffix or 'sans extension'})."
    return candidate, ""


def png_dest(root: Path, pdf: Path, page: int) -> Path:
    rel = pdf.relative_to((root / "sources").resolve()).as_posix()
    return (root / "extracts" / f"{rel}.p{page}.png").resolve()


def png_is_current(pdf: Path, dest: Path) -> bool:
    """Le PNG existe et le PDF n'est pas plus recent."""
    return dest.is_file() and dest.stat().st_mtime >= pdf.stat().st_mtime


def png_geometry(path: Path) -> tuple[int, int]:
    header = path.read_bytes()[:24]
    if len(header) >= 24 and header[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")
    return 0, 0


def markdown_refs(rel: str, page: int) -> dict[str, str]:
    name = Path(rel).name
    suffix = f".p{page}.png"
    stem = name[: -len(suffix)] if name.endswith(suffix) else Path(name).stem
    alt = f"{stem} p{page}"
    return {
        "markdown": f"![{alt}]({rel})",
        "markdown_from_output": f"![{alt}](../{rel})",
    }


def render_pages(
    root: Path,
    file: str,
    pages_spec: str = "",
    dpi: int = DEFAULT_DPI,
    force: bool = False,
    figure: str = "",
) -> tuple[dict[str, Any] | None, str, int]:
    if dpi < MIN_DPI or dpi > MAX_DPI:
        return None, f"dpi hors borne ({MIN_DPI}-{MAX_DPI}).", 2
    figure_query = (figure or "").strip()
    pages_spec = (pages_spec or "").strip()
    if not figure_query and not pages_spec:
        return None, (
            "pages ou figure est obligatoire. pages = index de feuille PDF "
            "(ex. 4 ou 3-5,8). figure = legende (ex. 2, 'Fig. 2', 'tableau 3', "
            "'schema 1', 'diagramme 4', 'graphique 5'). "
            "Un numero de figure n'est PAS un numero de page : 'figure 2' "
            "→ figure='2', jamais pages='2'. Pas all, pas un PDF entier."
        ), 2

    pdf, err = resolve_pdf(file, root)
    if err and "absent" in err:
        return None, err, 3
    if err or pdf is None:
        return None, err, 2

    try:
        import pymupdf
    except ImportError:
        return None, "pymupdf absent. pip install -r requirements.txt", 4

    md_path = extract_md_path(root, pdf)
    extract_text = md_path.read_text(encoding="utf-8-sig") if md_path.is_file() else ""

    doc = pymupdf.open(pdf)
    try:
        pdf_pages = {i + 1: page.get_text("text") for i, page in enumerate(doc)}
        n_pages = len(doc)
        located: list[dict[str, Any]] = []
        warning = ""
        if figure_query:
            pages, located, err = locate_caption(figure_query, extract_text, pdf_pages)
            if err or pages is None:
                return None, err, 2
        else:
            pages, err = parse_pages(pages_spec)
            if err or pages is None:
                return None, err, 2
            warning = figure_confusion_warning(pages, extract_text, pdf_pages)
        missing = [p for p in pages if p > n_pages]
        if missing:
            return None, (
                f"pages hors bornes : {missing} (le PDF a {n_pages} page(s)). "
                "Rien n'a ete ecrit."
            ), 6
        fresh: list[tuple[int, Path]] = []
        stale: list[int] = []
        for page in pages:
            dest = png_dest(root, pdf, page)
            if not force and png_is_current(pdf, dest):
                fresh.append((page, dest))
            else:
                stale.append(page)
        rendered: list[tuple[int, Path, bytes, int, int]] = []
        for page in stale:
            pix = doc[page - 1].get_pixmap(dpi=dpi)
            rendered.append(
                (page, png_dest(root, pdf, page), pix.tobytes("png"), pix.width, pix.height)
            )
    finally:
        doc.close()

    items: list[dict[str, Any]] = []
    reused = False
    for page, dest in fresh:
        reused = True
        width, height = png_geometry(dest)
        rel = dest.relative_to(root).as_posix()
        items.append(
            {
                "page": page,
                "dest": rel,
                "status": "skipped",
                "width": width,
                "height": height,
                "bytes": dest.stat().st_size,
                **markdown_refs(rel, page),
            }
        )
    for page, dest, data, width, height in rendered:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_file() and dest.read_bytes() == data:
            status = "skipped"
        else:
            dest.write_bytes(data)
            status = "ok"
        rel = dest.relative_to(root).as_posix()
        items.append(
            {
                "page": page,
                "dest": rel,
                "status": status,
                "width": width,
                "height": height,
                "bytes": dest.stat().st_size,
                **markdown_refs(rel, page),
            }
        )
    items.sort(key=lambda item: item["page"])

    source = pdf.relative_to(root).as_posix()
    report = {
        "tool": f"agent-lab/render_pages.py@{VERSION}",
        "status": "skipped" if all(i["status"] == "skipped" for i in items) else "ok",
        "source": source,
        "dpi": dpi,
        "pages": items,
        "figure": figure_query,
        "located": located,
        "warnings": ([warning] if warning else [])
        + (
            [
                "PNG deja present : sers-t'en. Un dpi different ne le remplace pas. "
                "force=true seulement si l'utilisateur a demande de remplacer."
            ]
            if reused
            else []
        ),
    }
    return report, "", 0


def render_report(report: dict[str, Any]) -> str:
    lines = []
    if report.get("status") == "skipped":
        lines.append(
            "Aucun PNG reecrit. Sers-toi du fichier deja present. "
            "Ne rappelle pas doc_render_pages."
        )
    lines.append(
        f"Pages rendues : {report['source']} @ {report['dpi']} dpi. "
        "Inserer les references Markdown : NOTES.md = markdown, "
        "output/*.md ou analysis/*.md = markdown_from_output (../extracts/...). "
        "Ne pas reecrire extracts/*.pdf.md. "
        "Joindre le PNG au chat / sous-agent vision (Add Image), "
        "ne pas le relire en binaire."
    )
    if report.get("figure"):
        pages = ", ".join(f"p{item['page']}" for item in report["pages"])
        lines.append(
            f"Figure/legende {report['figure']!r} localisee : {pages} "
            "(ce n'est pas le numero de feuille PDF)."
        )
    for warning in report.get("warnings") or []:
        lines.append(warning)
    for item in report["pages"]:
        label = "deja present" if item["status"] == "skipped" else "ecrit"
        lines.append(
            f"- p{item['page']} {label} : {item['dest']} "
            f"({item['width']}x{item['height']}, {item['bytes']} octets)"
        )
        lines.append(f"  NOTES.md : {item['markdown']}")
        lines.append(f"  output/ : {item['markdown_from_output']}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="render_pages.py", description=__doc__)
    ap.add_argument("--file", required=True, help="sources/a.pdf ou nom seul")
    ap.add_argument(
        "--pages",
        default="",
        help="index de feuille PDF : 4 ou 3-5,8 (pas un numero de figure)",
    )
    ap.add_argument(
        "--figure",
        default="",
        help="legende a localiser : 2, 'Fig. 2', 'tableau 3'",
    )
    ap.add_argument("--root", default=".", help="racine de l'affaire")
    ap.add_argument("--dpi", type=int, default=DEFAULT_DPI)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--json-report", default="", help="'-' pour stdout")
    return ap


def main(argv: list[str] | None = None) -> int:
    opts = build_parser().parse_args(argv)
    root = Path(opts.root).expanduser().resolve()
    report, error, code = render_pages(
        root,
        opts.file,
        opts.pages,
        dpi=opts.dpi,
        force=opts.force,
        figure=opts.figure,
    )
    if error:
        return fail(code, error)
    assert report is not None
    text = (
        json.dumps(report, ensure_ascii=False, indent=2)
        if opts.json_report == "-"
        else render_report(report)
    )
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
