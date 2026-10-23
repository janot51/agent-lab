#!/usr/bin/env python3
"""Pistes heuristiques entre extraits (lecture seule)."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import carte  # noqa: E402

IDENT_RE = re.compile(r"[A-Za-z0-9]+(?:[-_.][A-Za-z0-9]+)+")
FTS_LINE = re.compile(r"^- \[([^\]]+)\] method:(\w+)( \(a confirmer\))?$")
SEARCH_LINE = re.compile(r"^- (extracts/[^\s]+)")
SKIP_PREFIX = ("extracts/projet/", "extracts/wiki/", "extracts/mail/")
UNAVAILABLE = "pistes indisponibles"
NO_PISTE = "Aucune piste trouvée."
WIN_ABS = re.compile(r"^[A-Za-z]:")


def emit(text: str) -> None:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")


def storage_ok(case: Path) -> bool:
    if carte.find_project(case) is not None:
        return True
    local = os.environ.get("LOCALAPPDATA")
    return not local or not Path(local).is_file()


def run_carte(case: Path, args: list[str], timeout: float):
    try:
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "carte.py"), "--root", ".", *args],
            cwd=str(case),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (subprocess.TimeoutExpired, OSError):
        return None


def build_query(terms: list[str]) -> str:
    return " OR ".join(f'"{t.replace(chr(34), "")}"' for t in terms)


def strip_yaml_frontmatter(text: str) -> str:
    if not text.startswith("---\n"):
        return text
    end = text.find("\n---", 4)
    if end == -1:
        return text
    return text[end + 4 :].lstrip("\n")


def collect_terms(body: str) -> list[str]:
    body = strip_yaml_frontmatter(body)
    terms: list[str] = []
    seen: set[str] = set()
    for match in IDENT_RE.finditer(body):
        token = match.group(0).lower()
        if token in seen or not (
            any(c.isalpha() for c in token) and any(c.isdigit() for c in token)
        ):
            continue
        seen.add(token)
        terms.append(token)
        if len(terms) >= 5:
            break
    if len(terms) < 6:
        for word in carte.terms_of(body).split():
            if len(word) >= 5 and word not in seen:
                seen.add(word)
                terms.append(word)
                if len(terms) >= 6:
                    break
    return terms


def meta_at(md: Path) -> str:
    meta = carte.meta_path_for_md(md)
    if not meta.is_file():
        return ""
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    v = data.get("extracted_at")
    return v if isinstance(v, str) else ""


def path_rejected(rel: str) -> bool:
    norm = rel.replace("\\", "/")
    if ".." in norm.split("/"):
        return True
    if norm.startswith("/") or WIN_ABS.match(norm):
        return True
    return False


def _resolved_under_extracts(case: Path, path: Path) -> bool:
    if not path.is_file():
        return False
    extracts = (case / "extracts").resolve()
    try:
        path.resolve().relative_to(extracts)
    except ValueError:
        return False
    return True


def hit_in_current_case(case: Path, cite_inner: str) -> bool:
    inner = cite_inner.replace("\\", "/").strip()
    if path_rejected(inner):
        return False
    file_part = inner.split("#", 1)[0]
    if not file_part.startswith("extracts/"):
        return False
    return _resolved_under_extracts(case, case / file_part)


def top_md_in_dir(case: Path, folder: Path) -> list[Path]:
    mds = [p for p in folder.rglob("*.md") if p.is_file()]
    scored: list[tuple[str, float, Path]] = []
    for md in mds:
        if not _resolved_under_extracts(case, md):
            continue
        scored.append((meta_at(md), md.stat().st_mtime, md))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [md for _, _, md in scored[:5]]


def expand_raw(case: Path, rel: str) -> list[Path]:
    path = case / rel
    if path.is_dir():
        return top_md_in_dir(case, path)
    if path.is_file() and rel.endswith(".md"):
        return [path]
    if rel.startswith("sources/"):
        mapped = case / "extracts" / f"{rel[8:]}.md"
        return [mapped] if mapped.is_file() else []
    if rel.startswith("extracts/") and rel.endswith(".md") and path.is_file():
        return [path]
    return []


def resolve_inputs(case: Path, raw_paths: list[str]) -> list[Path]:
    if raw_paths:
        out: list[Path] = []
        for raw in raw_paths:
            rel = carte.safe_rel(raw)
            if rel is None or path_rejected(rel):
                raise ValueError(f"chemin invalide : {raw}")
            if not (
                rel.startswith(("extracts/", "sources/"))
                or (case / rel).is_dir()
            ):
                raise ValueError(f"chemin hors extracts/ ou sources/ : {raw}")
            found = expand_raw(case, rel)
            for md in found:
                if _resolved_under_extracts(case, md):
                    out.append(md)
        return out
    extracts = case / "extracts"
    if not extracts.is_dir():
        return []
    scored = [
        (meta_at(md), md)
        for md in extracts.rglob("*.md")
        if not any(md.relative_to(case).as_posix().startswith(p) for p in SKIP_PREFIX)
    ]
    scored.sort(key=lambda x: x[0] or "", reverse=True)
    return [md for _, md in scored[:5]]


class Piste:
    def __init__(self, md: Path, terms: list[str]) -> None:
        self.md = md
        self.terms = terms
        self.cites: list[str] = []
        self.carte_paths: list[str] = []

    def add_cite(self, inner: str, vlm: bool) -> bool:
        if len(self.cites) >= 3:
            return True
        token = f"[{inner}]"
        if vlm and "à confirmer" not in token:
            token = f"{token} à confirmer"
        if token not in self.cites:
            self.cites.append(token)
        return len(self.cites) >= 3

    def add_search(self, path: str) -> bool:
        if path in self.carte_paths or len(self.carte_paths) >= 2:
            return len(self.cites) >= 3 and len(self.carte_paths) >= 2
        self.carte_paths.append(path)
        return len(self.cites) >= 3 and len(self.carte_paths) >= 2


def gather_piste(case: Path, md: Path, self_rels: set[str]) -> Piste | None:
    try:
        body = md.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    terms = collect_terms(strip_yaml_frontmatter(body))
    if not terms:
        return None
    piste = Piste(md, terms)
    fts = run_carte(case, ["fts", "--query", build_query(terms), "--limit", "12"], 20)
    if fts and fts.returncode == 0:
        for line in fts.stdout.splitlines():
            m = FTS_LINE.match(line.strip())
            if not m:
                continue
            inner = m.group(1).strip()
            rel = inner.split("#", 1)[0]
            if rel in self_rels or not hit_in_current_case(case, inner):
                continue
            vlm = m.group(2) == "vlm" or m.group(3) is not None
            if piste.add_cite(inner, vlm):
                break
    if len(terms) >= 3 and (len(piste.cites) < 3 or len(piste.carte_paths) < 2):
        srch = run_carte(case, ["search", "--query", " ".join(terms[:3])], 20)
        if srch and srch.returncode == 0:
            for line in srch.stdout.splitlines():
                m = SEARCH_LINE.match(line.strip())
                if not m:
                    continue
                path = m.group(1)
                if path in self_rels or not hit_in_current_case(case, path):
                    continue
                if piste.add_search(path):
                    break
    if not piste.cites and not piste.carte_paths:
        return None
    return piste


def format_piste(index: int, piste: Piste) -> str:
    name = piste.md.name
    terms = ", ".join(piste.terms)
    parts = list(piste.cites)
    for path in piste.carte_paths:
        if len(parts) >= 3:
            break
        parts.append(path)
    cites = ", ".join(parts[:3])
    return f"[ ] {index}. {name} : {terms} → {cites}"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="suggest.py")
    p.add_argument("--root", default=".")
    p.add_argument("--new", nargs="*", default=[])
    p.add_argument("--max-items", type=int, default=8)
    args = p.parse_args(argv)
    case = Path(args.root).resolve()
    if not case.is_dir():
        print(f"affaire absente : {case}", file=sys.stderr)
        return 3
    if not storage_ok(case):
        emit(UNAVAILABLE)
        return 0
    try:
        targets = resolve_inputs(case, list(args.new))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    rebuild = run_carte(case, ["fts", "--rebuild"], 60)
    if rebuild is None or rebuild.returncode != 0:
        emit(UNAVAILABLE)
        return 0
    self_rels = {x.relative_to(case).as_posix() for x in targets}
    cap = max(1, min(int(args.max_items), 8))
    lines: list[str] = []
    for md in targets:
        piste = gather_piste(case, md, self_rels)
        if piste is None:
            continue
        lines.append(format_piste(len(lines) + 1, piste))
        if len(lines) >= cap:
            break
    emit(f"PISTES (heuristique, à vérifier) — {len(lines)} piste(s)")
    if lines:
        emit("")
        emit("\n".join(lines))
    else:
        emit(NO_PISTE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
