#!/usr/bin/env python3
"""
agent-lab :: carte.py  v1.1.0

Carte d'un projet : quatre roles, index de fichiers, ancrage dans l'affaire.
Pas une base vectorielle. Search sans corps. Get tronque. Stage d'un fichier
choisi. Le canonique reste en lecture seule.

Usage
-----
  carte.py search --query "bus" [--focus sujet|activite|pilotage] --root .
  carte.py get --path reference/note.txt --root .
  carte.py stage --path reference/note.txt [--pages 1,3-4] --root .
  carte.py unstage --path reference/note.txt --root .
  carte.py report --target sujets/theme/NOTES.md --sentence "..." --root .

Codes de sortie
---------------
  0 ok | 2 usage | 3 absent | 4 extraction | 5 hors role | 6 ecriture
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parent

TOOL = "agent-lab/carte.py"
VERSION = "1.1.0"
# Un ancrage est un seul fichier deja choisi. Le plafond de 180 s vaut pour
# un lot. Ici on attend, sous le timeout MCP de 3600 s.
STAGE_EXTRACT_TIMEOUT_S = 3300
MAX_HITS = 8
MAX_PAGES = 8
PREVIEW_CHARS = 4000
DESC_LEN = 160
MAX_TERMS = 800
EXTRACT_READ_CHARS = 2_000_000
STOPWORDS = frozenset(
    """
    a au aux avec ce ces cet cette chez comme dans de des du elle en est et
    eu eux il je la le les leur leurs lui ma mais me mes moi mon ne ni nos
    notre nous on ont ou par pas plus pour qu que qui sa se ses son sur ta te
    tes ton tu un une vos votre vous the and for with from this that are was
    not but its into vers depuis apres après avant lors afin ainsi alors aussi
    autre autres même meme tout tous toute toutes peut fait etre être ete été
    dont donc car sous sans entre
    """.split()
)
ROLE_ORDER = ("reference", "sujets", "activites", "pilotage")
PAGE_UNITS = {"pages", "sheets", "slides"}
DOC_EXT = {
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".xlsm",
    ".xlsb",
    ".ppt",
    ".pptx",
    ".odt",
    ".ods",
    ".csv",
    ".txt",
    ".md",
    ".markdown",
}
LAYOUT_DIRS = {"sources", "extracts", "output", "analysis", "images"}
DEFAULT_IGNORE = {
    "_bak",
    "old",
    "temp",
    "export",
    ".obsidian",
    "__macosx",
    ".git",
    "node_modules",
    ".kilo",
    "cursor",
    ".agent-lab",
}
PAGE_RE = re.compile(r"<!-- page:(\d+) ")
TOKEN_RE = re.compile(r"[0-9A-Za-z\u00c0-\u024f]{2,}")
CONCLUSION_NOTE = (
    "Conclusion datee d'une autre affaire. Un chiffre est a confirmer."
)


class CarteError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def emit(text: str) -> None:
    payload = text if text.endswith("\n") else text + "\n"
    sys.stdout.buffer.write(payload.encode("utf-8"))
    sys.stdout.buffer.flush()


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_rel(raw: str) -> str | None:
    text = (raw or "").replace("\\", "/").strip().strip("/")
    if not text or text.startswith("/") or re.match(r"^[A-Za-z]:", text):
        return None
    parts = [part for part in text.split("/") if part and part != "."]
    if not parts or any(part == ".." for part in parts):
        return None
    return "/".join(parts)


def find_project(start: Path) -> Path | None:
    """Remonte jusqu'a un projet.json qui declare des roles. S'arrete au home."""
    current = start.resolve()
    home = Path.home().resolve()
    for parent in (current, *current.parents):
        if parent != current and parent == home:
            marker = parent / "projet.json"
            if _marker_ok(marker):
                return parent
            return None
        if _marker_ok(parent / "projet.json"):
            return parent
        if parent == parent.parent:
            break
    return None


def _marker_ok(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return isinstance(data, dict) and isinstance(data.get("roles"), dict)


def load_marker(project: Path) -> dict[str, Any]:
    data = json.loads((project / "projet.json").read_text(encoding="utf-8"))
    roles: dict[str, list[str]] = {}
    raw_roles = data.get("roles") or {}
    for name in ROLE_ORDER:
        value = raw_roles.get(name, [])
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            raise CarteError(2, f"role invalide : {name}")
        cleaned: list[str] = []
        for item in value:
            rel = safe_rel(str(item))
            if rel is None:
                raise CarteError(2, f"chemin de role invalide : {item}")
            cleaned.append(rel)
        roles[name] = cleaned
    if not any(roles[name] for name in ("reference", "sujets", "activites")):
        raise CarteError(2, "projet.json sans reference, sujets ni activites")
    extra = data.get("ignore") or []
    if not isinstance(extra, list):
        raise CarteError(2, "ignore doit etre une liste")
    ignore = set(DEFAULT_IGNORE)
    ignore.update(str(item).casefold() for item in extra if str(item).strip())
    return {"roles": roles, "ignore": ignore}


def project_of(case: Path) -> tuple[Path, dict[str, Any]]:
    found = find_project(case)
    if found is None:
        raise CarteError(
            3,
            "PROJET ABSENT — pas de projet.json au-dessus de l'affaire. "
            "La carte s'arrete. On reste dans l'affaire.",
        )
    return found, load_marker(found)


def role_of(rel: str, roles: dict[str, list[str]]) -> str | None:
    for name in ROLE_ORDER:
        for root in roles[name]:
            if rel == root or rel.startswith(root + "/"):
                return name
    return None


def locate(project: Path, roles: dict[str, list[str]], raw: str) -> tuple[Path, str, str]:
    text = (raw or "").strip()
    if not text:
        raise CarteError(2, "chemin vide")
    if ".." in Path(text.replace("\\", "/")).parts:
        raise CarteError(5, "chemin hors role")
    candidate = Path(text)
    if not candidate.is_absolute():
        candidate = project / text
    try:
        resolved = candidate.resolve()
        rel = resolved.relative_to(project.resolve())
    except (OSError, ValueError) as exc:
        raise CarteError(5, "chemin hors projet") from exc
    rel_txt = rel.as_posix()
    role = role_of(rel_txt, roles)
    if role is None:
        raise CarteError(5, "chemin hors role")
    if not resolved.exists():
        raise CarteError(3, f"fichier absent : {rel_txt}")
    return resolved, rel_txt, role


def _ignored(rel: Path, ignore: set[str]) -> bool:
    return any(part.casefold() in ignore for part in rel.parts)


def _snapshot_inside(rel: Path) -> bool:
    parts = rel.parts
    return "extracts" in parts and "projet" in parts and parts.index("extracts") + 1 < len(parts) and parts[parts.index("extracts") + 1] == "projet"


def kind_of(path: Path, project_rel: Path) -> str | None:
    if _snapshot_inside(project_rel):
        return None
    name = path.name
    if name in {"_index.json", "_quality.json", "AGENTS.md", "REPRISE.md"} or name.startswith("."):
        return None
    pr = [p.casefold() for p in project_rel.parts]
    for i in range(len(pr) - 1):
        if pr[i] == "output" and pr[i + 1] == "reprise":
            return None
    parts = set(project_rel.parts)
    suffix = path.suffix.lower()
    if "_preview" in project_rel.parts:
        return None
    if name == "NOTES.md":
        return "notes"
    if suffix == ".md" and "extracts" in parts:
        return "extrait"
    if suffix == ".md" and "output" in parts:
        return "output"
    if suffix in DOC_EXT and "extracts" not in parts and "output" not in parts:
        return "fichier"
    return None


def describe_text(text: str) -> str:
    body = text
    if body.startswith("---"):
        end = body.find("\n---", 3)
        if end != -1:
            body = body[end + 4 :]
    for line in body.splitlines():
        cleaned = line.strip()
        if cleaned.startswith("<!--"):
            continue
        cleaned = cleaned.lstrip("#").strip()
        if cleaned and not cleaned.startswith("Conclusion datee"):
            return cleaned[:DESC_LEN]
    return ""


def describe_file(path: Path) -> str:
    if path.suffix.lower() not in {".md", ".markdown", ".txt"}:
        return ""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")[:8000]
    except OSError:
        return ""
    return describe_text(text)


def _md_body(text: str) -> str:
    body = text
    if body.startswith("---"):
        end = body.find("\n---", 3)
        if end != -1:
            body = body[end + 4 :]
    return re.sub(r"<!--.*?-->", " ", body, flags=re.DOTALL)


def terms_of(text: str) -> str:
    """Mots cherchables d'un extrait : titres, identifiants, puis le vocabulaire.

    Le frontmatter et les ancres de page ne comptent pas. Plafond pour que
    le cache reste un catalogue, pas une copie du fichier.
    """
    body = _md_body(text)[:EXTRACT_READ_CHARS]
    headings: list[str] = []
    numbered: list[str] = []
    words: list[str] = []
    seen: set[str] = set()

    def take(token: str, dest: list[str]) -> None:
        if token in seen or token in STOPWORDS or len(token) < 3:
            return
        seen.add(token)
        dest.append(token)

    for line in body.splitlines():
        if not line.strip().startswith("#"):
            continue
        for token in TOKEN_RE.findall(line.casefold()):
            take(token, headings)
    for token in TOKEN_RE.findall(body.casefold()):
        if any(ch.isdigit() for ch in token):
            take(token, numbered)
    if len(headings) + len(numbered) < MAX_TERMS:
        for token in TOKEN_RE.findall(body.casefold()):
            if len(token) < 4:
                continue
            take(token, words)
            if len(headings) + len(numbered) + len(words) >= MAX_TERMS:
                break
    return " ".join((headings + numbered + words)[:MAX_TERMS])


def read_extract_index(path: Path) -> tuple[str, str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "", ""
    return describe_text(text), terms_of(text)


def layer_for(role: str, kind: str) -> str:
    if kind in {"output", "notes"}:
        return "conclusion"
    if role == "reference":
        return "reference"
    return "extrait"


def cache_path(project: Path) -> Path:
    return project / ".agent-lab" / "carte.json"


def load_cache(project: Path) -> dict[str, Any]:
    path = cache_path(project)
    if not path.is_file():
        return {"version": 1, "entries": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"version": 1, "entries": {}}
    if not isinstance(data, dict) or not isinstance(data.get("entries"), dict):
        return {"version": 1, "entries": {}}
    return data


def save_cache(project: Path, data: dict[str, Any]) -> None:
    path = cache_path(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rebuild_index(project: Path, marker: dict[str, Any]) -> dict[str, Any]:
    previous = load_cache(project).get("entries") or {}
    entries: dict[str, Any] = {}
    ignore: set[str] = marker["ignore"]
    roles: dict[str, list[str]] = marker["roles"]
    for role, roots in roles.items():
        for raw_root in roots:
            root = (project / raw_root).resolve()
            try:
                root.relative_to(project.resolve())
            except ValueError:
                continue
            if not root.is_dir():
                continue
            for current, dirnames, filenames in os.walk(root):
                cur = Path(current)
                try:
                    rel_dir = cur.resolve().relative_to(project.resolve())
                except ValueError:
                    dirnames[:] = []
                    continue
                if _ignored(rel_dir, ignore):
                    dirnames[:] = []
                    continue
                kept: list[str] = []
                for name in dirnames:
                    if name.casefold() in ignore:
                        continue
                    child = rel_dir / name
                    if _ignored(child, ignore) or _snapshot_inside(child):
                        continue
                    kept.append(name)
                    if name.casefold() in LAYOUT_DIRS:
                        continue
                    rel_txt = child.as_posix()
                    entries[rel_txt] = _entry(rel_txt, role, "dossier", "", 0, 0)
                dirnames[:] = kept
                for name in filenames:
                    path = cur / name
                    try:
                        rel = path.resolve().relative_to(project.resolve())
                    except ValueError:
                        continue
                    if _ignored(rel, ignore):
                        continue
                    kind = kind_of(path, rel)
                    if kind is None:
                        continue
                    rel_txt = rel.as_posix()
                    try:
                        stat = path.stat()
                    except OSError:
                        continue
                    old = previous.get(rel_txt) if isinstance(previous.get(rel_txt), dict) else None
                    description = ""
                    terms = ""
                    cached = (
                        old
                        and old.get("mtime_ns") == stat.st_mtime_ns
                        and old.get("size") == stat.st_size
                        and (kind != "extrait" or "terms" in old)
                    )
                    if cached:
                        description = str(old.get("description") or "")
                        terms = str(old.get("terms") or "")
                    elif kind == "extrait":
                        description, terms = read_extract_index(path)
                    elif kind != "dossier":
                        description = describe_file(path)
                    entries[rel_txt] = _entry(
                        rel_txt,
                        role,
                        kind,
                        description,
                        stat.st_mtime_ns,
                        stat.st_size,
                        terms,
                    )
    data = {"version": 1, "built_at": now_iso(), "entries": entries}
    save_cache(project, data)
    return data


def _entry(
    rel: str,
    role: str,
    kind: str,
    description: str,
    mtime_ns: int,
    size: int,
    terms: str = "",
) -> dict[str, Any]:
    return {
        "path": rel,
        "role": role,
        "kind": kind,
        "layer": layer_for(role, kind),
        "description": description,
        "terms": terms,
        "mtime_ns": mtime_ns,
        "size": size,
    }


def tokens_of(query: str) -> list[str]:
    return TOKEN_RE.findall(query.casefold())


def haystack(entry: dict[str, Any]) -> tuple[str, str, str, str]:
    path = str(entry.get("path") or "").casefold()
    return (
        path,
        Path(path).name.casefold(),
        str(entry.get("description") or "").casefold(),
        str(entry.get("terms") or "").casefold(),
    )


def score_of(entry: dict[str, Any], tokens: list[str]) -> int:
    """Un ou deux mots : tous doivent matcher, dans le chemin, le titre ou les termes."""
    path, name, desc, terms = haystack(entry)
    if not tokens or not all(
        token in path or token in desc or token in terms for token in tokens
    ):
        return 0
    file_bonus = 0 if entry.get("kind") == "dossier" else 1
    if all(token in name for token in tokens):
        return 4 + file_bonus
    if terms and all(token in terms for token in tokens):
        return 3 + file_bonus
    if desc and all(token in desc for token in tokens):
        return 3 + file_bonus
    return 1 + file_bonus


def rank_score(entry: dict[str, Any], tokens: list[str], df: dict[str, int]) -> float:
    """Trois mots ou plus : le mot rare dans un extrait pèse plus qu'un mot partout."""
    path, name, desc, terms = haystack(entry)
    blob = f"{path}\n{desc}\n{terms}"
    matched = [token for token in tokens if df.get(token) and token in blob]
    if not matched:
        return 0.0
    score = sum(1.0 / df[token] for token in matched)
    if all(token in name for token in tokens):
        score += 4
    return score


