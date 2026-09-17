#!/usr/bin/env python3
"""
agent-lab :: probe_layout.py

Compare cote a cote les deux moteurs de pymupdf4llm sur un PDF donne :

  layout=on   moteur de mise en page ONNX embarque (defaut de pymupdf4llm)
  layout=off  heuristiques geometriques historiques (pymupdf_rag)

Sert au test d'acceptation n.3 : constater de ses propres yeux l'ecart sur une
datasheet deux colonnes et sur un tableau sans filets, au lieu de le croire.

Usage : python tests/probe_layout.py FICHIER.pdf [--page N] [--chars 1200]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path


def render(path: Path, layout: bool, page: int | None, chars: int) -> tuple[str, float]:
    # use_layout() bascule un etat global : il faut donc reimporter proprement.
    for mod in [m for m in list(sys.modules) if m.startswith("pymupdf")]:
        del sys.modules[mod]
    import pymupdf4llm

    pymupdf4llm.use_layout(layout)
    pages = None if page is None else [page]
    t0 = time.perf_counter()
    chunks = pymupdf4llm.to_markdown(
        str(path), page_chunks=True, pages=pages, show_progress=False
    )
    dt = time.perf_counter() - t0
    text = "\n\n".join(c.get("text", "") for c in chunks)
    return text[:chars], dt


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pdf")
    ap.add_argument("--page", type=int, default=None, help="index 0-base")
    ap.add_argument("--chars", type=int, default=1200)
    args = ap.parse_args(argv)

    path = Path(args.pdf)
    if not path.is_file():
        print(f"introuvable : {path}", file=sys.stderr)
        return 2

    for layout in (True, False):
        text, dt = render(path, layout, args.page, args.chars)
        label = "layout=ON (ONNX)" if layout else "layout=OFF (geometrique)"
        print("=" * 78)
        print(f"{label}   {dt * 1000:.0f} ms   {len(text)} car. affiches")
        print("=" * 78)
        print(text)
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
