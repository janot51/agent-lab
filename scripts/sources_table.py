#!/usr/bin/env python3
"""
agent-lab :: sources_table.py  v1.0.0

Regenere, en fin de output/<note>.md, le bloc « Sources et methodes
d'extraction » entre deux marqueurs :

  <!-- agent-lab:sources debut sha:<12 hex> -->
  … table N° | Document | Page | Methode | Statut, legende, trace …
  <!-- agent-lab:sources fin -->

Tout le contenu vient de cite_render.render_plan (methode lue dans les ancres
des extraits, legende de cite_methods). Rien n'est ecrit par un LLM. Le bloc
est exclu de check_citations, de la numerotation et des exports Word/PDF.

- Idempotent : deux executions donnent le meme fichier, octet pour octet.
- L'empreinte du contenu est stockee dans le marqueur de debut : une retouche
  a la main est signalee, puis ecrasee.
- Fins de ligne (LF ou CRLF) et BOM conserves.
- Refus : hors output/, NOTES.md, output/reprise/, output/REPRISE.md.
- Marqueur sans pendant : refus, a reparer a la main (rien n'est devine).

Usage
-----
  sources_table.py --file output/note.md --root .           # affiche le bloc
  sources_table.py --file output/note.md --root . --write   # ecrit la note

Codes de sortie
---------------
  0 ok | 2 usage ou refus | 3 fichier absent | 5 marqueurs casses | 6 ecriture
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path
from typing import Any

VERSION = "1.0.0"

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from check_citations import citations_in, draft_path, visible_lines  # noqa: E402
from cite_methods import (  # noqa: E402
    BLOCK_BEGIN_RE,
    sources_block_line_numbers,
    sources_block_spans,
)
from cite_render import is_numberable_page_cite, is_reprise_note, render_plan  # noqa: E402

BEGIN = "<!-- agent-lab:sources debut sha:{sha} -->"
END = "<!-- agent-lab:sources fin -->"
TITLE = "**Sources et méthodes d'extraction** — bloc généré par agent-lab, ne pas modifier à la main."


class Refused(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip() or "—"


def inner_sha(inner_lines: list[str]) -> str:
    payload = "\n".join(line.rstrip() for line in inner_lines).strip("\n")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def unnumbered_count(text: str) -> int:
    """Citations hors table : mail, calcul, annot, texte, sans crochets."""
    generated = sources_block_line_numbers(text)
    count = 0
    for line_no, line in visible_lines(text):
        if line_no in generated:
            continue
        for match in citations_in(line):
            if not is_numberable_page_cite(line, match):
                count += 1
    return count


def block_inner_lines(plan: dict[str, Any], unnumbered: int) -> list[str]:
    lines = [TITLE, ""]
    rows = plan.get("source_pages") or []
    if not rows:
        lines.append("Aucune citation de page numérotée dans cette note.")
    else:
        lines.append("| N° | Document | Page | Méthode | Statut |")
        lines.append("|---|---|---|---|---|")
        for row in rows:
            status = row["status"]
            if row.get("resolved") not in (None, "ok"):
                status = f"{status} ({row['resolved']})"
            lines.append(
                f"| {row['num']} | {_cell(row['label'])} | {row['page']} | "
                f"{_cell(row['method_label'])} | {_cell(status)} |"
            )
    legend = plan.get("legend") or []
    if legend:
        lines += ["", "Légende :", ""]
        lines += [f"- {entry['key']} : {entry['text']}" for entry in legend]
        if any(r["status"] == "à confirmer" for r in rows):
            lines.append(f"- {plan.get('asterisk_note', '')}".rstrip())
    lines += ["", "Trace :", ""]
    docs = plan.get("documents") or []
    for doc in docs:
        if doc["sha8"] == doc["extracted_at"] == doc["extractor"] == "—":
            lines.append(f"- [{doc['num']}] {_cell(doc['label'])} : métadonnées d'extraction absentes")
            continue
        lines.append(
            f"- [{doc['num']}] {_cell(doc['label'])} : source sha {doc['sha8']}, "
            f"extrait le {doc['extracted_at']}, {doc['extractor']}"
        )
    counts: dict[str, int] = {}
    for row in rows:
        if row.get("resolved") == "ok":
            counts[row["method_label"]] = counts.get(row["method_label"], 0) + 1
    if counts:
        lines.append(
            "- Pages citées par méthode : "
            + ", ".join(f"{key} {value}" for key, value in counts.items())
        )
    unresolved: list[str] = []
    for row in rows:
        if row.get("resolved") not in (None, "ok"):
            unresolved.append(f"[{row['num']}] {_cell(row['label'])} p.{row['page']} : {row['resolved']}")
    for doc in docs:
        if doc.get("stale") is True:
            unresolved.append(f"[{doc['num']}] {_cell(doc['label'])} : extrait périmé")
    lines.append(
        "- Citations non résolues : " + ("; ".join(unresolved) if unresolved else "aucune")
    )
    lines.append(f"- Citations hors table (mail, calcul, annotation, texte, sans crochets) : {unnumbered}")
    return lines


def build_block(note: Path, root: Path) -> list[str]:
    text = note.read_text(encoding="utf-8-sig", errors="replace")
    plan = render_plan(note, root, with_title=False, with_trace=True)
    inner = block_inner_lines(plan, unnumbered_count(text))
    return [BEGIN.format(sha=inner_sha(inner)), *inner, END]


def apply_block(text: str, block: list[str]) -> tuple[str, list[str]]:
    """(texte LF avec le bloc en fin, avertissements). `text` est en LF."""
    lines = text.split("\n")
    spans, broken = sources_block_spans(lines)
    if broken:
        raise Refused(
            5,
            "marqueurs agent-lab:sources incomplets ou imbriques : "
            "repare-les a la main (supprime le bloc entier), puis relance.",
        )
    warnings: list[str] = []
    for start, end in spans:
        match = BLOCK_BEGIN_RE.match(lines[start])
        stored = match.group("sha") if match else None
        if stored != inner_sha(lines[start + 1 : end]):
            warnings.append(
                f"retouche manuelle du bloc Sources (lignes {start + 1}-{end + 1}) : ecrasee. "
                "La version precedente reste dans l'historique de l'affaire."
            )
    drop: set[int] = set()
    for start, end in spans:
        drop.update(range(start, end + 1))
    kept = [line for index, line in enumerate(lines) if index not in drop]
    body = "\n".join(kept).rstrip("\n")
    return body + "\n\n" + "\n".join(block) + "\n", warnings


def note_target(root: Path, file_arg: str) -> tuple[Path, str]:
    path, rel = draft_path(root, file_arg)
    if path is None:
        raise Refused(2, rel)
    if not rel.startswith("output/"):
        raise Refused(2, "le bloc Sources vise output/<note>.md, pas NOTES.md")
    if is_reprise_note(rel):
        raise Refused(2, "fichier de reprise : pas de bloc Sources (output/reprise/, REPRISE.md)")
    if not path.is_file():
        raise Refused(3, f"fichier absent : {rel}")
    return path, rel


def regenerate(root: Path, file_arg: str, write: bool) -> tuple[str, str, list[str]]:
    """(etat, texte du bloc, avertissements). etat : ecrit | inchange | apercu."""
    path, _rel = note_target(root, file_arg)
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    decoded = raw.decode("utf-8-sig", errors="replace")
    crlf = "\r\n" in decoded
    text = decoded.replace("\r\n", "\n")
    block = build_block(path, root)
    new_text, warnings = apply_block(text, block)
    block_text = "\n".join(block)
    if not write:
        return "apercu", block_text, warnings
    out = new_text.replace("\n", "\r\n") if crlf else new_text
    data = (b"\xef\xbb\xbf" if bom else b"") + out.encode("utf-8")
    if data == raw:
        return "inchange", block_text, warnings
    tmp = path.with_name(path.name + ".sources-tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    except OSError as exc:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise Refused(6, f"ecriture impossible : {exc}") from exc
    return "ecrit", block_text, warnings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="sources_table.py",
        description="Bloc Sources et methodes en fin de output/<note>.md.",
    )
    ap.add_argument("--file", required=True, help="output/<note>.md")
    ap.add_argument("--root", default=".", help="racine de l'affaire")
    ap.add_argument("--write", action="store_true", help="ecrire la note (sinon apercu)")
    ap.add_argument("--version", action="version", version=f"sources_table.py {VERSION}")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"repertoire introuvable : {root}", file=sys.stderr)
        return 3
    try:
        state, block_text, warnings = regenerate(root, args.file, args.write)
    except Refused as exc:
        print(str(exc), file=sys.stderr)
        return exc.code
    out = sys.stdout
    for warning in warnings:
        print(f"AVERTISSEMENT : {warning}", file=out)
    if state == "apercu":
        print(block_text, file=out)
    elif state == "inchange":
        print(f"Bloc Sources inchange : {args.file}", file=out)
    else:
        print(f"Bloc Sources regenere en fin de {args.file}.", file=out)
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
