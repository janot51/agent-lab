#!/usr/bin/env python3
"""
agent-lab :: render_pages.py  v2.0.1

Rasterise UNE SELECTION de pages d'un PDF de sources/ vers des PNG dans
extracts/. Complement ponctuel de pymupdf4llm : le Markdown d'extrait n'est
jamais reecrit. pages est obligatoire ; all / * / un dump du PDF sont refuses.

Usage
-----
  render_pages.py --file sources/spec.pdf --pages 4 --root .
  render_pages.py --file spec.pdf --pages 3-5,8 --dpi 200 --root .

Codes de sortie
---------------
  0 ok (ou deja present, meme empreinte)
  2 usage (pages manquant, all/*, syntaxe, pas un PDF, hors sources/)
  3 fichier absent
  4 dependance (pymupdf)
  5 dest existe deja avec un contenu different (sauf --force)
  6 pages hors bornes
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import unicodedata
from pathlib import Path
from typing import Any

VERSION = "2.0.1"
DEFAULT_DPI = 200
MIN_DPI = 72
MAX_DPI = 300
MAX_PAGES = 8
MAGIC_ALL = {"all", "*", "tout"}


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
            "pages est obligatoire. Donne les numeros cites par l'utilisateur "
            "(ex. 4 ou 3-5,8). Pas de defaut, pas all, pas tout le PDF."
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
    pages_spec: str,
    dpi: int = DEFAULT_DPI,
    force: bool = False,
) -> tuple[dict[str, Any] | None, str, int]:
    if dpi < MIN_DPI or dpi > MAX_DPI:
        return None, f"dpi hors borne ({MIN_DPI}-{MAX_DPI}).", 2
    pages, err = parse_pages(pages_spec)
    if err or pages is None:
        return None, err, 2
    pdf, err = resolve_pdf(file, root)
    if err and "absent" in err:
        return None, err, 3
    if err or pdf is None:
        return None, err, 2

    try:
        import pymupdf
    except ImportError:
        return None, "pymupdf absent. pip install -r requirements.txt", 4

    doc = pymupdf.open(pdf)
    try:
        n_pages = len(doc)
        missing = [p for p in pages if p > n_pages]
        if missing:
            return None, (
                f"pages hors bornes : {missing} (le PDF a {n_pages} page(s)). "
                "Rien n'a ete ecrit."
            ), 6
        rendered: list[tuple[int, Path, bytes, int, int]] = []
        for page in pages:
            pix = doc[page - 1].get_pixmap(dpi=dpi)
            rendered.append(
                (page, png_dest(root, pdf, page), pix.tobytes("png"), pix.width, pix.height)
            )
    finally:
        doc.close()

    conflicts: list[str] = []
    for page, dest, data, _, _ in rendered:
        if dest.is_file() and hashlib.sha256(dest.read_bytes()).hexdigest() != hashlib.sha256(
            data
        ).hexdigest():
            if not force:
                conflicts.append(dest.relative_to(root).as_posix())
    if conflicts:
        return None, (
            "existe deja avec un autre contenu : "
            + ", ".join(conflicts)
            + ". Autre page, ou force=true pour ecraser. "
            "Rien n'a ete ecrit."
        ), 5

    items: list[dict[str, Any]] = []
    for page, dest, data, width, height in rendered:
        dest.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(data).hexdigest()
        if dest.is_file() and hashlib.sha256(dest.read_bytes()).hexdigest() == digest:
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

    source = pdf.relative_to(root).as_posix()
    report = {
        "tool": f"agent-lab/render_pages.py@{VERSION}",
        "status": "skipped" if all(i["status"] == "skipped" for i in items) else "ok",
        "source": source,
        "dpi": dpi,
        "pages": items,
    }
    return report, "", 0


def render_report(report: dict[str, Any]) -> str:
    lines = [
        f"Pages rendues : {report['source']} @ {report['dpi']} dpi.",
        "Inserer les references Markdown : NOTES.md = markdown, "
        "output/*.md ou analysis/*.md = markdown_from_output (../extracts/...). "
        "Ne pas reecrire extracts/*.pdf.md. "
        "Joindre le PNG au chat / sous-agent vision (Add Image), "
        "ne pas le relire en binaire.",
    ]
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
    ap.add_argument("--pages", required=True, help="obligatoire : 4 ou 3-5,8")
    ap.add_argument("--root", default=".", help="racine de l'affaire")
    ap.add_argument("--dpi", type=int, default=DEFAULT_DPI)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--json-report", default="", help="'-' pour stdout")
    return ap


def main(argv: list[str] | None = None) -> int:
    opts = build_parser().parse_args(argv)
    root = Path(opts.root).expanduser().resolve()
    report, error, code = render_pages(
        root, opts.file, opts.pages, dpi=opts.dpi, force=opts.force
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
