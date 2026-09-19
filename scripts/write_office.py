#!/usr/bin/env python3
"""
agent-lab :: write_office.py  v2.0.1

Production de livrables. Seul point d'ecriture de format binaire de toute la
chaine : un agent n'ecrit jamais lui-meme un .docx, il appelle ceci.

Trois sorties, aucune dependance systeme :
  docx  Markdown -> Word, avec gabarit de styles maison optionnel
  xlsx  JSON ou CSV -> classeur, entetes figees et formats numeriques
  pdf   Markdown -> PDF via l'API Story de PyMuPDF (plus besoin de LibreOffice)

Sous-ensemble Markdown reconnu : titres # a ######, paragraphes, listes a puces
et numerotees, tableaux a barres verticales, blocs de code encadres, citations,
regles horizontales, images `![alt](chemin)`, et en ligne **gras**, *italique*,
`code`, [lien](url). Un `![…](sources/…)` dans output/*.md est resolu depuis la
racine de l'affaire (CWD), pas seulement depuis le dossier du .md.
Les commentaires d'ancrage `<!-- page:12 method:native -->` produits par
extract.py sont reconnus et convertis en marque de provenance discrete, ou
supprimes avec --strip-anchors.

Usage
-----
  write_office.py docx --in rapport.md --out output/rapport.docx \\
                       --reference "$AGENT_LAB_HOME/templates/reference.docx"
  write_office.py xlsx --in mesures.json --out output/mesures.xlsx
  write_office.py xlsx --in data.csv --out output/data.xlsx --sheet mesures
  write_office.py pdf  --in rapport.md --out output/rapport.pdf --title "PV d'essai"

Format JSON attendu par la sortie xlsx
--------------------------------------
{
  "sheets": [
    {
      "name": "responsivite",
      "header": ["Lambda (nm)", "R (A/W)"],
      "rows": [[405, 0.185], [532, 0.268]],
      "widths": [14, 12],
      "number_formats": {"B": "0.000"},
      "freeze": "A2"
    }
  ]
}
Une liste JSON nue, ou une liste d'objets, est acceptee et devient une feuille.

Codes de sortie
---------------
  0 succes | 2 usage | 4 dependance manquante | 5 entree invalide | 6 ecriture impossible
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import html as _html
import io
import json
import logging
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence

TOOL = "agent-lab/write_office.py"
VERSION = "2.0.1"

log = logging.getLogger("write_office")

ANCHOR_RE = re.compile(r"<!--\s*page:(\d+)\s+method:([\w]+)([^>]*)-->")
IMAGE_LINE_RE = re.compile(
    r"^!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)\s*$"
)
INLINE_RE = re.compile(
    r"(\*\*.+?\*\*|__.+?__|\*[^*\n]+?\*|_[^_\n]+?_|`[^`\n]+?`|!?\[[^\]\n]*\]\([^)\n]+?\))"
)
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".tif", ".tiff", ".bmp"}
MAX_IMAGE_INCHES = 6.2


def setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(levelname)-7s %(message)s",
    )


def provenance() -> str:
    stamp = _dt.datetime.now(_dt.timezone.utc).astimezone().isoformat(timespec="seconds")
    return f"{TOOL} {VERSION} @ {stamp}"


class MissingDependency(RuntimeError):
    pass


class InvalidInput(RuntimeError):
    pass


# --------------------------------------------------------------------------- #
# Analyse du Markdown : une seule fois, pour les trois sorties
# --------------------------------------------------------------------------- #
@dataclass
class Block:
    kind: str                      # heading|para|list|olist|table|code|quote|rule|anchor|image
    text: str = ""
    level: int = 0
    items: list[str] | None = None
    rows: list[list[str]] | None = None
    language: str = ""
    src: str = ""


def parse_markdown(text: str, strip_anchors: bool) -> list[Block]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[Block] = []
    index, total = 0, len(lines)

    # Le frontmatter YAML d'un extrait n'a rien a faire dans un livrable.
    if lines and lines[0].strip() == "---":
        for end in range(1, total):
            if lines[end].strip() == "---":
                index = end + 1
                break

    para: list[str] = []

    def flush_para() -> None:
        if para:
            blocks.append(Block("para", " ".join(p.strip() for p in para).strip()))
            para.clear()

    while index < total:
        raw = lines[index]
        line = raw.strip()

        if not line:
            flush_para()
            index += 1
            continue

        anchor = ANCHOR_RE.search(line)
        if anchor and not line.replace(anchor.group(0), "").strip():
            flush_para()
            if not strip_anchors:
                extra = (anchor.group(3) or "").strip()
                blocks.append(
                    Block(
                        "anchor",
                        f"source : page {anchor.group(1)}, methode {anchor.group(2)}"
                        + (f", {extra}" if extra else ""),
                    )
                )
            index += 1
            continue

        if line.startswith("```") or line.startswith("~~~"):
            flush_para()
            fence = line[:3]
            language = line[3:].strip()
            body: list[str] = []
            index += 1
            while index < total and not lines[index].strip().startswith(fence):
                body.append(lines[index])
                index += 1
            index += 1
            blocks.append(Block("code", "\n".join(body), language=language))
            continue

        if re.fullmatch(r"(-\s*){3,}|(\*\s*){3,}|(_\s*){3,}", line):
            flush_para()
            blocks.append(Block("rule"))
            index += 1
            continue

        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading:
            flush_para()
            blocks.append(
                Block("heading", heading.group(2).strip(), level=len(heading.group(1)))
            )
            index += 1
            continue

        if line.startswith(">"):
            flush_para()
            body = []
            while index < total and lines[index].strip().startswith(">"):
                body.append(lines[index].strip().lstrip(">").strip())
                index += 1
            blocks.append(Block("quote", " ".join(body)))
            continue

        # Tableau : une ligne a barres suivie d'une ligne de separation.
        if line.startswith("|") and index + 1 < total:
            sep = lines[index + 1].strip()
            if re.fullmatch(r"\|[\s:|-]+\|?", sep) and "-" in sep:
                flush_para()
                rows: list[list[str]] = []
                while index < total and lines[index].strip().startswith("|"):
                    current = lines[index].strip()
                    index += 1
                    if re.fullmatch(r"\|[\s:|-]+\|?", current) and "-" in current:
                        continue
                    cells = [c.strip() for c in current.strip("|").split("|")]
                    rows.append(cells)
                blocks.append(Block("table", rows=rows))
                continue

        bullet = re.match(r"^[-*+]\s+(.*)$", line)
        number = re.match(r"^\d+[.)]\s+(.*)$", line)
        if bullet or number:
            flush_para()
            kind = "list" if bullet else "olist"
            items: list[str] = []
            pattern = r"^[-*+]\s+(.*)$" if bullet else r"^\d+[.)]\s+(.*)$"
            while index < total:
                candidate = lines[index].strip()
                match = re.match(pattern, candidate)
                if match:
                    items.append(match.group(1).strip())
                    index += 1
                elif candidate and not re.match(r"^(#{1,6}\s|\||>|```)", candidate):
                    items[-1] += " " + candidate  # continuation d'item
                    index += 1
                else:
                    break
            blocks.append(Block(kind, items=items))
            continue

        image = IMAGE_LINE_RE.match(line)
        if image:
            flush_para()
            blocks.append(
                Block("image", text=image.group(1).strip(), src=image.group(2).strip())
            )
            index += 1
            continue

        para.append(line)
        index += 1

    flush_para()
    return blocks


def inline_tokens(text: str) -> list[tuple[str, str]]:
    """Decoupe une ligne en (style, texte). style dans '', 'b', 'i', 'code'."""
    out: list[tuple[str, str]] = []
    for part in INLINE_RE.split(text):
        if not part:
            continue
        if (part.startswith("**") and part.endswith("**")) or (
            part.startswith("__") and part.endswith("__")
        ):
            out.append(("b", part[2:-2]))
        elif (part.startswith("*") and part.endswith("*")) or (
            part.startswith("_") and part.endswith("_")
        ):
            out.append(("i", part[1:-1]))
        elif part.startswith("`") and part.endswith("`"):
            out.append(("code", part[1:-1]))
        else:
            link = re.fullmatch(r"(!?)\[([^\]]*)\]\(([^)]+)\)", part)
            if link:
                bang, label, href = link.groups()
                if bang:
                    out.append(("", label.strip() or href.strip()))
                else:
                    out.append(("", f"{label} ({href})"))
            else:
                out.append(("", part))
    return out or [("", text)]


def resolve_image(src: str, md_path: Path | None, cwd: Path) -> Path | None:
    """Trouve le fichier image. Un lien `sources/…` dans output/*.md pointe
    vers la racine de l'affaire, pas vers output/sources/."""
    raw = (src or "").strip().strip("<>").replace("\\", "/")
    if not raw or raw.startswith(("http://", "https://", "data:", "mailto:")):
        return None
    candidates: list[Path] = []
    path = Path(raw)
    if path.is_absolute() or (len(raw) >= 2 and raw[1] == ":"):
        candidates.append(Path(raw))
    else:
        if md_path is not None:
            here = md_path.parent
            for _ in range(5):
                candidates.append(here / raw)
                if here.parent == here:
                    break
                here = here.parent
        candidates.append(cwd / raw)
    seen: set[str] = set()
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        key = str(resolved).casefold()
        if key in seen:
            continue
        seen.add(key)
        if resolved.is_file() and resolved.suffix.lower() in IMAGE_EXT:
            return resolved
    return None


def image_width_inches(path: Path, max_inches: float = MAX_IMAGE_INCHES) -> float:
    try:
        import pymupdf

        pix = pymupdf.Pixmap(str(path))
        return min(max(pix.width / 96.0, 0.4), max_inches)
    except Exception:
        return max_inches


# --------------------------------------------------------------------------- #
# Markdown -> DOCX
# --------------------------------------------------------------------------- #
def add_runs(paragraph, text: str) -> None:
    for style, chunk in inline_tokens(text):
        run = paragraph.add_run(chunk)
        if style == "b":
            run.bold = True
        elif style == "i":
            run.italic = True
        elif style == "code":
            run.font.name = "Consolas"


def style_or_none(document, *names: str):
    available = {s.name for s in document.styles}
    for name in names:
        if name in available:
            return name
    return None


def write_docx(
    blocks: list[Block],
    out: Path,
    title: str,
    reference: Path | None,
    md_path: Path | None = None,
    cwd: Path | None = None,
) -> None:
    try:
        import docx
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Inches, Pt
    except ImportError as exc:
        raise MissingDependency(f"python-docx absent : {exc}") from exc
    cwd = cwd or Path.cwd()

    if reference is not None:
        if not reference.is_file():
            raise InvalidInput(f"gabarit introuvable : {reference}")
        document = docx.Document(str(reference))
        # Un gabarit sert a fournir des STYLES, pas du contenu.
        for element in list(document.element.body):
            document.element.body.remove(element)
        log.info("gabarit de styles : %s", reference.name)
    else:
        document = docx.Document()

    if title:
        style = style_or_none(document, "Title", "Titre")
        paragraph = document.add_paragraph(title, style=style) if style else document.add_paragraph()
        if not style:
            add_runs(paragraph, title)
            paragraph.runs[0].bold = True
            paragraph.runs[0].font.size = Pt(20)

    quote_style = style_or_none(document, "Intense Quote", "Quote", "Citation")
    code_style = style_or_none(document, "No Spacing", "Sans interligne")
    table_style = style_or_none(document, "Table Grid", "Grille du tableau")
    bullet_style = style_or_none(document, "List Bullet", "Liste a puces")
    number_style = style_or_none(document, "List Number", "Liste numerotee")

    for block in blocks:
        if block.kind == "heading":
            document.add_heading(block.text, level=min(block.level, 6))
        elif block.kind == "para":
            add_runs(document.add_paragraph(), block.text)
        elif block.kind in ("list", "olist"):
            style = bullet_style if block.kind == "list" else number_style
            for item in block.items or []:
                paragraph = (
                    document.add_paragraph(style=style)
                    if style
                    else document.add_paragraph()
                )
                if not style:
                    paragraph.add_run("- " if block.kind == "list" else "* ")
                add_runs(paragraph, item)
        elif block.kind == "table" and block.rows:
            rows = block.rows
            width = max(len(r) for r in rows)
            table = document.add_table(rows=len(rows), cols=width)
            if table_style:
                table.style = table_style
            for r, row in enumerate(rows):
                for c in range(width):
                    cell = table.cell(r, c)
                    cell.text = ""
                    value = row[c] if c < len(row) else ""
                    add_runs(cell.paragraphs[0], value.replace("\\|", "|"))
                    if r == 0:
                        for run in cell.paragraphs[0].runs:
                            run.bold = True
            document.add_paragraph()
        elif block.kind == "code":
            paragraph = (
                document.add_paragraph(style=code_style)
                if code_style
                else document.add_paragraph()
            )
            run = paragraph.add_run(block.text)
            run.font.name = "Consolas"
            run.font.size = Pt(9)
        elif block.kind == "quote":
            paragraph = (
                document.add_paragraph(style=quote_style)
                if quote_style
                else document.add_paragraph()
            )
            if not quote_style:
                paragraph.paragraph_format.left_indent = Pt(24)
            add_runs(paragraph, block.text)
        elif block.kind == "anchor":
            paragraph = document.add_paragraph()
            run = paragraph.add_run(block.text)
            run.italic = True
            run.font.size = Pt(8)
            paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        elif block.kind == "image":
            path = resolve_image(block.src, md_path, cwd)
            if path is None:
                log.warning("image introuvable : %s", block.src)
                paragraph = document.add_paragraph()
                run = paragraph.add_run(f"[image introuvable: {block.src}]")
                run.italic = True
            else:
                try:
                    document.add_picture(str(path), width=Inches(image_width_inches(path)))
                except Exception as exc:
                    log.warning("image non inseree %s : %s", path.name, exc)
                    paragraph = document.add_paragraph()
                    run = paragraph.add_run(f"[image non inseree: {block.src}]")
                    run.italic = True
            if block.text:
                caption = document.add_paragraph()
                run = caption.add_run(block.text)
                run.italic = True
                caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif block.kind == "rule":
            document.add_paragraph("_" * 60)

    document.core_properties.comments = provenance()
    if title:
        document.core_properties.title = title
    out.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(out))


# --------------------------------------------------------------------------- #
# Markdown -> HTML -> PDF, par l'API Story de PyMuPDF
# --------------------------------------------------------------------------- #
DEFAULT_CSS = """
body { font-family: sans-serif; font-size: 10pt; line-height: 1.35; }
h1 { font-size: 18pt; margin: 0 0 8pt 0; }
h2 { font-size: 14pt; margin: 12pt 0 4pt 0; }
h3 { font-size: 11.5pt; margin: 10pt 0 3pt 0; }
h4, h5, h6 { font-size: 10.5pt; margin: 8pt 0 3pt 0; }
p { margin: 0 0 6pt 0; }
li { margin: 0 0 3pt 0; }
table { border-collapse: collapse; width: 100%; margin: 0 0 8pt 0; }
th, td { border: 0.5pt solid #666; padding: 2pt 4pt; font-size: 9pt; text-align: left; }
th { background-color: #eeeeee; }
pre { font-family: monospace; font-size: 8.5pt; background-color: #f4f4f4; padding: 4pt; }
blockquote { margin: 0 0 6pt 12pt; font-style: italic; color: #444444; }
.anchor { font-size: 7.5pt; font-style: italic; color: #777777; text-align: right; }
.caption { font-size: 9pt; font-style: italic; text-align: center; color: #444444; margin: 0 0 10pt 0; }
img { max-width: 100%; height: auto; display: block; margin: 6pt auto; }
hr { border: 0; border-top: 0.5pt solid #999999; }
"""


def inline_html(text: str) -> str:
    out = []
    for style, chunk in inline_tokens(text):
        escaped = _html.escape(chunk)
        if style == "b":
            out.append(f"<b>{escaped}</b>")
        elif style == "i":
            out.append(f"<i>{escaped}</i>")
        elif style == "code":
            out.append(f"<code>{escaped}</code>")
        else:
            out.append(escaped)
    return "".join(out)


def blocks_to_html(
    blocks: list[Block], title: str, image_hrefs: dict[int, str] | None = None
) -> str:
    parts: list[str] = []
    hrefs = image_hrefs or {}
    if title:
        parts.append(f"<h1>{_html.escape(title)}</h1>")
    for index, block in enumerate(blocks):
        if block.kind == "heading":
            tag = f"h{min(block.level, 6)}"
            parts.append(f"<{tag}>{inline_html(block.text)}</{tag}>")
        elif block.kind == "para":
            parts.append(f"<p>{inline_html(block.text)}</p>")
        elif block.kind in ("list", "olist"):
            tag = "ul" if block.kind == "list" else "ol"
            items = "".join(f"<li>{inline_html(i)}</li>" for i in block.items or [])
            parts.append(f"<{tag}>{items}</{tag}>")
        elif block.kind == "table" and block.rows:
            rows = block.rows
            width = max(len(r) for r in rows)

            def cells(row: list[str], tag: str) -> str:
                padded = list(row) + [""] * (width - len(row))
                return "".join(
                    f"<{tag}>{inline_html(c.replace(chr(92) + '|', '|'))}</{tag}>"
                    for c in padded
                )

            head = f"<tr>{cells(rows[0], 'th')}</tr>"
            body = "".join(f"<tr>{cells(r, 'td')}</tr>" for r in rows[1:])
            parts.append(f"<table>{head}{body}</table>")
        elif block.kind == "code":
            parts.append(f"<pre>{_html.escape(block.text)}</pre>")
        elif block.kind == "quote":
            parts.append(f"<blockquote>{inline_html(block.text)}</blockquote>")
        elif block.kind == "anchor":
            parts.append(f"<p class='anchor'>{_html.escape(block.text)}</p>")
        elif block.kind == "image":
            alt = _html.escape(block.text or "")
            href = hrefs.get(index)
            if href:
                parts.append(f'<p><img src="{_html.escape(href)}" alt="{alt}"/></p>')
                if block.text:
                    parts.append(f'<p class="caption">{alt}</p>')
            else:
                parts.append(
                    f"<p><i>[image introuvable: {_html.escape(block.src)}]</i></p>"
                )
        elif block.kind == "rule":
            parts.append("<hr/>")
    return "<html><body>" + "".join(parts) + "</body></html>"


def write_pdf(
    blocks: list[Block],
    out: Path,
    title: str,
    css: str | None,
    md_path: Path | None = None,
    cwd: Path | None = None,
) -> None:
    try:
        import pymupdf
    except ImportError as exc:
        raise MissingDependency(f"pymupdf absent : {exc}") from exc

    cwd = cwd or Path.cwd()
    archive = pymupdf.Archive()
    hrefs: dict[int, str] = {}
    embedded = 0
    for index, block in enumerate(blocks):
        if block.kind != "image":
            continue
        path = resolve_image(block.src, md_path, cwd)
        if path is None:
            log.warning("image introuvable : %s", block.src)
            continue
        embedded += 1
        suffix = path.suffix.lower() if path.suffix.lower() in IMAGE_EXT else ".png"
        name = f"img{embedded}{suffix}"
        archive.add(path.read_bytes(), name)
        hrefs[index] = name

    html = blocks_to_html(blocks, title, hrefs)
    story_kw: dict[str, Any] = {"html": html, "user_css": css or DEFAULT_CSS}
    if embedded:
        story_kw["archive"] = archive
    story = pymupdf.Story(**story_kw)
    page = pymupdf.paper_rect("a4")
    frame = page + (56, 56, -56, -56)
    out.parent.mkdir(parents=True, exist_ok=True)
    writer = pymupdf.DocumentWriter(str(out))
    more, guard = 1, 0
    while more:
        guard += 1
        if guard > 2000:
            raise InvalidInput("pagination non convergente (contenu trop large ?)")
        device = writer.begin_page(page)
        more, _ = story.place(frame)
        story.draw(device)
        writer.end_page()
    writer.close()

    document = pymupdf.open(str(out))
    try:
        meta = {"producer": provenance()}
        if title:
            meta["title"] = title
        document.set_metadata(meta)
        document.saveIncr()
    finally:
        document.close()


# --------------------------------------------------------------------------- #
# JSON / CSV -> XLSX
# --------------------------------------------------------------------------- #
def normalise_sheets(payload: Any, default_name: str) -> list[dict[str, Any]]:
    if isinstance(payload, dict) and "sheets" in payload:
        sheets = payload["sheets"]
        if not isinstance(sheets, list) or not sheets:
            raise InvalidInput("'sheets' doit etre une liste non vide")
        return sheets
    if isinstance(payload, list):
        if payload and isinstance(payload[0], dict):
            header = list(payload[0].keys())
            rows = [[item.get(key) for key in header] for item in payload]
            return [{"name": default_name, "header": header, "rows": rows}]
        return [{"name": default_name, "rows": payload}]
    if isinstance(payload, dict):
        return [
            {"name": str(name)[:31], "rows": rows}
            for name, rows in payload.items()
        ]
    raise InvalidInput("JSON attendu : objet avec 'sheets', liste de lignes, ou liste d'objets")


def coerce(value: Any) -> Any:
    """Un nombre stocke en texte dans un extrait doit redevenir un nombre, sinon
    aucune formule Excel ne fonctionne en aval."""
    if value is None or isinstance(value, (int, float, bool)):
        return value
    text = str(value).strip()
    if not text:
        return None
    candidate = text.replace(" ", "").replace("\u00a0", "")
    if re.fullmatch(r"[-+]?\d{1,3}(?:[ \u00a0]\d{3})*(?:,\d+)?", text):
        candidate = text.replace(" ", "").replace("\u00a0", "").replace(",", ".")
    elif "," in candidate and "." not in candidate:
        candidate = candidate.replace(",", ".")
    try:
        number = float(candidate)
    except ValueError:
        return text
    return int(number) if number.is_integer() and abs(number) < 1e15 else number


def write_xlsx(sheets: list[dict[str, Any]], out: Path) -> None:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise MissingDependency(f"openpyxl absent : {exc}") from exc

    book = Workbook()
    book.remove(book.active)
    bold = Font(bold=True)
    fill = PatternFill("solid", fgColor="EEEEEE")

    for index, spec in enumerate(sheets, start=1):
        name = str(spec.get("name") or f"feuille{index}")[:31]
        sheet = book.create_sheet(name)
        header = spec.get("header")
        rows = spec.get("rows") or []
        if not isinstance(rows, list):
            raise InvalidInput(f"feuille '{name}' : 'rows' doit etre une liste")

        first_data_row = 1
        if header:
            sheet.append([str(h) for h in header])
            for cell in sheet[1]:
                cell.font = bold
                cell.fill = fill
                cell.alignment = Alignment(vertical="center", wrap_text=True)
            first_data_row = 2

        for row in rows:
            if isinstance(row, dict):
                keys = header or list(row.keys())
                sheet.append([coerce(row.get(k)) for k in keys])
            elif isinstance(row, (list, tuple)):
                sheet.append([coerce(v) for v in row])
            else:
                sheet.append([coerce(row)])

        widths = spec.get("widths")
        if widths:
            for column, width in enumerate(widths, start=1):
                sheet.column_dimensions[get_column_letter(column)].width = width
        else:
            for column in range(1, (sheet.max_column or 0) + 1):
                longest = max(
                    (
                        len(str(sheet.cell(row=r, column=column).value or ""))
                        for r in range(1, min(sheet.max_row, 200) + 1)
                    ),
                    default=8,
                )
                sheet.column_dimensions[get_column_letter(column)].width = min(
                    max(9, longest + 2), 48
                )

        for column, fmt in (spec.get("number_formats") or {}).items():
            for row in range(first_data_row, (sheet.max_row or 0) + 1):
                sheet[f"{column}{row}"].number_format = fmt

        freeze = spec.get("freeze") or ("A2" if header else None)
        if freeze:
            sheet.freeze_panes = freeze
        if header and sheet.max_row >= first_data_row:
            sheet.auto_filter.ref = (
                f"A1:{get_column_letter(sheet.max_column)}{sheet.max_row}"
            )

    if not book.sheetnames:
        raise InvalidInput("aucune feuille a ecrire")
    book.properties.description = provenance()
    book.properties.creator = TOOL
    out.parent.mkdir(parents=True, exist_ok=True)
    book.save(str(out))


def read_utf8(path: Path) -> str:
    """utf-8-sig, pas utf-8 : PowerShell et le Bloc-notes ajoutent un BOM, et un
    agent qui genere un JSON sous Windows le fera tot ou tard."""
    return path.read_text(encoding="utf-8-sig", errors="replace")


def load_table_input(path: Path, sheet_name: str) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix in (".json",):
        try:
            payload = json.loads(read_utf8(path))
        except json.JSONDecodeError as exc:
            raise InvalidInput(f"JSON invalide : {exc}") from exc
        return normalise_sheets(payload, sheet_name or path.stem)
    if suffix in (".csv", ".tsv"):
        text = read_utf8(path)
        try:
            delimiter = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|").delimiter
        except csv.Error:
            delimiter = "\t" if suffix == ".tsv" else ","
        rows = [r for r in csv.reader(io.StringIO(text), delimiter=delimiter) if any(r)]
        if not rows:
            raise InvalidInput("CSV vide")
        return [
            {
                "name": (sheet_name or path.stem)[:31],
                "header": rows[0],
                "rows": rows[1:],
            }
        ]
    raise InvalidInput(f"entree xlsx attendue en .json/.csv/.tsv, recu {suffix}")


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="write_office.py",
        description="Production de livrables DOCX / XLSX / PDF pour agent-lab.",
    )
    ap.add_argument("--version", action="version", version=f"{TOOL} {VERSION}")
    subs = ap.add_subparsers(dest="format", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--in", dest="source", required=True, help="fichier d'entree")
    common.add_argument("--out", dest="target", required=True, help="fichier de sortie")
    common.add_argument("-v", "--verbose", action="store_true")

    docx_p = subs.add_parser("docx", parents=[common], help="Markdown -> DOCX")
    docx_p.add_argument("--reference", help="gabarit .docx fournissant les styles")
    docx_p.add_argument("--title", default="", help="titre du document")
    docx_p.add_argument("--strip-anchors", action="store_true", help="retirer les ancres")

    pdf_p = subs.add_parser("pdf", parents=[common], help="Markdown -> PDF")
    pdf_p.add_argument("--title", default="", help="titre du document")
    pdf_p.add_argument("--css", help="feuille de style CSS a substituer")
    pdf_p.add_argument("--strip-anchors", action="store_true", help="retirer les ancres")

    xlsx_p = subs.add_parser("xlsx", parents=[common], help="JSON/CSV -> XLSX")
    xlsx_p.add_argument("--sheet", default="", help="nom de feuille par defaut")
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    opts = build_parser().parse_args(argv)
    setup_logging(getattr(opts, "verbose", False))

    source, target = Path(opts.source), Path(opts.target)
    if not source.is_file():
        log.error("entree introuvable : %s", source)
        return 5

    try:
        if opts.format in ("docx", "pdf"):
            text = read_utf8(source)
            blocks = parse_markdown(text, strip_anchors=opts.strip_anchors)
            if not blocks:
                log.error("aucun contenu exploitable dans %s", source)
                return 5
            # Un agent passe presque toujours --title alors que le Markdown a
            # deja son `# titre`. Sans cette garde, le livrable sort avec deux
            # titres empiles.
            if opts.title and blocks[0].kind == "heading" and blocks[0].level == 1:
                log.info(
                    "titre deja present dans le Markdown (%r) : --title ignore",
                    blocks[0].text[:60],
                )
                opts.title = ""
            if opts.format == "docx":
                reference = Path(opts.reference) if opts.reference else None
                write_docx(
                    blocks, target, opts.title, reference, source, Path.cwd()
                )
            else:
                css = Path(opts.css).read_text(encoding="utf-8") if opts.css else None
                write_pdf(blocks, target, opts.title, css, source, Path.cwd())
        else:
            sheets = load_table_input(source, opts.sheet)
            write_xlsx(sheets, target)
    except MissingDependency as exc:
        log.error("dependance manquante : %s", exc)
        return 4
    except InvalidInput as exc:
        log.error("entree invalide : %s", exc)
        return 5
    except OSError as exc:
        log.error("ecriture impossible : %s", exc)
        return 6

    size = target.stat().st_size if target.is_file() else 0
    log.info("ecrit %s (%d octets) - %s", target, size, provenance())
    return 0


if __name__ == "__main__":
    sys.exit(main())