def focus_order(focus: str) -> list[str]:
    if focus == "sujet":
        return ["reference", "sujets", "activites"]
    if focus == "activite":
        return ["reference", "activites", "sujets"]
    if focus == "pilotage":
        return ["pilotage"]
    if focus:
        raise CarteError(2, "focus : sujet, activite, pilotage, ou vide")
    return ["reference", "sujets", "activites"]


def search(case: Path, query: str, focus: str) -> str:
    tokens = tokens_of(query)
    if not tokens:
        raise CarteError(2, "requete vide")
    project, marker = project_of(case)
    data = rebuild_index(project, marker)
    entries = list(data["entries"].values())
    lines = [f"CARTE focus={focus or 'auto'}", ""]
    shown = 0
    broad = len(tokens) >= 3
    for role in focus_order(focus):
        pool = [entry for entry in entries if entry.get("role") == role]
        df: dict[str, int] = {}
        if broad:
            for token in tokens:
                df[token] = sum(
                    1
                    for entry in pool
                    if token in "\n".join(haystack(entry))
                )
        ranked = []
        for entry in pool:
            score = rank_score(entry, tokens, df) if broad else score_of(entry, tokens)
            if score:
                ranked.append((score, str(entry.get("path") or ""), entry))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        hits = ranked[:MAX_HITS]
        if not hits:
            continue
        shown += len(hits)
        lines.append(f"## {role}")
        for _score, _path, entry in hits:
            label = str(entry.get("kind") or "fichier")
            if entry.get("layer") == "conclusion":
                label += ", conclusion datee"
            desc = str(entry.get("description") or "")
            suffix = f" — {desc}" if desc else ""
            lines.append(f"- {entry['path']} ({label}){suffix}")
        lines.append("")
    if not shown:
        lines.append("Aucun hit.")
        lines.append("")
    lines.append(
        "N'appelle pas carte_get ni carte_stage tant qu'un chemin n'est pas choisi."
    )
    return "\n".join(lines)


