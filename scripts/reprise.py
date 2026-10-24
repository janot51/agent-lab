#!/usr/bin/env python3
"""Lecture seule des reprises output/reprise/<nom>.md (format §2.1 du lot 4b)."""
from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
LIVRABLE_RE = re.compile(r"^Livrable\s*:\s*(.+)$", re.IGNORECASE)
STATUT_RE = re.compile(r"^Statut\s*:\s*(.+)$", re.IGNORECASE)
PROCHAINE_RE = re.compile(r"^Prochaine étape\s*:\s*(.+)$", re.IGNORECASE)
CASE_RE = re.compile(
    r"^-\s*\[(x| )\]\s*(.+?)(?:\s*\(\d{4}-\d{2}-\d{2}\))?\s*$", re.IGNORECASE
)
OUTPUT_MD_RE = re.compile(r"output/([^\s`/]+(?:/[^\s`]+)*)\.md", re.IGNORECASE)


@dataclass
class Reprise:
    nom: str
    path: Path
    livrable: str | None
    statut: str
    sections: list[tuple[bool, str]] = field(default_factory=list)
    prochaine: str = "?"
    legacy: bool = False
    mtime: float = 0.0
    raw: str = ""
    collision: bool = False


def emit(text: str) -> None:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")


def fold(s: str) -> str:
    n = unicodedata.normalize("NFD", s.casefold())
    return "".join(c for c in n if unicodedata.category(c) != "Mn")


def paris_mtime(path: Path) -> str:
    ts = path.stat().st_mtime
    dt = datetime.fromtimestamp(ts, tz=PARIS)
    return dt.strftime("%Y-%m-%d %H:%M")


def livrable_nom(rel: str) -> str:
    return Path(rel.replace("\\", "/")).stem


def parse_reprise(path: Path, root: Path) -> Reprise:
    text = path.read_text(encoding="utf-8", errors="replace")
    rel = path.relative_to(root).as_posix()
    legacy = rel == "output/REPRISE.md"
    nom = path.stem if not legacy else "?"
    livrable: str | None = None
    statut = "?"
    sections: list[tuple[bool, str]] = []
    prochaine = "?"
    for line in text.splitlines():
        m = LIVRABLE_RE.match(line.strip())
        if m:
            livrable = m.group(1).strip()
            if legacy:
                nom = livrable_nom(livrable)
            continue
        m = STATUT_RE.match(line.strip())
        if m:
            statut = m.group(1).strip()
            continue
        m = PROCHAINE_RE.match(line.strip())
        if m:
            prochaine = m.group(1).strip()
            continue
        m = CASE_RE.match(line)
        if m:
            checked = m.group(1).lower() == "x"
            sections.append((checked, m.group(2).strip()))
    if legacy and nom == "?":
        for hit in OUTPUT_MD_RE.findall(text):
            nom = livrable_nom(f"output/{hit}.md")
            livrable = f"output/{hit}.md"
            break
    return Reprise(
        nom=nom,
        path=path,
        livrable=livrable,
        statut=statut,
        sections=sections,
        prochaine=prochaine,
        legacy=legacy,
        mtime=path.stat().st_mtime,
        raw=text,
    )


def collect(root: Path) -> list[Reprise]:
    out: Path = root / "output"
    if not out.is_dir():
        return []
    items: list[Reprise] = []
    rep_dir = out / "reprise"
    if rep_dir.is_dir():
        for p in sorted(rep_dir.glob("*.md")):
            if p.is_file():
                items.append(parse_reprise(p, root))
    legacy = out / "REPRISE.md"
    if legacy.is_file():
        items.append(parse_reprise(legacy, root))
    by_nom: dict[str, list[Reprise]] = {}
    for r in items:
        by_nom.setdefault(r.nom, []).append(r)
    for group in by_nom.values():
        if len(group) > 1:
            for r in group:
                r.collision = True
    stem_paths: dict[str, list[str]] = {}
    for p in out.rglob("*.md"):
        rel = p.relative_to(root).as_posix()
        if rel.startswith("output/reprise/") or rel == "output/REPRISE.md":
            continue
        if not rel.startswith("output/"):
            continue
        stem_paths.setdefault(p.stem, []).append(rel)
    dup_stems = {s for s, paths in stem_paths.items() if len(paths) > 1}
    for r in items:
        if r.nom in dup_stems:
            r.collision = True
    return items


