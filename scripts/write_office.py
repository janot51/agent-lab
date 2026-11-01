#!/usr/bin/env python3
"""
agent-lab :: write_office.py  v2.3.0

Production de livrables. Seul point d'ecriture de format binaire de toute la
chaine : un agent n'ecrit jamais lui-meme un .docx, il appelle ceci.

Trois sorties, aucun service distant :
  docx  Markdown -> Word, avec gabarit de styles maison optionnel
  xlsx  JSON ou CSV -> classeur, entetes figees et formats numeriques
  pdf   Markdown -> PDF via l'API Story de PyMuPDF (plus besoin de LibreOffice)

Sous-ensemble Markdown reconnu : titres # a ######, paragraphes, listes a puces
et numerotees, tableaux a barres verticales, blocs de code encadres, citations,
regles horizontales, images `![alt](chemin)`, et en ligne **gras**, *italique*,
`code`, [lien](url). Un `![…](sources/…)` dans output/*.md est resolu depuis la
racine de l'affaire (CWD), pas seulement depuis le dossier du .md.
Les fragments LaTeX simples (`$\\rightarrow$`, `$120\\ \\Omega$`) sont aplatis en
Unicode (→, 120 Ω) hors blocs de code. Les formules display (`$$…$$`, `\\[…\\]`)
et les inline avec layout (`\\frac`, `\\sum`, …) sont rasterisees via matplotlib
mathtext (backend Agg, jamais usetex) en PNG embarques, sans ecrire de fichier.
Les fences mermaid / mmd sont rasterises via Playwright et le mermaid.min.js
vendorise (Edge / Chrome / Chromium local, aucun CDN). Echec
d'un diagramme : le fence est conserve, l'export continue. Le .md n'est pas
reecrit. Les commentaires d'ancrage `<!-- page:12 method:native -->` produits
par extract.py sont reconnus et convertis en marque de provenance discrete, ou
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
import os
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence

TOOL = "agent-lab/write_office.py"
VERSION = "2.3.0"

log = logging.getLogger("write_office")

ANCHOR_RE = re.compile(r"<!--\s*page:(\d+)\s+method:([\w-]+)([^>]*)-->")
IMAGE_LINE_RE = re.compile(
    r"^!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)\s*$"
)
INLINE_RE = re.compile(
    r"(\*\*.+?\*\*|__.+?__|\*[^*\n]+?\*|_[^_\n]+?_|`[^`\n]+?`|!?\[[^\]\n]*\]\([^)\n]+?\))"
)
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".tif", ".tiff", ".bmp"}
MAX_IMAGE_INCHES = 6.2
MATH_DPI = 200
MATH_SRC_PREFIX = "agent-lab-math:"
MATH_INLINE_RE = re.compile(r"@@MATH:(\d+)@@")
MERMAID_JS = Path(__file__).resolve().parent / "vendor" / "mermaid.min.js"
MERMAID_LANGS = frozenset({"mermaid", "mmd"})
MERMAID_TIMEOUT_MS = 15_000
MERMAID_LAUNCH_MS = 8_000
# Tests : assigner un callable (source) -> PNG | None pour eviter Playwright.
_MERMAID_RENDERER: Callable[[str], bytes | None] | None = None
LAYOUT_MATH_RE = re.compile(
    r"\\(frac|dfrac|tfrac|cfrac|sum|prod|int|iint|iiint|oint|sqrt|overline|binom)\b"
    r"|\\begin\s*\{"
)
_MATH_ENVS = (
    "pmatrix",
    "bmatrix",
    "vmatrix",
    "matrix",
    "aligned",
    "align*",
    "align",
    "cases",
)
_MATH_ENV_RE = re.compile(
    r"\\begin\{("
    + "|".join(re.escape(name) for name in _MATH_ENVS)
    + r")\}(.*?)\\end\{\1\}",
    re.DOTALL,
)
_MATH_DELIMS = {
    "pmatrix": ("(", ")"),
    "bmatrix": ("[", "]"),
    "vmatrix": ("|", "|"),
    "matrix": ("", ""),
    "aligned": ("", ""),
    "align": ("", ""),
    "align*": ("", ""),
    "cases": ("{", ""),
}
FENCE_RE = re.compile(r"(```.*?```|~~~.*?~~~)", re.DOTALL)
INLINE_CODE_RE = re.compile(r"(`[^`\n]+`)")
MATH_SPAN_RE = re.compile(
    r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|(?<!\$)\$(?!\$)(.+?)(?<!\$)\$(?!\$)",
    re.DOTALL,
)
WRAP_CMDS = (
    "operatorname",
    "mathrm",
    "mathbf",
    "mathit",
    "mathsf",
    "textrm",
    "textbf",
    "textit",
    "textup",
    "text",
    "mbox",
)
LATEX_MACROS = {
    "rightarrow": "→",
    "to": "→",
    "leftarrow": "←",
    "leftrightarrow": "↔",
    "Rightarrow": "⇒",
    "Leftarrow": "⇐",
    "Leftrightarrow": "⇔",
    "uparrow": "↑",
    "downarrow": "↓",
    "mapsto": "↦",
    "Omega": "Ω",
    "omega": "ω",
    "ohm": "Ω",
    "mu": "μ",
    "micro": "µ",
    "alpha": "α",
    "beta": "β",
    "gamma": "γ",
    "delta": "δ",
    "epsilon": "ε",
    "varepsilon": "ε",
    "zeta": "ζ",
    "eta": "η",
    "theta": "θ",
    "vartheta": "ϑ",
    "iota": "ι",
    "kappa": "κ",
    "lambda": "λ",
    "nu": "ν",
    "xi": "ξ",
    "pi": "π",
    "varpi": "ϖ",
    "rho": "ρ",
    "sigma": "σ",
    "tau": "τ",
    "upsilon": "υ",
    "phi": "φ",
    "varphi": "φ",
    "chi": "χ",
    "psi": "ψ",
    "Gamma": "Γ",
    "Delta": "Δ",
    "Theta": "Θ",
    "Lambda": "Λ",
    "Xi": "Ξ",
    "Pi": "Π",
    "Sigma": "Σ",
    "Phi": "Φ",
    "Psi": "Ψ",
    "ell": "ℓ",
    "hbar": "ℏ",
    "partial": "∂",
    "nabla": "∇",
    "infty": "∞",
    "pm": "±",
    "mp": "∓",
    "times": "×",
    "cdot": "·",
    "bullet": "•",
    "circ": "°",
    "degree": "°",
    "deg": "°",
    "ldots": "…",
    "cdots": "⋯",
    "leq": "≤",
    "le": "≤",
    "geq": "≥",
    "ge": "≥",
    "neq": "≠",
    "ne": "≠",
    "approx": "≈",
    "sim": "∼",
    "simeq": "≃",
    "equiv": "≡",
    "propto": "∝",
    "forall": "∀",
    "exists": "∃",
    "in": "∈",
    "notin": "∉",
    "subset": "⊂",
    "cap": "∩",
    "cup": "∪",
    "oplus": "⊕",
    "otimes": "⊗",
    "perp": "⊥",
    "parallel": "∥",
    "angle": "∠",
    "sum": "∑",
    "prod": "∏",
    "int": "∫",
    "sqrt": "√",
}
_MACRO_NAMES = sorted(LATEX_MACROS, key=len, reverse=True)
MACRO_RE = re.compile(
    r"\\(" + "|".join(re.escape(n) for n in _MACRO_NAMES) + r")(?![A-Za-z])\*?"
)
WRAP_RE = re.compile(
    r"\\(" + "|".join(sorted(WRAP_CMDS, key=len, reverse=True)) + r")\s*\{([^{}]*)\}"
)
FRAC_RE = re.compile(r"\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}")
SQRT_RE = re.compile(r"\\sqrt\s*(?:\[([^{}\]]*)\])?\s*\{([^{}]+)\}")
SI_RE = re.compile(r"\\(?:SI|si)\s*\{([^{}]+)\}\s*\{([^{}]+)\}")
SPACE_CMDS_RE = re.compile(r"\\[,;:!]|\\ |\\quad|\\qquad|~")
SUP_TRANS = str.maketrans("0123456789+-=()ni", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ")
SUB_TRANS = str.maketrans(
    "0123456789+-=()aeoxhklmnpst", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜ"
)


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


def _script_chars(body: str, table: dict[int, int]) -> str | None:
    if body.startswith("{") and body.endswith("}") and len(body) >= 2:
        body = body[1:-1]
    mapped: list[str] = []
    for char in body:
        if char in " \t":
            continue
        code = ord(char)
        if code not in table:
            return None
        mapped.append(chr(table[code]))
    return "".join(mapped) if mapped else None


def decode_tex(inner: str) -> str:
    """Aplatit un fragment TeX en Unicode. Inconnu : on laisse le texte lisible."""
    text = inner.strip()
    text = re.sub(r"\\(left|right)(?![A-Za-z])\s*", "", text)
    text = re.sub(r"\\begin\{[^{}]+\}", "", text)
    text = re.sub(r"\\end\{[^{}]+\}", "", text)
    text = text.replace("\\\\", " ").replace("&", " ")
    for _ in range(4):
        updated = WRAP_RE.sub(r"\2", text)
        updated = SI_RE.sub(r"\1 \2", updated)
        updated = FRAC_RE.sub(r"\1/\2", updated)
        updated = SQRT_RE.sub(r"√\2", updated)
        if updated == text:
            break
        text = updated
    text = MACRO_RE.sub(lambda match: LATEX_MACROS[match.group(1)], text)
    text = SPACE_CMDS_RE.sub(" ", text)

    def repl_sup(match: re.Match[str]) -> str:
        body = match.group(1) or match.group(2)
        mapped = _script_chars(body, SUP_TRANS)
        return mapped if mapped is not None else f"^{body}"

    def repl_sub(match: re.Match[str]) -> str:
        body = match.group(1) or match.group(2)
        mapped = _script_chars(body, SUB_TRANS)
        return mapped if mapped is not None else f"_{body}"

    text = re.sub(r"\^\{([^{}]+)\}|\^([A-Za-z0-9+\-])", repl_sup, text)
    text = re.sub(r"_\{([^{}]+)\}|_([A-Za-z0-9+\-])", repl_sub, text)
    text = re.sub(r"\{([^{}]+)\}", r"\1", text)
    text = text.replace("\\{", "{").replace("\\}", "}")
    text = re.sub(r" {2,}", " ", text)
    return text.strip()


def _unescape_tex_chunk(text: str) -> str:
    def repl_math(match: re.Match[str]) -> str:
        inner = next(g for g in match.groups() if g is not None)
        return decode_tex(inner)

    text = MATH_SPAN_RE.sub(repl_math, text)
    text = MACRO_RE.sub(lambda match: LATEX_MACROS[match.group(1)], text)
    text = SPACE_CMDS_RE.sub(" ", text)
    return text


def unescape_latex_markdown(text: str) -> str:
    """Remplace le LaTeX inline par de l'Unicode, hors fences et `code`."""
    pieces: list[str] = []
    for index, fence in enumerate(FENCE_RE.split(text)):
        if index % 2 == 1:
            pieces.append(fence)
            continue
        inner: list[str] = []
        for j, chunk in enumerate(INLINE_CODE_RE.split(fence)):
            inner.append(chunk if j % 2 == 1 else _unescape_tex_chunk(chunk))
        pieces.append("".join(inner))
    return "".join(pieces)