def inventory(path: Path) -> dict[str, Any]:
    """Compte pages ou feuilles. --in reste relatif : extract.py refuse un absolu."""
    parent = path.parent
    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "extract.py"),
            "--inventory-only",
            "--file",
            path.name,
            "--root",
            str(parent),
            "--in",
            ".",
            "--json-report",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return {}
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {}
    files = payload.get("files") if isinstance(payload, dict) else None
    if not isinstance(files, list) or not files or not isinstance(files[0], dict):
        return {}
    return files[0]


def units_of(path: Path) -> tuple[int, str]:
    if path.is_dir():
        return 0, "dossier"
    suffix = path.suffix.lower()
    if suffix in {".md", ".markdown", ".txt"}:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        pages = {int(item) for item in PAGE_RE.findall(text)}
        if pages:
            return len(pages), "pages"
        return 1, "fichier"
    info = inventory(path)
    count = info.get("units")
    unit = str(info.get("unit_name") or "")
    if isinstance(count, int) and unit:
        return count, unit
    if suffix == ".pdf":
        raise CarteError(4, "inventaire impossible")
    return 1, "fichier"


def get_entry(case: Path, raw: str) -> str:
    project, marker = project_of(case)
    rebuild_index(project, marker)
    path, rel, role = locate(project, marker["roles"], raw)
    cache = load_cache(project)["entries"].get(rel) or {}
    kind = str(cache.get("kind") or ("dossier" if path.is_dir() else "fichier"))
    layer = str(cache.get("layer") or layer_for(role, kind))
    lines = [
        f"chemin: {rel}",
        f"role: {role}",
        f"kind: {kind}",
        f"layer: {layer}",
    ]
    description = str(cache.get("description") or "")
    if description:
        lines.append(f"description: {description}")
    if path.is_dir():
        lines.append("unites: dossier")
        lines.append("")
        lines.append("Contenu, noms seulement :")
        count = 0
        for child in sorted(path.iterdir(), key=lambda item: item.name.casefold()):
            if child.name.casefold() in marker["ignore"] or child.name.startswith("."):
                continue
            lines.append(f"- {child.name}")
            count += 1
            if count >= 20:
                break
        return "\n".join(lines)
    count, unit = units_of(path)
    lines.append(f"unites: {count} {unit}")
    if unit in PAGE_UNITS and count > MAX_PAGES:
        lines.append(
            f"Au-dela de {MAX_PAGES} {unit}, pages est obligatoire "
            f"(1 ou 3-5,8), plafond {MAX_PAGES}. "
            "pages=all seulement si l'utilisateur a dit d'ancrer tout le document."
        )
    preview = ""
    if path.suffix.lower() in {".md", ".markdown", ".txt"}:
        try:
            preview = path.read_text(encoding="utf-8", errors="replace")[:PREVIEW_CHARS]
        except OSError:
            preview = ""
    lines.append("")
    if preview:
        lines.append(preview.rstrip())
    else:
        lines.append("Pas de corps texte. Choisir des pages, puis carte_stage.")
    return "\n".join(lines)


