#!/usr/bin/env python3
"""Lecture seule : output/reprise/<nom>.md, format §2.1 (pas de ligne ``#``).

    Reprise — <nom>
    Livrable : output/<chemin>.md
    Statut : en cours
    Créée : AAAA-MM-JJ
    Sections : - [x] <1er ##> (date) / - [ ] <2e ##> / - [ ] <3e ##>
    Renvois NOTES.md : Décisions du AAAA-MM-JJ ; Valeurs à confirmer : <grandeur>
    Décisions de rédaction : AAAA-MM-JJ : <plan, ordre, ton, périmètre>
    Sources à relire : `extracts/<f>.pdf.md` p. 12, 14
    Prochaine étape : <section, avec quoi>
"""
from __future__ import annotations

import argparse, re, sys, unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
LIVRABLE_RE = re.compile(r"^Livrable\s*:\s*(.+)$", re.IGNORECASE)
STATUT_RE = re.compile(r"^Statut\s*:\s*(.+)$", re.IGNORECASE)
PROCHAINE_RE = re.compile(r"^Prochaine étape\s*:\s*(.+)$", re.IGNORECASE)
CASE_RE = re.compile(r"^-\s*\[(x| )\]\s*(.+?)(?:\s*\(\d{4}-\d{2}-\d{2}\))?\s*$", re.IGNORECASE)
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
    dt = datetime.fromtimestamp(path.stat().st_mtime, tz=PARIS)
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
        if m := LIVRABLE_RE.match(line.strip()):
            livrable = m.group(1).strip()
            if legacy:
                nom = livrable_nom(livrable)
        elif m := STATUT_RE.match(line.strip()):
            statut = m.group(1).strip()
        elif m := PROCHAINE_RE.match(line.strip()):
            prochaine = m.group(1).strip()
        elif m := CASE_RE.match(line):
            sections.append((m.group(1).lower() == "x", m.group(2).strip()))
    if legacy and nom == "?":
        for hit in OUTPUT_MD_RE.findall(text):
            livrable = f"output/{hit}.md"
            nom = livrable_nom(livrable)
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
    out = root / "output"
    if not out.is_dir():
        return []
    items: list[Reprise] = []
    rep_dir = out / "reprise"
    if rep_dir.is_dir():
        for p in sorted(rep_dir.glob("*.md")):
            if p.is_file():
                items.append(parse_reprise(p, root))
    legacy_path = out / "REPRISE.md"
    if legacy_path.is_file():
        leg = parse_reprise(legacy_path, root)
        mig = leg.nom != "?" and (out / "reprise" / f"{leg.nom}.md").is_file()
        if not mig:
            items.append(leg)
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
        if rel.startswith("output/"):
            stem_paths.setdefault(p.stem, []).append(rel)
    for stem, paths in stem_paths.items():
        if len(paths) > 1:
            for r in items:
                if r.nom == stem:
                    r.collision = True
    return items

def in_progress(r: Reprise) -> bool:
    if r.legacy:
        return True
    return fold(r.statut) == "en cours"

def state_line(r: Reprise) -> str:
    n, k = len(r.sections), sum(1 for c, _ in r.sections if c)
    step = (r.prochaine or "?")[:80]
    if r.prochaine and len(r.prochaine) > 80:
        step = r.prochaine[:77] + "..."
    return f"{k}/{n} sections — Prochaine étape : {step}"

def list_line(i: int, r: Reprise) -> str:
    when = paris_mtime(r.path)
    if r.legacy:
        head = f"ancien format : output/REPRISE.md → output/reprise/{r.nom}.md à créer"
        return f"{i}. {head} — {when} — {state_line(r)}"
    if r.collision:
        return f"{i}. {r.nom} — {when} — ÉCART : nom en double — {state_line(r)}"
    return f"{i}. {r.nom} — {when} — {state_line(r)}"

def cmd_list(root: Path) -> None:
    active = sorted([r for r in collect(root) if in_progress(r)], key=lambda r: -r.mtime)
    emit(f"Reprises en cours : {len(active)}")
    for i, r in enumerate(active[:5], 1):
        emit(list_line(i, r))
    if len(active) > 5:
        emit(f"… {len(active) - 5} autres : précise le nom.")

def match_query(r: Reprise, q: str) -> bool:
    fq = fold(q)
    return fq in fold(r.nom) or bool(r.livrable and fq in fold(r.livrable))

def cmd_select(root: Path, query: str) -> None:
    active = sorted([r for r in collect(root) if in_progress(r)], key=lambda r: -r.mtime)
    if not active:
        emit("Aucune reprise en cours.")
        emit("CHOIX : aucune")
        return
    q = (query or "").strip()
    if not q:
        cmd_list(root)
        emit(f"CHOIX : unique {active[0].nom}" if len(active) == 1 else "CHOIX : question")
        return
    exact = [r for r in active if fold(r.nom) == fold(q)]
    if len(exact) == 1:
        cmd_list(root)
        emit(f"CHOIX : unique {exact[0].nom}")
        return
    hits = [r for r in active if match_query(r, q)]
    if not hits:
        cmd_list(root)
        emit("CHOIX : aucune")
    elif len(hits) == 1:
        cmd_list(root)
        emit(f"CHOIX : unique {hits[0].nom}")
    else:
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
    h2 = {ln[3:].strip() for ln in liv.read_text(encoding="utf-8", errors="replace").splitlines() if ln.startswith("## ")}
    for checked, title in r.sections:
        if not checked:
            gaps.append(f"ÉCART : section non cochée ({title})")
        if title not in h2:
            gaps.append(f"ÉCART : titre absent du livrable ({title})")
    return gaps

def cmd_check(root: Path, nom: str) -> None:
    hits = [r for r in collect(root) if fold(r.nom) == fold(nom)]
    if not hits:
        emit(f"ÉCART : reprise inconnue ({nom})")
        return
    gaps = check_gaps(root, hits[0])
    if gaps:
        for g in gaps:
            emit(g)
    else:
        emit("COHÉRENT")

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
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
        cmd_select(root, "" if args.select is None else args.select)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
