#!/usr/bin/env python3
"""Exporte la documentation (docs/README.md + docs/guide/) en DOCX et PDF.

Assemble l'index et les pages du guide dans l'ordre de l'index, remplace les
liens internes par leur texte (les liens http(s) restent), puis appelle
scripts/write_office.py, le moteur des livrables. Pas de pandoc.

Usage
-----
  python scripts/export_docs.py                    # docs/_export/, docx + pdf
  python scripts/export_docs.py --out D:/export --format pdf
  python scripts/export_docs.py --keep-md          # garde le Markdown assemblé

Codes de sortie : 0 succès | 2 usage | autre : code de write_office.py
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
DOCS = HOME / "docs"
INDEX = DOCS / "README.md"
WRITE_OFFICE = HOME / "scripts" / "write_office.py"
BASENAME = "agent-lab-documentation"
TITLE = "agent-lab — documentation"

LINK_RE = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)\)")
NAV_RE = re.compile(r"^\[Index\]\(.*$", re.MULTILINE)
GUIDE_RE = re.compile(r"\]\((guide/[0-9]{2}-[^)#\s]+\.md)\)")
# Les exemples de citation de la doc ne sont pas de vraies citations : une
# espace de largeur nulle après « [ » évite que write_office.py les numérote
# ou les résolve comme des sources d'affaire.
CITE_EXAMPLE_RE = re.compile(r"\[(?=(?:\.\./)?(?:extracts|sources|analysis)/)")
# Une citation de mail (`…msg.md#mail`) fait échouer le PDF de write_office.py
# (groupe « page » absent, constaté le 21/11/2026) : même neutralisation.
MAIL_EXAMPLE_RE = re.compile(r"#(?=mail\b)")


def guide_pages() -> list[Path]:
    """Pages du guide, dans l'ordre où l'index les cite, sans doublon."""
    seen: list[Path] = []
    for rel in GUIDE_RE.findall(INDEX.read_text(encoding="utf-8")):
        path = DOCS / rel
        if path.is_file() and path not in seen:
            seen.append(path)
    return seen


def flatten_links(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        label, url = m.group(1), m.group(2)
        if url.startswith(("http://", "https://", "mailto:")):
            return m.group(0)
        return label

    return LINK_RE.sub(repl, text)


def assemble() -> str:
    parts = [INDEX.read_text(encoding="utf-8")]
    parts += [p.read_text(encoding="utf-8") for p in guide_pages()]
    body = "\n\n---\n\n".join(NAV_RE.sub("", part).strip() for part in parts)
    text = CITE_EXAMPLE_RE.sub("[\u200b", flatten_links(body))
    return MAIL_EXAMPLE_RE.sub("#\u200b", text) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(DOCS / "_export"), help="dossier de sortie")
    ap.add_argument("--format", choices=("docx", "pdf", "all"), default="all")
    ap.add_argument("--keep-md", action="store_true", help="garder le Markdown assemblé")
    args = ap.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    md = out / f"{BASENAME}.md"
    md.write_text(assemble(), encoding="utf-8")

    formats = ("docx", "pdf") if args.format == "all" else (args.format,)
    code = 0
    for fmt in formats:
        target = out / f"{BASENAME}.{fmt}"
        cmd = [sys.executable, str(WRITE_OFFICE), fmt, "--in", str(md),
               "--out", str(target), "--title", TITLE]
        rc = subprocess.run(cmd, cwd=str(out)).returncode
        print(f"{fmt} : {target}" if rc == 0 else f"{fmt} : ECHEC (code {rc})")
        code = code or rc
    if not args.keep_md:
        md.unlink(missing_ok=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