def parse_pages(raw: str) -> list[int]:
    text = (raw or "").strip()
    if not text:
        return []
    found: list[int] = []
    for part in text.split(","):
        piece = part.strip()
        if not piece:
            continue
        try:
            if "-" in piece:
                left, right = piece.split("-", 1)
                start, end = int(left), int(right)
                if start < 1 or end < start:
                    raise ValueError
                found.extend(range(start, end + 1))
            else:
                number = int(piece)
                if number < 1:
                    raise ValueError
                found.append(number)
        except ValueError as exc:
            raise CarteError(2, f"pages invalides : {raw}") from exc
    unique: list[int] = []
    for number in found:
        if number not in unique:
            unique.append(number)
    if len(unique) > MAX_PAGES:
        raise CarteError(
            2,
            f"{len(unique)} pages demandees, plafond {MAX_PAGES}. "
            "pages=all pour le document entier, pas une plage au-dela du plafond.",
        )
    unique.sort()
    return unique


def snapshot_paths(case: Path, rel: str) -> tuple[Path, Path, str]:
    """Retourne md, meta, chemin relatif du md."""
    if rel.lower().endswith(".md"):
        md_rel = f"extracts/projet/{rel}"
    else:
        md_rel = f"extracts/projet/{rel}.md"
    md_path = case / md_rel
    meta_path = md_path.with_name(md_path.name.removesuffix(".md") + ".meta.json")
    return md_path, meta_path, md_rel.replace("\\", "/")


def journal_path(case: Path) -> Path:
    return case / "extracts" / "projet" / "_index.json"