# --------------------------------------------------------------------------- #
# Formules display : matplotlib mathtext -> PNG en memoire (jamais usetex)
# --------------------------------------------------------------------------- #
_MPL_READY = False


def _ensure_mathtext() -> None:
    global _MPL_READY
    if _MPL_READY:
        return
    os.environ.setdefault("MPLBACKEND", "Agg")
    try:
        import matplotlib as mpl
    except ImportError as exc:
        raise MissingDependency(f"matplotlib absent : {exc}") from exc
    mpl.use("Agg")
    mpl.rcParams["mathtext.fontset"] = "stix"
    mpl.rcParams["mathtext.default"] = "it"
    _MPL_READY = True


def png_width_inches(data: bytes, max_inches: float = MAX_IMAGE_INCHES) -> float:
    width = 200
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        width = int.from_bytes(data[16:20], "big")
    return min(max(width / float(MATH_DPI), 0.35), max_inches)


def png_box_pt(data: bytes, max_inches: float = MAX_IMAGE_INCHES) -> tuple[float, float]:
    """Taille CSS en points : meme metrique que Word (pixels / MATH_DPI)."""
    w_px, h_px = _png_size(data)
    w_in = png_width_inches(data, max_inches)
    aspect = (h_px / w_px) if w_px else 1.0
    return w_in * 72.0, w_in * aspect * 72.0


def normalize_tex(tex: str) -> str:
    """mathtext refuse les retours a la ligne et ignore \\cfrac / AMS."""
    text = tex.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]*\n[ \t]*", " ", text)
    text = re.sub(r" {2,}", " ", text).strip()
    text = re.sub(r"\\cfrac\b", r"\\frac", text)
    return text


def _png_size(data: bytes) -> tuple[int, int]:
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    return 1, 1


def _open_rgba(data: bytes):
    from PIL import Image

    image = Image.open(io.BytesIO(data))
    if image.mode != "RGBA":
        image = image.convert("RGBA")
    return image