def in_progress(r: Reprise) -> bool:
    if r.legacy:
        return True
    st = fold(r.statut)
    return st == "en cours"


def state_line(r: Reprise) -> str:
    n = len(r.sections)
    k = sum(1 for c, _ in r.sections if c)
    step = r.prochaine if r.prochaine else "?"
    if len(step) > 80:
        step = step[:77] + "..."
    return f"{k}/{n} sections — Prochaine étape : {step}"


def list_line(i: int, r: Reprise) -> str:
    when = paris_mtime(r.path)
    if r.legacy:
        head = (
            f"ancien format : output/REPRISE.md → "
            f"output/reprise/{r.nom}.md à créer"
        )
        return f"{i}. {head} — {when} — {state_line(r)}"
    if r.collision:
        return f"{i}. {r.nom} — {when} — ÉCART : nom en double — {state_line(r)}"
    return f"{i}. {r.nom} — {when} — {state_line(r)}"


def cmd_list(root: Path) -> None:
    active = [r for r in collect(root) if in_progress(r)]
    active.sort(key=lambda r: r.mtime, reverse=True)
    emit(f"Reprises en cours : {len(active)}")
    shown = active[:5]
    for i, r in enumerate(shown, 1):
        emit(list_line(i, r))
    extra = len(active) - len(shown)
    if extra > 0:
        emit(f"… {extra} autres : précise le nom.")


def match_query(r: Reprise, q: str) -> bool:
    if not q:
        return True
    fq = fold(q)
    return fq in fold(r.nom) or (r.livrable and fq in fold(r.livrable))


def cmd_select(root: Path, query: str) -> None:
    active = [r for r in collect(root) if in_progress(r)]
    active.sort(key=lambda r: r.mtime, reverse=True)
    if not active:
        emit("Aucune reprise en cours.")
        emit("CHOIX : aucune")
        return
    q = (query or "").strip()
    if not q:
        if len(active) == 1:
            cmd_list(root)
            emit(f"CHOIX : unique {active[0].nom}")
            return
        cmd_list(root)
        emit("CHOIX : question")
        return
    hits = [r for r in active if match_query(r, q)]
    if not hits:
        cmd_list(root)
        emit("CHOIX : aucune")
        return
    if len(hits) == 1:
        cmd_list(root)
        emit(f"CHOIX : unique {hits[0].nom}")
        return
    cmd_list(root)
    emit("CHOIX : question")


def check_gaps(root: Path, r: Reprise) -> list[str]:
    gaps: list[str] = []
    if r.collision:
        gaps.append("ÉCART : nom en double")
    if "#page:" in r.raw:
        gaps.append("ÉCART : ancre #page: interdite dans la reprise")
    if not r.livrable:
        gaps.append("ÉCART : livrable manquant")
        return gaps
    liv = root / r.livrable.replace("\\", "/")
    if not liv.is_file():
        gaps.append(f"ÉCART : livrable absent ({r.livrable})")
        return gaps
    body = liv.read_text(encoding="utf-8", errors="replace")
    h2 = {ln[3:].strip() for ln in body.splitlines() if ln.startswith("## ")}
    for checked, title in r.sections:
        if not checked:
            gaps.append(f"ÉCART : section non cochée ({title})")
        if title not in h2:
            gaps.append(f"ÉCART : titre absent du livrable ({title})")
    return gaps


def cmd_check(root: Path, nom: str) -> None:
    items = collect(root)
    hits = [r for r in items if fold(r.nom) == fold(nom)]
    if not hits:
        emit(f"ÉCART : reprise inconnue ({nom})")
        return
    r = hits[0]
    gaps = check_gaps(root, r)
    if gaps:
        for g in gaps:
            emit(g)
        return
    emit("COHÉRENT")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Reprises de brouillon (lecture seule).")
    p.add_argument("--root", default=".", help="Racine de l'affaire")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--list", action="store_true")
    g.add_argument("--select", metavar="TEXTE", nargs="?", const="")
    g.add_argument("--check", metavar="NOM")
    args = p.parse_args(argv)
    root = Path(args.root).resolve()
    if not root.is_dir() or not (root / "output").is_dir():
        emit("Racine d'affaire invalide : dossier output/ attendu.")
        return 2
    if args.list:
        cmd_list(root)
    elif args.check is not None:
        cmd_check(root, args.check)
    else:
        cmd_select(root, args.select if args.select is not None else "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