def load_journal(case: Path) -> list[dict[str, Any]]:
    path = journal_path(case)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def save_journal(case: Path, items: list[dict[str, Any]]) -> None:
    path = journal_path(case)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"items": items}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def trim_pages(text: str, pages: list[int]) -> str:
    if not pages:
        return text if text.endswith("\n") else text + "\n"
    matches = list(PAGE_RE.finditer(text))
    if not matches:
        raise CarteError(2, "pas d'ancre de page : ne pas passer pages")
    head = text[: matches[0].start()].rstrip()
    wanted = set(pages)
    chunks: list[str] = []
    found: set[int] = set()
    for index, match in enumerate(matches):
        number = int(match.group(1))
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        if number in wanted:
            chunks.append(text[match.start() : end].rstrip())
            found.add(number)
    missing = wanted - found
    if missing:
        names = ", ".join(str(item) for item in sorted(missing))
        raise CarteError(2, f"pages absentes : {names}")
    body = "\n\n".join(chunks)
    glued = f"{head}\n\n{body}\n" if head else body + "\n"
    return glued


def upsert_front(text: str, fields: dict[str, str]) -> str:
    lines = [f"{key}: {yaml_quote(value)}" for key, value in fields.items()]
    block = "\n".join(lines)
    if text.startswith("---\n"):
        end = text.find("\n---", 3)
        if end != -1:
            head = text[4:end]
            rest = text[end + 4 :]
            kept: list[str] = []
            for line in head.splitlines():
                key = line.split(":", 1)[0].strip()
                if key not in fields:
                    kept.append(line)
            merged = "\n".join(kept + lines)
            return f"---\n{merged}\n---\n{rest.lstrip(chr(10))}"
    return f"---\n{block}\n---\n\n{text.lstrip()}"


def yaml_quote(value: str) -> str:
    text = str(value or "").replace("\n", " ").strip()
    if not text:
        return '""'
    if re.search(r"[:#\[\]{}\"']", text) or text != text.strip():
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return text


def _catalog_from_file(path: Path, kind: str) -> tuple[str, str]:
    if kind == "extrait" and path.is_file():
        return read_extract_index(path)
    if kind == "dossier" or not path.is_file():
        return "", ""
    return describe_file(path), ""


def _write_catalog(
    project: Path, marker: dict[str, Any], rel: str, description: str, terms: str
) -> None:
    data = rebuild_index(project, marker)
    entry = data["entries"].get(rel)
    if not isinstance(entry, dict):
        return
    entry["description"] = (description or "")[:DESC_LEN]
    entry["terms"] = terms or ""
    save_cache(project, data)


def index_sources(case: Path, pairs: list[tuple[Path, Path]]) -> None:
    """Une source extraite dans l'affaire alimente la carte, comme un ancrage.

    Pas de projet.json : CarteError, l'appelant laisse l'extraction reussir.
    """
    project, marker = project_of(case)
    data = rebuild_index(project, marker)
    changed = False
    root = project.resolve()
    for source, md in pairs:
        try:
            rel = source.resolve().relative_to(root).as_posix()
            text = md.read_text(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            continue
        entry = data["entries"].get(rel)
        if not isinstance(entry, dict):
            continue
        entry["description"] = describe_text(text)[:DESC_LEN]
        entry["terms"] = terms_of(text)
        changed = True
    if changed:
        save_cache(project, data)


def remember_snapshot(project: Path, marker: dict[str, Any], rel: str, text: str) -> None:
    """Le Markdown ancre alimente la carte. L'instantane extracts/projet/ en est exclu."""
    _write_catalog(project, marker, rel, describe_text(text), terms_of(text))


def forget_snapshot(project: Path, marker: dict[str, Any], rel: str) -> None:
    data = rebuild_index(project, marker)
    entry = data["entries"].get(rel)
    if not isinstance(entry, dict):
        return
    description, terms = _catalog_from_file(project / rel, str(entry.get("kind") or ""))
    entry["description"] = (description or "")[:DESC_LEN]
    entry["terms"] = terms or ""
    save_cache(project, data)


def _stage_source(canonical: Path, in_dir: Path) -> str:
    """Copie locale dans le bac de travail. Le canonique n'est pas le --file."""
    staged = in_dir / canonical.name
    try:
        os.link(canonical, staged)
    except OSError:
        shutil.copy2(canonical, staged)
    return staged.name


def run_extract(canonical: Path, out_rel: str, work: Path) -> Path:
    """Extrait un fichier choisi. --allow-heavy : pas le plafond de lot de 180 s."""
    out_dir = work / "out"
    in_dir = work / "in"
    in_dir.mkdir(parents=True, exist_ok=True)
    source_name = _stage_source(canonical, in_dir)
    try:
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS / "extract.py"),
                "--file",
                source_name,
                "--root",
                str(work),
                "--in",
                "in",
                "--out",
                "out",
                "--out-rel",
                out_rel,
                "--vlm",
                "off",
                "--force",
                "--allow-heavy",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=STAGE_EXTRACT_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as exc:
        raise CarteError(
            4,
            f"extraction interrompue apres {STAGE_EXTRACT_TIMEOUT_S} s : {canonical.name}",
        ) from exc
    produced = out_dir / f"{out_rel}.md"
    if proc.returncode != 0 or not produced.is_file():
        detail = (proc.stderr or proc.stdout or "extraction muette").strip()
        last = detail.splitlines()[-1][:400] if detail else "extraction muette"
        if "lourds" in last.casefold():
            last = f"{canonical.name} n'a pas rendu de texte. {last}"
        raise CarteError(4, last)
    return produced


def wants_entire(raw: str) -> bool:
    return (raw or "").strip().casefold() in {"all", "tout"}