def _png_bytes(image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def _hstack_pngs(blobs: list[bytes], gap_px: int = 8) -> bytes:
    from PIL import Image

    images = [_open_rgba(blob) for blob in blobs if blob]
    if not images:
        raise ValueError("aucune image a assembler")
    if len(images) == 1:
        return _png_bytes(images[0])
    height = max(im.height for im in images)
    width = sum(im.width for im in images) + gap_px * (len(images) - 1)
    canvas = Image.new("RGBA", (width, height), (255, 255, 255, 0))
    x = 0
    for im in images:
        canvas.paste(im, (x, (height - im.height) // 2), im)
        x += im.width + gap_px
    return _png_bytes(canvas)


def _grid_pngs(rows: list[list[bytes]], col_gap: int = 10, row_gap: int = 4) -> bytes:
    from PIL import Image

    if not rows:
        raise ValueError("matrice vide")
    width_cols = max(len(row) for row in rows)
    padded = [list(row) + [b""] * (width_cols - len(row)) for row in rows]
    opened: list[list] = []
    col_w = [0] * width_cols
    row_h = [0] * len(padded)
    for r, row in enumerate(padded):
        opened_row = []
        for c, blob in enumerate(row):
            im = _open_rgba(blob) if blob else Image.new("RGBA", (1, 1), (255, 255, 255, 0))
            opened_row.append(im)
            col_w[c] = max(col_w[c], im.width)
            row_h[r] = max(row_h[r], im.height)
        opened.append(opened_row)
    width = sum(col_w) + col_gap * max(width_cols - 1, 0)
    height = sum(row_h) + row_gap * max(len(opened) - 1, 0)
    canvas = Image.new("RGBA", (max(width, 1), max(height, 1)), (255, 255, 255, 0))
    y = 0
    for r, row in enumerate(opened):
        x = 0
        for c, im in enumerate(row):
            canvas.paste(
                im,
                (x + (col_w[c] - im.width) // 2, y + (row_h[r] - im.height) // 2),
                im,
            )
            x += col_w[c] + col_gap
        y += row_h[r] + row_gap
    return _png_bytes(canvas)


def _delimiter_png(char: str, height_px: int) -> bytes:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    h_in = max(height_px / float(MATH_DPI), 0.28)
    w_in = max(h_in * 0.22, 0.10)
    fig = Figure(figsize=(w_in, h_in), dpi=MATH_DPI)
    FigureCanvasAgg(fig)
    fig.patch.set_facecolor("white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.text(
        0.5,
        0.5,
        char,
        fontsize=max(10, h_in * 72 * 0.88),
        ha="center",
        va="center",
        color="black",
    )
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=MATH_DPI, facecolor="white")
    return buf.getvalue()


def _split_tex_rows(body: str) -> list[str]:
    parts = re.split(r"\\\\", body)
    return [p.strip() for p in parts if p.strip()]


def _math_to_png(body: str, *, display: bool) -> bytes:
    from matplotlib.font_manager import FontProperties
    from matplotlib.mathtext import math_to_image

    chunk = body.strip()
    chunk = re.sub(r"\\right\.", "", chunk).strip()
    if not chunk:
        raise ValueError("fragment TeX vide")
    math = rf"${chunk}$"
    buf = io.BytesIO()
    prop = FontProperties(size=14 if display else 11)
    math_to_image(math, buf, dpi=MATH_DPI, format="png", prop=prop)
    data = buf.getvalue()
    if len(data) < 32:
        raise ValueError("PNG mathtext vide")
    return data


def _strip_unmatched_delims(chunk: str) -> str:
    """Ote \\left / \\right orphelins qui entouraient un environnement deja extrait."""
    chunk = chunk.strip(" ,")
    chunk = re.sub(r"\\left\s*\\?\{", "", chunk)
    chunk = re.sub(r"\\right\s*\\?\.?", "", chunk)
    chunk = re.sub(r"\\left\s*", "", chunk)
    chunk = re.sub(r"\\right\s*", "", chunk)
    return chunk.strip(" ,")


def _render_env_png(
    env: str,
    body: str,
    *,
    display: bool,
    left: str | None = None,
    right: str | None = None,
) -> bytes:
    rows = _split_tex_rows(body)
    cells = [re.split(r"&", row) for row in rows]
    png_rows: list[list[bytes]] = []
    for row in cells:
        png_rows.append(
            [_math_to_png(cell.strip() or r"\;", display=False) for cell in row]
        )
    grid = _grid_pngs(png_rows)
    default_l, default_r = _MATH_DELIMS.get(env, ("", ""))
    if left is None:
        left = default_l
    if right is None:
        right = default_r
    _, height = _png_size(grid)
    parts: list[bytes] = []
    if left:
        parts.append(_delimiter_png(left, height))
    parts.append(grid)
    if right:
        parts.append(_delimiter_png(right, height))
    return _hstack_pngs(parts)


def _render_tex_with_envs(body: str, *, display: bool) -> bytes:
    parts: list[bytes] = []
    pos = 0
    for match in _MATH_ENV_RE.finditer(body):
        raw_chunk = body[pos : match.start()]
        brace = bool(re.search(r"\\left\s*\\?\{", raw_chunk))
        chunk = _strip_unmatched_delims(raw_chunk)
        if chunk:
            parts.append(_math_to_png(chunk, display=display))
        left = "{" if brace and match.group(1) in {"aligned", "align", "align*"} else None
        parts.append(
            _render_env_png(
                match.group(1), match.group(2), display=display, left=left
            )
        )
        pos = match.end()
    if pos < len(body):
        chunk = _strip_unmatched_delims(body[pos:])
        if chunk:
            parts.append(_math_to_png(chunk, display=display))
    if not parts:
        raise ValueError("environnement mathématique vide")
    return _hstack_pngs(parts)


def render_mathtext_png(tex: str, *, display: bool) -> bytes:
    """Compose un fragment TeX. Leve ValueError si mathtext refuse la formule."""
    _ensure_mathtext()
    body = normalize_tex(tex)
    if _MATH_ENV_RE.search(body):
        return _render_tex_with_envs(body, display=display)
    return _math_to_png(body, display=display)


def try_render_math(tex: str, display: bool) -> bytes | None:
    try:
        return render_mathtext_png(tex, display=display)
    except MissingDependency:
        raise
    except Exception as exc:
        log.warning("formule non composee : %s (%s)", tex.replace("\n", " ")[:80], exc)
        return None


def needs_layout_math(tex: str) -> bool:
    return bool(LAYOUT_MATH_RE.search(tex))


def materialize_math(text: str) -> tuple[str, list[bytes]]:
    """Rasterise $$ / \\[ \\] et les $…$ avec layout. Le .md source n'est pas reecrit."""
    store: list[bytes] = []

    def repl(match: re.Match[str]) -> str:
        display = match.group(1) is not None or match.group(2) is not None
        inner = next(g for g in match.groups() if g is not None)
        if not display and not needs_layout_math(inner):
            return match.group(0)
        png = try_render_math(inner, display)
        if png is None:
            return decode_tex(inner)
        idx = len(store)
        store.append(png)
        if display:
            return f"\n\n![]({MATH_SRC_PREFIX}{idx})\n\n"
        return f"@@MATH:{idx}@@"

    pieces: list[str] = []
    for index, fence in enumerate(FENCE_RE.split(text)):
        if index % 2 == 1:
            pieces.append(fence)
            continue
        inner: list[str] = []
        for j, chunk in enumerate(INLINE_CODE_RE.split(fence)):
            inner.append(chunk if j % 2 == 1 else MATH_SPAN_RE.sub(repl, chunk))
        pieces.append("".join(inner))
    return "".join(pieces), store


def bind_math_images(blocks: list[Block], store: list[bytes]) -> None:
    for block in blocks:
        if block.kind != "image" or not block.src.startswith(MATH_SRC_PREFIX):
            continue
        try:
            idx = int(block.src.split(":", 1)[1])
        except ValueError:
            continue
        if 0 <= idx < len(store):
            block.image_bytes = store[idx]
            block.text = ""


def collect_math_indices(blocks: list[Block]) -> set[int]:
    found: set[int] = set()

    def scan(value: str) -> None:
        for match in MATH_INLINE_RE.finditer(value or ""):
            found.add(int(match.group(1)))

    for block in blocks:
        scan(block.text)
        scan(block.src)
        if block.src.startswith(MATH_SRC_PREFIX):
            try:
                found.add(int(block.src.split(":", 1)[1]))
            except ValueError:
                pass
        for item in block.items or []:
            scan(item)
        for row in block.rows or []:
            for cell in row:
                scan(cell)
    return found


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
    image_bytes: bytes | None = None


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


def mermaid_language(language: str) -> bool:
    parts = (language or "").strip().split()
    return bool(parts) and parts[0].lower() in MERMAID_LANGS


def _apply_mermaid_png(block: Block, png: bytes) -> None:
    block.kind = "image"
    block.text = ""
    block.language = ""
    block.src = "agent-lab-mermaid"
    block.image_bytes = png


def probe_mermaid_browser() -> str | None:
    """Nom du canal Playwright qui demarre, ou None."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    try:
        with sync_playwright() as playwright:
            browser, channel = _launch_mermaid_browser(playwright)
            if browser is None:
                return None
            browser.close()
            return channel
    except Exception:
        return None


def _launch_mermaid_browser(playwright: Any) -> tuple[Any, str | None]:
    last: Exception | None = None
    # Chrome systeme pend souvent derriere un SSO d'entreprise : on le
    # tente en dernier. Edge d'abord, puis le Chromium Playwright.
    attempts: list[tuple[str, dict[str, Any]]] = [
        ("msedge", {"channel": "msedge"}),
        ("chromium", {}),
        ("chrome", {"channel": "chrome"}),
    ]
    for name, extra in attempts:
        try:
            return (
                playwright.chromium.launch(
                    headless=True, timeout=MERMAID_LAUNCH_MS, **extra
                ),
                name,
            )
        except Exception as exc:
            last = exc
            log.debug("canal mermaid %s indisponible : %s", name, exc)
    log.debug("aucun navigateur mermaid : %s", last)
    return None, None


def _render_mermaid_png(page: Any, source: str) -> bytes | None:
    page.evaluate(
        """async (source) => {
            const root = document.getElementById('graph');
            root.replaceChildren();
            const id = 'mmd-' + Math.random().toString(36).slice(2, 10);
            const { svg } = await mermaid.render(id, source);
            root.innerHTML = svg;
            if (!root.querySelector('svg')) {
                throw new Error('svg absent');
            }
        }""",
        source,
    )
    return page.locator("#graph").screenshot(type="png", omit_background=False)


def rasterize_mermaid(blocks: list[Block]) -> None:
    """Remplace les fences mermaid par des PNG en memoire. Le .md n'est pas reecrit."""
    targets = [
        block
        for block in blocks
        if block.kind == "code" and mermaid_language(block.language)
    ]
    if not targets:
        return

    renderer = _MERMAID_RENDERER
    if renderer is not None:
        for block in targets:
            try:
                png = renderer(block.text)
            except Exception as exc:
                log.warning("diagramme mermaid non compose : %s", exc)
                continue
            if png:
                _apply_mermaid_png(block, png)
            else:
                log.warning("diagramme mermaid non compose, fence conserve")
        return

    if not MERMAID_JS.is_file():
        log.warning("mermaid.min.js absent : fences conserves (%s)", MERMAID_JS)
        return
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log.warning("playwright absent : fences mermaid conserves")
        return

    try:
        with sync_playwright() as playwright:
            browser, channel = _launch_mermaid_browser(playwright)
            if browser is None:
                log.warning("aucun navigateur mermaid : fences conserves")
                return
            log.info("rendu mermaid via %s", channel)
            try:
                context = browser.new_context(
                    device_scale_factor=2,
                    viewport={"width": 1400, "height": 900},
                )
                page = context.new_page()
                page.set_default_timeout(MERMAID_TIMEOUT_MS)
                page.set_content(
                    "<!DOCTYPE html><html><head><meta charset='utf-8'></head>"
                    "<body style='margin:0;padding:16px;background:#fff;'>"
                    "<div id='graph'></div></body></html>",
                    wait_until="load",
                )
                page.add_script_tag(path=str(MERMAID_JS))
                page.wait_for_function(
                    "() => window.mermaid && typeof window.mermaid.render === 'function'"
                )
                page.evaluate(
                    """() => mermaid.initialize({
                        startOnLoad: false,
                        theme: 'neutral',
                        securityLevel: 'strict',
                        fontFamily: 'Arial, sans-serif'
                    })"""
                )
                for block in targets:
                    source = (block.text or "").strip()
                    if not source:
                        log.warning("fence mermaid vide, ignore")
                        continue
                    try:
                        png = _render_mermaid_png(page, source)
                    except Exception as exc:
                        log.warning(
                            "diagramme mermaid non compose : %s",
                            str(exc).replace("\n", " ")[:120],
                        )
                        continue
                    if png:
                        _apply_mermaid_png(block, png)
            finally:
                browser.close()
    except Exception as exc:
        log.warning("rendu mermaid impossible : %s", exc)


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
def _load_citation_helpers():
    scripts = Path(__file__).resolve().parent
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    from check_citations import _CITE_MATCHERS  # noqa: WPS433
    from open_source import resolve_openable, resolve_pdf  # noqa: WPS433

    return _CITE_MATCHERS, resolve_pdf, resolve_openable


def _load_cite_render():
    scripts = Path(__file__).resolve().parent
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import cite_render  # noqa: WPS433

    return cite_render


def _load_cite_methods():
    scripts = Path(__file__).resolve().parent
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import cite_methods  # noqa: WPS433

    return cite_methods


def _build_cite_plan(
    source: Path,
    case: Path,
    *,
    links: bool,
    cite_style: str,
    trace: bool = False,
) -> dict | None:
    if not links or cite_style != "numero":
        if trace:
            log.warning("--trace ignore : pas de citations numerotees (--no-links ou --cite-style chemin)")
        return None
    cite_render = _load_cite_render()
    plan = cite_render.render_plan(source.resolve(), case, with_title=True, with_trace=trace)
    if plan.get("skip") or not plan.get("cites"):
        return None
    if trace:
        plan["trace_lines"] = cite_render.trace_lines(plan)
    return plan


def _cite_label(numbered: dict) -> str:
    """[n p.N], suivi de * quand la page est a confirmer (vlm, ocr, none, vlm conteste)."""
    star = "*" if numbered.get("status") == "à confirmer" else ""
    return f"[{numbered['num']} p.{numbered['page']}{star}]"


def _sources_rows(cite_plan: dict) -> list[tuple[str, ...]]:
    """Lignes du tableau Sources : une par document + page.

    Colonnes : N°, Document, Titre / édition / date, Page, Méthode, Statut, Chemin.
    Titre et chemin ne figurent que sur la premiere ligne de chaque document.
    """
    cite_render = _load_cite_render()
    rows: list[tuple[str, ...]] = []
    seen: set[int] = set()
    for row in cite_plan.get("source_pages") or []:
        first = row["num"] not in seen
        seen.add(row["num"])
        title = row.get("title") or ""
        edition = row.get("edition") or "—"
        if title and title != "—":
            meta = f"{title} · {edition}" if edition != "—" else title
        else:
            meta = edition
        rows.append(
            (
                str(row["num"]),
                str(row["label"]),
                meta if first else "",
                str(row["page"]),
                str(row.get("method_label") or "—"),
                cite_render.status_cell(row),
                str(row.get("path") or "") if first else "",
            )
        )
    return rows


SOURCES_HEADERS = ("N°", "Document", "Titre / édition / date", "Page", "Méthode", "Statut", "Chemin")


def _legend_lines(cite_plan: dict) -> list[str]:
    lines = [f"{entry['key']} : {entry['text']}" for entry in cite_plan.get("legend") or []]
    if any(row.get("status") == "à confirmer" for row in cite_plan.get("source_pages") or []):
        lines.append(str(cite_plan.get("asterisk_note") or ""))
    return [line for line in lines if line]


def _cite_lookup(cite_plan: dict | None) -> tuple[dict[tuple[str, int], dict], dict[str, dict]]:
    by_raw_rank: dict[tuple[str, int], dict] = {}
    first_by_raw: dict[str, dict] = {}
    if not cite_plan:
        return by_raw_rank, first_by_raw
    for entry in cite_plan.get("cites", []):
        key = (entry["raw"], int(entry["rank"]))
        by_raw_rank[key] = entry
        first_by_raw.setdefault(entry["raw"], entry)
    return by_raw_rank, first_by_raw


def _relative_link(from_file: Path, target: Path) -> str:
    return os.path.relpath(target.resolve(), start=from_file.parent.resolve()).replace("\\", "/")


def _docx_cite_target(out_path: Path, target: Path, page: int) -> str:
    """Cible Word. Une parenthèse ou un espace brut coupe l'adresse au clic,
    et le lien ouvre un autre fichier. La page d'un PDF est le fragment
    ``#page=N`` (1-based, la même que l'étiquette ``p.N``). Un document
    bureautique n'a pas de page."""
    encoded = (
        _relative_link(out_path, target)
        .replace("%", "%25")
        .replace("#", "%23")
        .replace(" ", "%20")
        .replace("(", "%28")
        .replace(")", "%29")
    )
    if target.suffix.lower() == ".pdf":
        return f"{encoded}#page={page}"
    return encoded


def _paragraph_hyperlink(paragraph, url: str, text: str, tooltip: str | None = None) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.opc.constants import RELATIONSHIP_TYPE as RT

    part = paragraph.part
    r_id = part.relate_to(url, RT.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)
    if tooltip:
        hyperlink.set(qn("w:tooltip"), tooltip[:255])
    run = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = text
    run.append(t)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def _add_styled_runs(
    paragraph,
    text: str,
    *,
    links: bool = True,
    case: Path | None = None,
    out_path: Path | None = None,
    cite_plan: dict | None = None,
    cite_state: dict[str, int] | None = None,
) -> None:
    if links and case is not None and out_path is not None:
        cite_matchers, _resolve_pdf, resolve_openable = _load_citation_helpers()
        by_raw_rank, first_by_raw = _cite_lookup(cite_plan)
        state = cite_state if cite_state is not None else {}
        cursor = 0
        matches = sorted(
            [match for pattern in cite_matchers for match in pattern.finditer(text)],
            key=lambda m: m.start(),
        )
        for match in matches:
            if match.start() < cursor:
                continue
            mstart, mend = match.start(), match.end()
            label = match.group(0)
            numbered = None
            raw = None
            if cite_plan:
                if (
                    mstart > 0
                    and text[mstart - 1] == "["
                    and mend < len(text)
                    and text[mend] == "]"
                ):
                    raw = text[mstart - 1 : mend + 1]
                    rank = state.get(raw, 0)
                    numbered = by_raw_rank.get((raw, rank)) or first_by_raw.get(raw)
                    if numbered:
                        state[raw] = rank + 1

            if not numbered:
                before = text[cursor:mstart]
                if before:
                    for style, chunk in inline_tokens(before):
                        run = paragraph.add_run(chunk)
                        if style == "b":
                            run.bold = True
                        elif style == "i":
                            run.italic = True
                        elif style == "code":
                            run.font.name = "Consolas"
                if match.group(0).lower().endswith("#calcul"):
                    paragraph.add_run(label)
                elif match.groupdict().get("page") is None:
                    paragraph.add_run(label)
                else:
                    cite_path = match.group("path").replace("\\", "/")
                    if cite_path.startswith("../"):
                        cite_path = cite_path[3:]
                    page = int(match.group("page"))
                    target, err = resolve_openable(case, cite_path, page)
                    if target is not None:
                        href = _docx_cite_target(out_path, target, page)
                        _paragraph_hyperlink(paragraph, href, label)
                    else:
                        paragraph.add_run(label)
                        if err:
                            log.warning("lien docx ignore : %s", err)
                cursor = mend
                continue

            start, end = mstart - 1, mend + 1
            before = text[cursor:start]
            if before:
                for style, chunk in inline_tokens(before):
                    run = paragraph.add_run(chunk)
                    if style == "b":
                        run.bold = True
                    elif style == "i":
                        run.italic = True
                    elif style == "code":
                        run.font.name = "Consolas"
            cite_path = match.group("path").replace("\\", "/")
            if cite_path.startswith("../"):
                cite_path = cite_path[3:]
            page = int(match.group("page"))
            target, err = resolve_openable(case, cite_path, page)
            visible = _cite_label(numbered)
            if target is not None:
                href = _docx_cite_target(out_path, target, page)
                tooltip = numbered.get("office")
                _paragraph_hyperlink(paragraph, href, visible, tooltip=tooltip)
            else:
                paragraph.add_run(visible)
                if err:
                    log.warning("lien docx ignore : %s", err)
            cursor = end
        tail = text[cursor:]
        if tail:
            for style, chunk in inline_tokens(tail):
                run = paragraph.add_run(chunk)
                if style == "b":
                    run.bold = True
                elif style == "i":
                    run.italic = True
                elif style == "code":
                    run.font.name = "Consolas"
        return
    for style, chunk in inline_tokens(text):
        run = paragraph.add_run(chunk)
        if style == "b":
            run.bold = True
        elif style == "i":
            run.italic = True
        elif style == "code":
            run.font.name = "Consolas"


def add_runs(
    paragraph,
    text: str,
    math_store: list[bytes] | None = None,
    *,
    links: bool = True,
    case: Path | None = None,
    out_path: Path | None = None,
    cite_plan: dict | None = None,
    cite_state: dict[str, int] | None = None,
) -> None:
    parts = MATH_INLINE_RE.split(text)
    if len(parts) == 1:
        _add_styled_runs(
            paragraph,
            text,
            links=links,
            case=case,
            out_path=out_path,
            cite_plan=cite_plan,
            cite_state=cite_state,
        )
        return
    from docx.shared import Inches

    for index, part in enumerate(parts):
        if index % 2 == 1:
            idx = int(part)
            if math_store is None or not (0 <= idx < len(math_store)):
                paragraph.add_run("[formule]")
                continue
            data = math_store[idx]
            try:
                paragraph.add_run().add_picture(
                    io.BytesIO(data), width=Inches(png_width_inches(data))
                )
            except Exception as exc:
                log.warning("formule inline non inseree : %s", exc)
                paragraph.add_run("[formule]")
        elif part:
            _add_styled_runs(
                paragraph,
                part,
                links=links,
                case=case,
                out_path=out_path,
                cite_plan=cite_plan,
                cite_state=cite_state,
            )


def style_or_none(document, *names: str):
    available = {s.name for s in document.styles}
    for name in names:
        if name in available:
            return name
    return None


def _pdf_literal(text: str) -> str:
    """Contenu d'une chaine PDF `(...)`. Les parentheses d'un nom de fichier
    coupent sinon le lien, et les liens suivants du fichier deviennent faux."""
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _merge_line_rects(rects: list) -> list:
    import pymupdf

    ordered = sorted(rects, key=lambda rect: (round(rect.y0, 1), rect.x0))
    merged = []
    for rect in ordered:
        if (
            merged
            and abs(merged[-1].y0 - rect.y0) < 1.5
            and rect.x0 <= merged[-1].x1 + 2
        ):
            prev = merged[-1]
            merged[-1] = pymupdf.Rect(
                min(prev.x0, rect.x0),
                min(prev.y0, rect.y0),
                max(prev.x1, rect.x1),
                max(prev.y1, rect.y1),
            )
        else:
            merged.append(pymupdf.Rect(rect))
    return merged


def _stamp_citation_links(document, hits: list[tuple[int, str, object]], targets: list[tuple[str, int]]) -> None:
    import pymupdf

    grouped: dict[tuple[int, int], list] = {}
    for page_index, href, rect in hits:
        try:
            index = int(str(href).split(":", 1)[1])
        except (IndexError, ValueError):
            continue
        if not 0 <= index < len(targets):
            continue
        grouped.setdefault((page_index, index), []).append(rect)
    for (page_index, index), rects in grouped.items():
        if page_index < 0 or page_index >= document.page_count:
            continue
        file_rel, page_num = targets[index]
        page = document[page_index]
        for rect in _merge_line_rects(rects):
            page.insert_link(
                {
                    "kind": pymupdf.LINK_GOTOR,
                    "from": rect,
                    "file": _pdf_literal(file_rel),
                    "page": page_num,
                    "to": pymupdf.Point(0, 0),
                    "zoom": 0,
                }
            )


def _append_sources_table(document, cite_plan: dict, table_style: str | None) -> None:
    rows = _sources_rows(cite_plan)
    if not rows:
        return
    title_style = style_or_none(document, "Heading 2", "Titre 2")
    document.add_paragraph("Sources", style=title_style) if title_style else document.add_paragraph("Sources")
    table = document.add_table(rows=len(rows) + 1, cols=len(SOURCES_HEADERS))
    if table_style:
        table.style = table_style
    for col, heading in enumerate(SOURCES_HEADERS):
        table.cell(0, col).text = heading
        for run in table.cell(0, col).paragraphs[0].runs:
            run.bold = True
    for row_index, values in enumerate(rows, start=1):
        for col, value in enumerate(values):
            table.cell(row_index, col).text = value
    legend = _legend_lines(cite_plan)
    if legend:
        document.add_paragraph("Légende")
        bullet = style_or_none(document, "List Bullet", "Liste a puces")
        for line in legend:
            document.add_paragraph(line, style=bullet) if bullet else document.add_paragraph(f"- {line}")
    trace = cite_plan.get("trace_lines") or []
    if trace:
        document.add_paragraph("Traçabilité", style=title_style) if title_style else document.add_paragraph("Traçabilité")
        bullet = style_or_none(document, "List Bullet", "Liste a puces")
        for line in trace:
            document.add_paragraph(line, style=bullet) if bullet else document.add_paragraph(f"- {line}")


def write_docx(
    blocks: list[Block],
    out: Path,
    title: str,
    reference: Path | None,
    md_path: Path | None = None,
    cwd: Path | None = None,
    math_store: list[bytes] | None = None,
    links: bool = True,
    cite_plan: dict | None = None,
) -> None:
    try:
        import docx
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Inches, Pt
    except ImportError as exc:
        raise MissingDependency(f"python-docx absent : {exc}") from exc
    cwd = cwd or Path.cwd()
    case = cwd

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
    cite_state: dict[str, int] = {}

    for block in blocks:
        if block.kind == "heading":
            document.add_heading(block.text, level=min(block.level, 6))
        elif block.kind == "para":
            add_runs(
                document.add_paragraph(),
                block.text,
                math_store,
                links=links,
                case=case,
                out_path=out,
                cite_plan=cite_plan,
                cite_state=cite_state,
            )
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
                add_runs(
                    paragraph,
                    item,
                    math_store,
                    links=links,
                    case=case,
                    out_path=out,
                    cite_plan=cite_plan,
                    cite_state=cite_state,
                )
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
                    add_runs(
                        cell.paragraphs[0],
                        value.replace("\\|", "|"),
                        math_store,
                        links=links,
                        case=case,
                        out_path=out,
                        cite_plan=cite_plan,
                        cite_state=cite_state,
                    )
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
            add_runs(
                paragraph,
                block.text,
                math_store,
                links=links,
                case=case,
                out_path=out,
                cite_plan=cite_plan,
                cite_state=cite_state,
            )
        elif block.kind == "anchor":
            paragraph = document.add_paragraph()
            run = paragraph.add_run(block.text)
            run.italic = True
            run.font.size = Pt(8)
            paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        elif block.kind == "image":
            if block.image_bytes:
                try:
                    document.add_picture(
                        io.BytesIO(block.image_bytes),
                        width=Inches(png_width_inches(block.image_bytes)),
                    )
                except Exception as exc:
                    log.warning("formule non inseree : %s", exc)
                    paragraph = document.add_paragraph()
                    run = paragraph.add_run("[formule non inseree]")
                    run.italic = True
            else:
                path = resolve_image(block.src, md_path, cwd)
                if path is None:
                    log.warning("image introuvable : %s", block.src)
                    paragraph = document.add_paragraph()
                    run = paragraph.add_run(f"[image introuvable: {block.src}]")
                    run.italic = True
                else:
                    try:
                        document.add_picture(
                            str(path), width=Inches(image_width_inches(path))
                        )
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

    if cite_plan:
        _append_sources_table(document, cite_plan, table_style)

    document.core_properties.comments = provenance()
    if title:
        document.core_properties.title = title
    out.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(out))


# --------------------------------------------------------------------------- #
# Markdown -> HTML -> PDF, par l'API Story de PyMuPDF
# --------------------------------------------------------------------------- #
@dataclass
class StoryImg:
    name: str
    width_pt: float = 0.0
    height_pt: float = 0.0


DEFAULT_CSS = """
body { font-family: sans-serif; font-size: 10pt; line-height: 1.35; }
a { color: #0645ad; text-decoration: underline; }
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
img.math-display { display: block; margin: 4pt auto; max-width: 100%; }
img.math-inline { display: inline; vertical-align: middle; margin: 0 1pt; }
hr { border: 0; border-top: 0.5pt solid #999999; }
"""


def _story_img_tag(img: StoryImg, alt: str, css: str) -> str:
    class_attr = f' class="{css}"' if css else ""
    alt_attr = _html.escape(alt)
    src = _html.escape(img.name)
    if img.width_pt > 0 and img.height_pt > 0:
        width = max(1, int(round(img.width_pt)))
        height = max(1, int(round(img.height_pt)))
        # MuPDF Story : 1 px d'attribut = 1 pt. On passe donc la taille Word.
        return (
            f'<img{class_attr} src="{src}" alt="{alt_attr}" '
            f'width="{width}" height="{height}"/>'
        )
    return f'<img{class_attr} src="{src}" alt="{alt_attr}"/>'


def _styled_html(text: str) -> str:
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


def _citation_spans(text: str) -> list[tuple[int, int, re.Match[str], str]]:
    """Citations hors du parseur gras/italique.

    Un `_` de nom de fichier (`ECSS_Rev`) est sinon lu comme de l'italique
    des qu'une deuxieme citation en contient un dans le meme paragraphe.
    Les crochets colles a la citation font partie de la zone cliquable.
    """
    cite_matchers, _resolve_pdf, _resolve_openable = _load_citation_helpers()
    matches = sorted(
        [match for pattern in cite_matchers for match in pattern.finditer(text)],
        key=lambda match: match.start(),
    )
    spans: list[tuple[int, int, re.Match[str], str]] = []
    cursor = 0
    for match in matches:
        if match.start() < cursor:
            continue
        start, end = match.start(), match.end()
        if start > cursor and text[start - 1] == "[":
            start -= 1
        if end < len(text) and text[end] == "]":
            end += 1
        kind = "calcul" if match.group(0).lower().endswith("#calcul") else "page"
        spans.append((start, end, match, kind))
        cursor = end
    return spans


def _html_with_cites(
    text: str,
    cite_href,
    cite_plan: dict | None = None,
    cite_state: dict[str, int] | None = None,
) -> str:
    spans = _citation_spans(text)
    if not spans:
        return _styled_html(text)
    by_raw_rank, first_by_raw = _cite_lookup(cite_plan)
    state = cite_state if cite_state is not None else {}
    out: list[str] = []
    cursor = 0
    for start, end, match, kind in spans:
        if start > cursor:
            out.append(_styled_html(text[cursor:start]))
        visible = text[start:end]
        raw = visible
        rank = state.get(raw, 0)
        state[raw] = rank + 1
        numbered = by_raw_rank.get((raw, rank)) or first_by_raw.get(raw)
        escaped = _html.escape(visible)
        if kind == "calcul":
            out.append(escaped)
        else:
            rel = match.group("path").replace("\\", "/")
            if rel.startswith("../"):
                rel = rel[3:]
            href = None
            if cite_href is not None:
                href = cite_href(rel, int(match.group("page")))
            if numbered:
                escaped = _html.escape(_cite_label(numbered))
            if href:
                out.append(f'<a href="{_html.escape(href, quote=True)}">{escaped}</a>')
            else:
                out.append(escaped)
        cursor = end
    if cursor < len(text):
        out.append(_styled_html(text[cursor:]))
    return "".join(out)


def inline_html(
    text: str,
    math_hrefs: dict[int, StoryImg] | None = None,
    cite_href=None,
    cite_plan: dict | None = None,
    cite_state: dict[str, int] | None = None,
) -> str:
    hrefs = math_hrefs or {}
    parts = MATH_INLINE_RE.split(text)
    if len(parts) == 1:
        return _html_with_cites(text, cite_href, cite_plan, cite_state)
    out: list[str] = []
    for index, part in enumerate(parts):
        if index % 2 == 1:
            img = hrefs.get(int(part))
            if img:
                out.append(_story_img_tag(img, "formule", "math-inline"))
            else:
                out.append("[formule]")
        elif part:
            out.append(_html_with_cites(part, cite_href, cite_plan, cite_state))
    return "".join(out)


def _sources_table_cell_html(text: str) -> str:
    """Échappe puis insère <wbr> dans les mots longs (PDF Story)."""
    escaped = _html.escape(text)
    out: list[str] = []
    i = 0
    while i < len(escaped):
        if escaped[i].isspace():
            out.append(escaped[i])
            i += 1
            continue
        tokens: list[str] = []
        j = i
        while j < len(escaped) and not escaped[j].isspace():
            if escaped[j] == "&":
                end = escaped.find(";", j)
                if end == -1:
                    tokens.append(escaped[j:])
                    j = len(escaped)
                else:
                    tokens.append(escaped[j : end + 1])
                    j = end + 1
            else:
                tokens.append(escaped[j])
                j += 1
        if len(tokens) > 30:
            rebuilt: list[str] = []
            since_wbr = 0
            for tok in tokens:
                if since_wbr >= 20:
                    rebuilt.append("<wbr>")
                    since_wbr = 0
                rebuilt.append(tok)
                since_wbr += 1
            out.append("".join(rebuilt))
        else:
            out.extend(tokens)
        i = j
    return "".join(out)


def _sources_html_table(cite_plan: dict | None) -> str:
    rows = _sources_rows(cite_plan) if cite_plan else []
    if not rows:
        return ""
    plain = {0, 2, 3, 4, 5}
    body = []
    for values in rows:
        cells = []
        for col, value in enumerate(values):
            cell = _html.escape(value) if col in plain else _sources_table_cell_html(value)
            cells.append(f"<td>{cell}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    head = (
        "<h2>Sources</h2><table><thead><tr>"
        + "".join(f"<th>{_html.escape(h)}</th>" for h in SOURCES_HEADERS)
        + "</tr></thead><tbody>"
    )
    html = head + "".join(body) + "</tbody></table>"
    legend = _legend_lines(cite_plan)
    if legend:
        html += "<p><b>Légende</b></p><ul>" + "".join(
            f"<li>{_html.escape(line)}</li>" for line in legend
        ) + "</ul>"
    trace = cite_plan.get("trace_lines") or []
    if trace:
        html += "<h2>Traçabilité</h2><ul>" + "".join(
            f"<li>{_sources_table_cell_html(line)}</li>" for line in trace
        ) + "</ul>"
    return html


def blocks_to_html(
    blocks: list[Block],
    title: str,
    image_hrefs: dict[int, StoryImg] | None = None,
    math_hrefs: dict[int, StoryImg] | None = None,
    cite_href=None,
    cite_plan: dict | None = None,
) -> str:
    parts: list[str] = []
    hrefs = image_hrefs or {}
    maths = math_hrefs or {}
    cite_state: dict[str, int] = {}
    if title:
        parts.append(f"<h1>{_html.escape(title)}</h1>")
    for index, block in enumerate(blocks):
        if block.kind == "heading":
            tag = f"h{min(block.level, 6)}"
            parts.append(
                f"<{tag}>{inline_html(block.text, maths, cite_href, cite_plan, cite_state)}</{tag}>"
            )
        elif block.kind == "para":
            parts.append(
                f"<p>{inline_html(block.text, maths, cite_href, cite_plan, cite_state)}</p>"
            )
        elif block.kind in ("list", "olist"):
            tag = "ul" if block.kind == "list" else "ol"
            items = "".join(
                f"<li>{inline_html(i, maths, cite_href, cite_plan, cite_state)}</li>"
                for i in block.items or []
            )
            parts.append(f"<{tag}>{items}</{tag}>")
        elif block.kind == "table" and block.rows:
            rows = block.rows
            width = max(len(r) for r in rows)

            def cells(row: list[str], tag: str) -> str:
                padded = list(row) + [""] * (width - len(row))
                return "".join(
                    f"<{tag}>{inline_html(c.replace(chr(92) + '|', '|'), maths, cite_href, cite_plan, cite_state)}</{tag}>"
                    for c in padded
                )

            head = f"<tr>{cells(rows[0], 'th')}</tr>"
            body = "".join(f"<tr>{cells(r, 'td')}</tr>" for r in rows[1:])
            parts.append(f"<table>{head}{body}</table>")
        elif block.kind == "code":
            parts.append(f"<pre>{_html.escape(block.text)}</pre>")
        elif block.kind == "quote":
            parts.append(
                f"<blockquote>{inline_html(block.text, maths, cite_href, cite_plan, cite_state)}</blockquote>"
            )
        elif block.kind == "anchor":
            parts.append(f"<p class='anchor'>{_html.escape(block.text)}</p>")
        elif block.kind == "image":
            alt = block.text or "formule"
            img = hrefs.get(index)
            css = "math-display" if block.image_bytes else ""
            if img:
                parts.append(f"<p>{_story_img_tag(img, alt, css)}</p>")
                if block.text:
                    parts.append(f'<p class="caption">{_html.escape(alt)}</p>')
            else:
                parts.append(
                    f"<p><i>[image introuvable: {_html.escape(block.src)}]</i></p>"
                )
        elif block.kind == "rule":
            parts.append("<hr/>")
    parts.append(_sources_html_table(cite_plan))
    return "<html><body>" + "".join(parts) + "</body></html>"


def write_pdf(
    blocks: list[Block],
    out: Path,
    title: str,
    css: str | None,
    md_path: Path | None = None,
    cwd: Path | None = None,
    math_store: list[bytes] | None = None,
    links: bool = True,
    markdown_source: str = "",
    cite_plan: dict | None = None,
) -> None:
    try:
        import pymupdf
    except ImportError as exc:
        raise MissingDependency(f"pymupdf absent : {exc}") from exc

    cwd = cwd or Path.cwd()
    archive = pymupdf.Archive()
    hrefs: dict[int, StoryImg] = {}
    math_hrefs: dict[int, StoryImg] = {}
    embedded = 0
    store = math_store or []

    def story_img(name: str, data: bytes) -> StoryImg:
        width_pt, height_pt = png_box_pt(data)
        return StoryImg(name, width_pt, height_pt)

    for idx in sorted(collect_math_indices(blocks)):
        if not (0 <= idx < len(store)):
            continue
        embedded += 1
        name = f"math{idx}.png"
        archive.add(store[idx], name)
        math_hrefs[idx] = story_img(name, store[idx])
    for index, block in enumerate(blocks):
        if block.kind != "image":
            continue
        if block.image_bytes:
            if block.src.startswith(MATH_SRC_PREFIX):
                try:
                    math_idx = int(block.src.split(":", 1)[1])
                except ValueError:
                    math_idx = -1
                if math_idx in math_hrefs:
                    hrefs[index] = math_hrefs[math_idx]
                    continue
            embedded += 1
            name = f"img{embedded}.png"
            archive.add(block.image_bytes, name)
            hrefs[index] = story_img(name, block.image_bytes)
            continue
        path = resolve_image(block.src, md_path, cwd)
        if path is None:
            log.warning("image introuvable : %s", block.src)
            continue
        embedded += 1
        suffix = path.suffix.lower() if path.suffix.lower() in IMAGE_EXT else ".png"
        name = f"img{embedded}{suffix}"
        data = path.read_bytes()
        archive.add(data, name)
        hrefs[index] = StoryImg(name)

    # Le lien est pose sur les rectangles reels du texte, y compris quand la
    # citation passe a la ligne. Chercher la chaine entiere dans le PDF rate
    # ce cas, et un `_` de nom de fichier avale par l'italique aussi.
    link_cites = links and bool(markdown_source)
    targets: list[tuple[str, int]] = []

    def cite_href(rel: str, page_num: int) -> str | None:
        _cite_matchers, resolve_pdf, _resolve_openable = _load_citation_helpers()
        pdf, err = resolve_pdf(cwd, rel, page_num)
        if pdf is None or pdf.suffix.lower() != ".pdf":
            if err:
                log.warning("lien PDF ignore (%s page %s) : %s", rel, page_num, err)
            return None
        targets.append((_relative_link(out, pdf), page_num - 1))
        return f"labcite:{len(targets) - 1}"

    html = blocks_to_html(
        blocks,
        title,
        hrefs,
        math_hrefs,
        cite_href=cite_href if link_cites else None,
        cite_plan=cite_plan,
    )
    story_kw: dict[str, Any] = {"html": html, "user_css": css or DEFAULT_CSS}
    if embedded:
        story_kw["archive"] = archive
    story = pymupdf.Story(**story_kw)
    paper = pymupdf.paper_rect("a4")
    frame = paper + (56, 56, -56, -56)
    out.parent.mkdir(parents=True, exist_ok=True)
    writer = pymupdf.DocumentWriter(str(out))
    hits: list[tuple[int, str, object]] = []
    placed = {"page": 0}

    def record(pos):
        href = pos.href or ""
        if not href.startswith("labcite:"):
            return
        rect = pymupdf.Rect(pos.rect)
        if rect.width < 0.8 or rect.height < 0.8:
            return
        hits.append((placed["page"], href, rect))

    more, guard = 1, 0
    while more:
        guard += 1
        if guard > 2000:
            raise InvalidInput("pagination non convergente (contenu trop large ?)")
        device = writer.begin_page(paper)
        more, _ = story.place(frame)
        story.element_positions(record)
        story.draw(device)
        writer.end_page()
        placed["page"] += 1
    writer.close()

    if targets and not hits:
        log.warning("citations non ancrees dans le PDF (%d)", len(targets))

    document = pymupdf.open(str(out))
    try:
        meta = {"producer": provenance()}
        if title:
            meta["title"] = title
        document.set_metadata(meta)
        if hits:
            _stamp_citation_links(document, hits, targets)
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
    docx_p.add_argument(
        "--no-links",
        action="store_true",
        help="ne pas ajouter de liens vers les PDF sources",
    )
    docx_p.add_argument(
        "--cite-style",
        choices=("numero", "chemin"),
        default="numero",
        help="affichage des citations (numero=[n p.N], chemin=chemin complet)",
    )
    docx_p.add_argument(
        "--trace",
        action="store_true",
        help="annexe Traçabilité : sha de la source, date et outil d'extraction",
    )

    pdf_p = subs.add_parser("pdf", parents=[common], help="Markdown -> PDF")
    pdf_p.add_argument("--title", default="", help="titre du document")
    pdf_p.add_argument("--css", help="feuille de style CSS a substituer")
    pdf_p.add_argument("--strip-anchors", action="store_true", help="retirer les ancres")
    pdf_p.add_argument(
        "--no-links",
        action="store_true",
        help="ne pas ajouter de liens GoToR vers les PDF sources",
    )
    pdf_p.add_argument(
        "--cite-style",
        choices=("numero", "chemin"),
        default="numero",
        help="affichage des citations (numero=[n p.N], chemin=chemin complet)",
    )
    pdf_p.add_argument(
        "--trace",
        action="store_true",
        help="annexe Traçabilité : sha de la source, date et outil d'extraction",
    )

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
            # Le bloc Sources genere (sources_table.py) reste dans le .md : Word et
            # PDF ont leur propre tableau Sources, construit depuis le meme plan.
            raw = _load_cite_methods().strip_sources_block(read_utf8(source))
            text, math_store = materialize_math(raw)
            text = unescape_latex_markdown(text)
            blocks = parse_markdown(text, strip_anchors=opts.strip_anchors)
            bind_math_images(blocks, math_store)
            rasterize_mermaid(blocks)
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
            link_sources = not getattr(opts, "no_links", False)
            cite_style = getattr(opts, "cite_style", "numero")
            cite_plan = _build_cite_plan(
                source,
                Path.cwd(),
                links=link_sources,
                cite_style=cite_style,
                trace=getattr(opts, "trace", False),
            )
            if opts.format == "docx":
                reference = Path(opts.reference) if opts.reference else None
                write_docx(
                    blocks,
                    target,
                    opts.title,
                    reference,
                    source,
                    Path.cwd(),
                    math_store,
                    links=link_sources,
                    cite_plan=cite_plan,
                )
            else:
                css = Path(opts.css).read_text(encoding="utf-8") if opts.css else None
                write_pdf(
                    blocks,
                    target,
                    opts.title,
                    css,
                    source,
                    Path.cwd(),
                    math_store,
                    links=link_sources,
                    markdown_source=raw,
                    cite_plan=cite_plan,
                )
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
