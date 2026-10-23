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
FTS_HIT = re.compile(r"^- (.+?) method:(\w+)( \(a confirmer\))?")
SEARCH_HIT = re.compile(r"^- (extracts/[^\s]+)")
SKIP = ("extracts/projet/", "extracts/wiki/", "extracts/mail/")
UNAVAILABLE = "pistes indisponibles"


def cite_path(cite: str) -> str:
    raw = cite.strip()
    if raw.startswith("[") and "]" in raw:
        raw = raw[1 : raw.index("]")]
    return raw.split("#", 1)[0]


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


def collect_terms(body: str) -> list[str]:
    terms: list[str] = []
    seen: set[str] = set()
    for match in IDENT_RE.finditer(body):
        token = match.group(0).lower()
        if token in seen or not (any(c.isalpha() for c in token) and any(c.isdigit() for c in token)):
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


def expand_raw(case: Path, rel: str) -> list[Path]:
    path = case / rel
    if path.is_dir():
        return sorted(p for p in path.rglob("*.md") if p.is_file())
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
            if rel is None:
                raise ValueError(f"chemin invalide : {raw}")
            if not (rel.startswith(("extracts/", "sources/")) or (case / rel).is_dir()):
                raise ValueError(f"chemin hors extracts/ ou sources/ : {raw}")
            found = expand_raw(case, rel)
            if not found:
                raise ValueError(f"extrait absent : {raw}")
            out.extend(found)
        return out
    extracts = case / "extracts"
    if not extracts.is_dir():
        return []
    scored = [
        (meta_at(md), md)
        for md in extracts.rglob("*.md")
        if not any(md.relative_to(case).as_posix().startswith(p) for p in SKIP)
    ]
    scored.sort(key=lambda x: x[0] or "", reverse=True)
    return [md for _, md in scored[:5]]


def push(store: list[str], seen: set[str], cite: str, origin: str, vlm: bool, cap: int) -> bool:
    base = cite_path(cite)
    if not base.startswith("extracts/"):
        return False
    key = cite if "#" in cite else base
    if key in seen or len(store) >= cap:
        return len(store) >= cap
    seen.add(key)
    flag = "à confirmer" if vlm else "à vérifier"
    store.append(f"- {cite} ({origin}, {flag})")
    return len(store) >= cap


def suggest_for(case: Path, md: Path, self_rels: set[str], cap: int, store: list[str], seen: set[str]) -> None:
    try:
        body = md.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    terms = collect_terms(body)
    if not terms:
        return
    fts = run_carte(case, ["fts", "--query", build_query(terms), "--limit", "12"], 20)
    if fts and fts.returncode == 0:
        for line in fts.stdout.splitlines():
            m = FTS_HIT.match(line)
            if not m:
                continue
            cite, method, mark = m.group(1).strip(), m.group(2), m.group(3)
            if cite_path(cite) in self_rels:
                continue
            if push(store, seen, cite, "fts", mark is not None or method == "vlm", cap):
                return
    if len(terms) >= 3 and len(store) < cap:
        srch = run_carte(case, ["search", "--query", " ".join(terms[:3])], 20)
        if srch and srch.returncode == 0:
            for line in srch.stdout.splitlines():
                m = SEARCH_HIT.match(line)
                if m and m.group(1) not in self_rels and push(store, seen, m.group(1), "carte", False, cap):
                    return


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
    cap = max(1, min(int(args.max_items), 25))
    pistes: list[str] = []
    seen: set[str] = set()
    for md in targets:
        suggest_for(case, md, self_rels, cap, pistes, seen)
        if len(pistes) >= cap:
            break
    emit(f"PISTES (heuristique, à vérifier) — {len(pistes)} piste(s)")
    if pistes:
        emit("")
        emit("\n".join(pistes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