def stage(case: Path, raw: str, pages_raw: str) -> str:
    project, marker = project_of(case)
    path, rel, role = locate(project, marker["roles"], raw)
    if path.is_dir():
        raise CarteError(2, "un dossier ne s'ancre pas : choisir un fichier")
    entire = wants_entire(pages_raw)
    pages = [] if entire else parse_pages(pages_raw)
    count, unit = units_of(path)
    if unit in PAGE_UNITS and count > MAX_PAGES and not pages and not entire:
        raise CarteError(
            2,
            f"{count} {unit}, plafond {MAX_PAGES}. "
            "carte_stage exige pages (exemple 1,3-4) apres un oui, "
            "ou pages=all si l'utilisateur a dit d'ancrer tout le document.",
        )
    digest = sha256_file(path)
    md_path, meta_path, md_rel = snapshot_paths(case, rel)
    items = load_journal(case)
    current = next((item for item in items if item.get("canonical") == rel), None)
    if (
        current
        and current.get("sha256") == digest
        and list(current.get("pages") or []) == pages
        and md_path.is_file()
    ):
        try:
            remember_snapshot(
                project, marker, rel, md_path.read_text(encoding="utf-8", errors="replace")
            )
        except OSError:
            pass
        return f"deja ancre : {md_rel}"
    kind = kind_of(path, Path(rel)) or "fichier"
    layer = layer_for(role, kind)
    carried_numbers: list[Any] | None = None
    if path.suffix.lower() in {".md", ".markdown"} or kind in {"extrait", "output", "notes"}:
        try:
            body = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise CarteError(6, f"lecture impossible : {exc}") from exc
    else:
        with tempfile.TemporaryDirectory(prefix="carte-") as tmp:
            produced = run_extract(path, safe_rel(rel) or Path(rel).name, Path(tmp))
            body = produced.read_text(encoding="utf-8", errors="replace")
            produced_meta = produced.with_name(produced.name.removesuffix(".md") + ".meta.json")
            if produced_meta.is_file():
                try:
                    carried = json.loads(produced_meta.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    carried = {}
                if isinstance(carried, dict) and isinstance(carried.get("numbers"), list):
                    carried_numbers = carried["numbers"]
    body = trim_pages(body, pages)
    fields = {
        "produced_by": f"{TOOL} {VERSION}",
        "layer": layer,
        "role": role,
        "canonical": rel,
        "canonical_path": path.resolve().as_posix(),
        "sha256": digest,
        "staged_at": now_iso(),
    }
    if entire or pages:
        counts: dict[str, int] = {}
        for method in re.findall(r"<!-- page:\d+ method:([A-Za-z0-9_-]+)", body):
            counts[method] = counts.get(method, 0) + 1
        fields["pages"] = "all" if entire else str(len(pages))
        if counts:
            fields["methods"] = " ".join(
                f"{key}={value}" for key, value in sorted(counts.items())
            )
    text = upsert_front(body, fields)
    if layer == "conclusion" and CONCLUSION_NOTE not in text:
        end = text.find("\n---", 3)
        if text.startswith("---\n") and end != -1:
            insert_at = end + 4
            text = text[:insert_at] + "\n" + CONCLUSION_NOTE + "\n" + text[insert_at:]
        else:
            text = CONCLUSION_NOTE + "\n\n" + text
    if path.resolve() == md_path.resolve():
        raise CarteError(5, "refus d'ecrire le canonique")
    before = path.read_bytes()
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(text, encoding="utf-8")
    meta = {
        "canonical": rel,
        "canonical_path": path.resolve().as_posix(),
        "role": role,
        "layer": layer,
        "kind": kind,
        "sha256": digest,
        "pages": pages,
        "extract": md_rel,
        "staged_at": fields["staged_at"],
        "produced_by": fields["produced_by"],
    }
    if carried_numbers is not None:
        if pages:
            wanted = set(pages)
            carried_numbers = [
                item
                for item in carried_numbers
                if isinstance(item, dict) and item.get("page") in wanted
            ]
        meta["numbers"] = carried_numbers
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if path.read_bytes() != before:
        raise CarteError(6, "le canonique a change pendant l'ancrage")
    items = [item for item in items if item.get("canonical") != rel]
    items.append(
        {
            "canonical": rel,
            "role": role,
            "layer": layer,
            "sha256": digest,
            "pages": pages,
            "extract": md_rel,
            "staged_at": fields["staged_at"],
        }
    )
    save_journal(case, items)
    remember_snapshot(project, marker, rel, text)
    return f"ancre : {md_rel}\nlayer: {layer}\nsha256: {digest}"


def citation_files(case: Path, needles: list[str]) -> list[str]:
    wanted = [item for item in needles if item]
    if not wanted:
        return []
    candidates: list[Path] = []
    notes = case / "NOTES.md"
    if notes.is_file():
        candidates.append(notes)
    for folder in ("output", "analysis"):
        base = case / folder
        if base.is_dir():
            candidates.extend(sorted(base.rglob("*.md")))
    hits: list[str] = []
    resolved = case.resolve()
    for path in candidates:
        try:
            path.resolve().relative_to(resolved)
            text = path.read_text(encoding="utf-8")
        except (OSError, ValueError):
            continue
        if any(needle in text for needle in wanted):
            hits.append(path.resolve().relative_to(resolved).as_posix())
    return hits


def unstage(case: Path, raw: str) -> str:
    project, marker = project_of(case)
    _path, rel, _role = locate(project, marker["roles"], raw)
    items = load_journal(case)
    current = next((item for item in items if item.get("canonical") == rel), None)
    md_path, meta_path, md_rel = snapshot_paths(case, rel)
    if current is None and not md_path.is_file():
        raise CarteError(3, f"pas ancre : {rel}")
    extract_rel = str((current or {}).get("extract") or md_rel)
    for target in (md_path, meta_path):
        if target.is_file():
            target.unlink()
    save_journal(case, [item for item in items if item.get("canonical") != rel])
    forget_snapshot(project, marker, rel)
    cites = citation_files(case, [extract_rel, rel])
    lines = [f"retire : {extract_rel}"]
    if cites:
        lines.append("Citations restantes, a retirer a la main :")
        lines.extend(f"- {item}" for item in cites)
    else:
        lines.append("Aucune citation dans NOTES.md, output/, analysis/.")
    return "\n".join(lines)


def case_rel(project: Path, case: Path) -> str:
    try:
        return case.resolve().relative_to(project.resolve()).as_posix()
    except ValueError:
        return case.name


def meta_path_for_md(md_path: Path) -> Path:
    name = md_path.name
    if name.endswith(".md"):
        return md_path.with_name(name[:-3] + ".meta.json")
    return md_path.with_suffix(".meta.json")


def fts_database(case: Path) -> Path:
    project = find_project(case)
    if project is not None:
        path = project / ".agent-lab" / "fts.sqlite"
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
    digest = hashlib.sha256(str(case.resolve()).encode()).hexdigest()[:16]
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    root = Path(local) / "agent-lab" / "fts"
    root.mkdir(parents=True, exist_ok=True)
    return root / f"{digest}.sqlite"


def extract_is_stale(case: Path, md_path: Path, meta: dict[str, Any]) -> bool:
    source_rel = meta.get("source")
    if not isinstance(source_rel, str) or not source_rel.strip():
        return False
    norm = source_rel.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        return True
    if any(part == ".." for part in norm.split("/")):
        return True
    candidates: list[Path]
    if norm.startswith("sources/"):
        candidates = [case / norm]
    else:
        candidates = [case / "sources" / norm, case / norm]
    source = next((path for path in candidates if path.is_file()), None)
    if source is None:
        return True
    stored = str(meta.get("sha256") or "")
    if not stored:
        return False
    return sha256_file(source) != stored


def iter_extract_pages(text: str) -> list[tuple[int, str, str]]:
    pages: list[tuple[int, str, str]] = []
    for match in re.finditer(
        r"<!--\s*page:(\d+)\s+method:(\w+)(?P<rest>[^>]*)-->",
        text,
    ):
        page = int(match.group(1))
        method = match.group(2)
        start = match.end()
        next_anchor = re.search(r"<!--\s*page:\d+", text[start:])
        end = start + next_anchor.start() if next_anchor else len(text)
        body = text[start:end]
        pages.append((page, method, body))
    return pages


def fts_connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS pages USING fts5("
        "path UNINDEXED, page UNINDEXED, method UNINDEXED, cite UNINDEXED, "
        "body, tokenize=\"unicode61 tokenchars '-_.'\")"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, sha256 TEXT)"
    )
    return conn


def fts_rebuild(case: Path) -> str:
    db_path = fts_database(case)
    conn = fts_connect(db_path)
    indexed = 0
    skipped = 0
    for md_path in sorted((case / "extracts").rglob("*.md")):
        rel = md_path.relative_to(case).as_posix()
        if md_path.name.endswith(".annot.md"):
            conn.execute("DELETE FROM pages WHERE path = ?", (rel,))
            conn.execute("DELETE FROM files WHERE path = ?", (rel,))
            continue
        meta = {}
        meta_file = meta_path_for_md(md_path)
        if meta_file.is_file():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                meta = {}
        if extract_is_stale(case, md_path, meta):
            skipped += 1
            conn.execute("DELETE FROM pages WHERE path = ?", (rel,))
            conn.execute("DELETE FROM files WHERE path = ?", (rel,))
            continue
        digest = str(meta.get("sha256") or sha256_file(md_path))
        row = conn.execute("SELECT sha256 FROM files WHERE path = ?", (rel,)).fetchone()
        if row and row["sha256"] == digest:
            continue
        text = md_path.read_text(encoding="utf-8", errors="replace")
        conn.execute("DELETE FROM pages WHERE path = ?", (rel,))
        if rel.endswith(".msg.md"):
            cite = f"{rel}#mail"
            conn.execute(
                "INSERT INTO pages(path, page, method, cite, body) VALUES (?,?,?,?,?)",
                (rel, 0, "msg", cite, text),
            )
            indexed += 1
            conn.execute(
                "INSERT INTO files(path, sha256) VALUES (?,?) "
                "ON CONFLICT(path) DO UPDATE SET sha256=excluded.sha256",
                (rel, digest),
            )
            continue
        for page, method, body in iter_extract_pages(text):
            cite = f"{rel}#page:{page}"
            conn.execute(
                "INSERT INTO pages(path, page, method, cite, body) VALUES (?,?,?,?,?)",
                (rel, page, method, cite, body),
            )
            indexed += 1
        conn.execute(
            "INSERT INTO files(path, sha256) VALUES (?,?) "
            "ON CONFLICT(path) DO UPDATE SET sha256=excluded.sha256",
            (rel, digest),
        )
    conn.commit()
    conn.close()
    return f"fts : {db_path}\n{indexed} pages indexees, {skipped} extraits perimes ignores"


_FTS_SNIPPET_COLUMN = 4  # colonne body dans pages (fts5)


def _fts_token_match(phrase: str) -> str:
    """Recherche bm25 sur les tokens d'une phrase (repli si MATCH phrase vide)."""
    parts = re.findall(r"[\w]+(?:[-_.][\w]+)*", phrase, flags=re.UNICODE)
    if not parts:
        return phrase
    return " ".join(
        f'"{part}"' if re.search(r"[-_.]", part) else part for part in parts
    )


def fts_query(case: Path, query: str, limit: int = 8) -> str:
    db_path = fts_database(case)
    if not db_path.is_file():
        fts_rebuild(case)
    conn = fts_connect(db_path)
    if conn.execute("SELECT count(*) FROM pages").fetchone()[0] == 0:
        conn.close()
        fts_rebuild(case)
        conn = fts_connect(db_path)
    limit = max(1, min(limit, 25))
    q = (query or "").strip()
    if not q:
        conn.close()
        raise CarteError(2, "requete vide")
    def _format_rows(rows) -> list[str]:
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        from check_citations import format_cite  # noqa: WPS433

        out: list[str] = []
        for row in rows:
            flag = " (a confirmer)" if row["method"] == "vlm" else ""
            snip = row["snip"] if "snip" in row.keys() else row["body"].strip()[:200]
            cite = row["cite"] if "cite" in row.keys() else ""
            if cite.endswith("#mail"):
                label = f"[{cite}]"
            else:
                label = format_cite(row["path"], int(row["page"]))
            out.append(
                f"- {label} method:{row['method']}{flag}\n  {snip}"
            )
        return out

    select = (
        "SELECT path, page, method, cite, "
        f"snippet(pages, {_FTS_SNIPPET_COLUMN}, '[', ']', '…', 12) AS snip "
        "FROM pages WHERE pages MATCH ? ORDER BY bm25(pages) LIMIT ?"
    )

    def _match_rows(match_q: str):
        try:
            return conn.execute(select, (match_q, limit)).fetchall()
        except sqlite3.OperationalError:
            return []

    lines: list[str] = []
    if len(q) >= 2 and q[0] == q[-1] == '"':
        rows = _match_rows(q)
        if not rows:
            rows = _match_rows(_fts_token_match(q[1:-1]))
        lines = _format_rows(rows)
    else:
        rows = _match_rows(q)
        lines = _format_rows(rows)
    conn.close()
    if not lines:
        return f"aucun hit pour : {q}\nbase : {db_path}"
    return f"base : {db_path}\n" + "\n".join(lines)


def report(case: Path, target: str, sentence: str) -> str:
    text = (sentence or "").strip()
    if not text:
        raise CarteError(2, "phrase vide")
    project, marker = project_of(case)
    path, rel, role = locate(project, marker["roles"], target)
    if role != "sujets" or path.name != "NOTES.md" or not path.is_file():
        raise CarteError(5, "carte_report n'ecrit qu'en bas du NOTES.md d'un sujet")
    if path.resolve() == (case / "NOTES.md").resolve() and role_of(
        case_rel(project, case) + "/NOTES.md", marker["roles"]
    ) == "sujets":
        # L'affaire ouverte peut etre le sujet. Append reste le geste demande.
        pass
    stamp = date.today().isoformat()
    origin = case_rel(project, case)
    block = f"\n\n### Rapport — {stamp}\n\nDepuis `{origin}`.\n\n{text}\n"
    before = path.read_bytes()
    with path.open("a", encoding="utf-8") as handle:
        handle.write(block)
    if not path.read_text(encoding="utf-8").endswith(text + "\n"):
        path.write_bytes(before)
        raise CarteError(6, "rapport non ecrit")
    return f"rapport ajoute : {rel}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="carte.py")
    parser.add_argument("--root", default=".", help="racine de l'affaire ouverte")
    sub = parser.add_subparsers(dest="command", required=True)

    search_cmd = sub.add_parser("search")
    search_cmd.add_argument("--query", required=True)
    search_cmd.add_argument("--focus", default="")

    get_cmd = sub.add_parser("get")
    get_cmd.add_argument("--path", required=True)

    stage_cmd = sub.add_parser("stage")
    stage_cmd.add_argument("--path", required=True)
    stage_cmd.add_argument("--pages", default="")

    unstage_cmd = sub.add_parser("unstage")
    unstage_cmd.add_argument("--path", required=True)

    report_cmd = sub.add_parser("report")
    report_cmd.add_argument("--target", required=True)
    report_cmd.add_argument("--sentence", required=True)

    fts_cmd = sub.add_parser("fts")
    fts_cmd.add_argument("--query", default="")
    fts_cmd.add_argument("--limit", default="8")
    fts_cmd.add_argument("--rebuild", action="store_true")

    args = parser.parse_args(argv)
    case = Path(args.root).resolve()
    if not case.is_dir():
        print(f"affaire absente : {case}", file=sys.stderr)
        return 3
    try:
        if args.command == "search":
            emit(search(case, args.query, (args.focus or "").strip()))
        elif args.command == "get":
            emit(get_entry(case, args.path))
        elif args.command == "stage":
            emit(stage(case, args.path, args.pages))
        elif args.command == "unstage":
            emit(unstage(case, args.path))
        elif args.command == "fts":
            if args.rebuild:
                emit(fts_rebuild(case))
            else:
                emit(fts_query(case, args.query, int(args.limit or 8)))
        else:
            emit(report(case, args.target, args.sentence))
    except CarteError as exc:
        print(str(exc), file=sys.stderr)
        return exc.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
