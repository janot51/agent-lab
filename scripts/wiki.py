#!/usr/bin/env python3
"""
agent-lab :: wiki.py  v1.1.0

Connecteur Confluence lecture seule. Etagere de procedures, pas une preuve
d'affaire. Search sans corps, get tronque, stage dans extracts/wiki/.

Usage
-----
  wiki.py diagnose
  wiki.py search --query "qualification photodiode" [--space ATHENA-XIFU] [--limit 8]
  wiki.py get --page-id 123456 [--max-chars 4000]
  wiki.py stage --page-id 123456 --root .
  wiki.py unstage --page-id 123456 --root .

Codes de sortie
---------------
  0 ok | 2 usage | 4 creds/dependance | 5 espace ou page refuse | 6 ecriture
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from confluence_client import ConfluenceClient  # noqa: E402
from confluence_cql import CQLPlanner, CQLQuery, reciprocal_rank_fusion  # noqa: E402
from confluence_extract import (  # noqa: E402
    attachments_from_page,
    extract_page_text,
    page_author,
    page_labels,
    page_last_modified,
)

TOOL = "agent-lab/wiki.py"
VERSION = "1.1.0"
DEFAULT_BASE_URL = "https://confluence.cnes.fr"
DEFAULT_SPACE = "ATHENA-XIFU"
DEFAULT_HITS = 8
MAX_HITS = 25
SEARCH_TIMEOUT = 45
GET_TIMEOUT = 60
LAYER_NOTE = (
    "Wiki = contexte / procedure, PAS une preuve d'affaire. "
    "Un chiffre wiki est a confirmer sauf spec interne adoptee dans NOTES.md. "
    "PJ non telechargees : ouvrir l'URL pour cherry-pick."
)
SEARCH_RENDER_RULE = (
    "RESTITUE CETTE LISTE TELLE QUELLE dans le message de chat : chaque titre "
    "en lien markdown cliquable. Le tool question n'affiche que du texte brut "
    "(titre et id) : colle la liste dans le chat AVANT de l'appeler. "
    "Une liste seulement dans question laisse l'utilisateur sans URL. "
    "Ne filtre pas, ne resume pas a 1-2 pages. "
    "N'appelle pas wiki_get ni wiki_stage tant que l'utilisateur n'a pas "
    "designe une page. S'il demande plus de hits : relancer wiki_search "
    f"avec limit plus haut (max {MAX_HITS})."
)
PAGE_ID_RE = re.compile(
    r"(?:pageId=|/pages/viewpage\.action\?pageId=|/rest/api/content/|/pages/)(\d+)",
    re.IGNORECASE,
)
BARE_ID_RE = re.compile(r"^\d+$")


def home_dir() -> Path:
    return Path(os.environ.get("AGENT_LAB_HOME") or SCRIPTS.parent)


def env_value(name: str, fallback: str = "") -> str:
    value = os.environ.get(name, "").strip()
    if value:
        return value
    dotenv = home_dir() / ".env"
    if dotenv.is_file():
        for line in dotenv.read_text(encoding="utf-8-sig").splitlines():
            stripped = line.strip()
            if stripped.startswith(name + "="):
                found = stripped.split("=", 1)[1].strip().strip('"').strip("'")
                if found:
                    return found
    return fallback


def _bool_env(name: str, default: bool) -> bool:
    value = env_value(name)
    if not value:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def allowed_spaces() -> list[str]:
    raw = env_value("CONFLUENCE_SPACES", DEFAULT_SPACE)
    spaces = [part.strip() for part in raw.split(",") if part.strip()]
    return spaces or [DEFAULT_SPACE]


def resolve_space(space: str) -> str:
    allowed = allowed_spaces()
    mapping = {item.casefold(): item for item in allowed}
    target = (space or allowed[0]).strip()
    if not target:
        target = allowed[0]
    if target.casefold() not in mapping:
        raise WikiError(
            5,
            f"espace '{target}' hors allowlist ({', '.join(allowed)}). "
            "Pas de promenade hors CONFLUENCE_SPACES.",
        )
    return mapping[target.casefold()]


def parse_page_id(value: str) -> str:
    text = (value or "").strip()
    if BARE_ID_RE.fullmatch(text):
        return text
    match = PAGE_ID_RE.search(text)
    if match:
        return match.group(1)
    raise WikiError(2, f"page_id illisible : {value!r}. Un id numerique ou une URL avec pageId=.")


def credentials() -> tuple[str, str, str, bool]:
    user = env_value("CONFLUENCE_USER")
    token = env_value("CONFLUENCE_TOKEN")
    base = env_value("CONFLUENCE_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    verify = _bool_env("CONFLUENCE_VERIFY_SSL", False)
    if not user or not token:
        raise WikiError(
            4,
            "CONFLUENCE_USER / CONFLUENCE_TOKEN absents. "
            "Les renseigner dans l'env processus ou $AGENT_LAB_HOME/.env "
            "(compte personnel, lecture seule). Ne pas les coller dans l'affaire.",
        )
    return user, token, base, verify


def make_client(timeout: float) -> ConfluenceClient:
    user, token, base, verify = credentials()
    return ConfluenceClient(
        user=user,
        token=token,
        base_url=base,
        timeout=timeout,
        verify_ssl=verify,
    )


class WikiError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def slugify(title: str, max_len: int = 40) -> str:
    decomposed = unicodedata.normalize("NFKD", title or "")
    ascii_only = decomposed.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Za-z0-9]+", "-", ascii_only).strip("-").lower()
    return (slug[:max_len].strip("-") or "page")


def format_attachments(items: list[dict[str, Any]]) -> str:
    if not items:
        return "PJ: aucune"
    names = []
    for item in items:
        title = item.get("title") or "sans-nom"
        size = item.get("file_size")
        suffix = f" {int(size)} o" if isinstance(size, int) else ""
        names.append(f"{title}{suffix}")
    shown = names[:12]
    extra = f" (+{len(names) - 12})" if len(names) > 12 else ""
    return f"PJ: {len(items)} — " + "; ".join(shown) + extra


def space_key_of(page: dict[str, Any]) -> str:
    space = page.get("space") or {}
    return str(space.get("key") or "")


def version_of(page: dict[str, Any]) -> str:
    version = page.get("version") or {}
    number = version.get("number")
    return str(number) if number is not None else ""


def summarize_hit(client: ConfluenceClient, page: dict[str, Any]) -> dict[str, Any]:
    attachments = attachments_from_page(page)
    if not attachments:
        try:
            attachments = client.list_attachments(str(page.get("id") or ""))
            page["_attachments"] = attachments
        except Exception:
            attachments = []
    return {
        "id": str(page.get("id") or ""),
        "title": str(page.get("title") or ""),
        "space": space_key_of(page),
        "version": version_of(page),
        "last_modified": page_last_modified(page),
        "author": page_author(page),
        "url": client.page_web_url(page),
        "labels": page_labels(page),
        "attachments": attachments,
    }


def execute_cql_plan(
    client: ConfluenceClient,
    queries: list[CQLQuery],
    limit: int,
) -> tuple[list[list[dict[str, Any]]], list[CQLQuery], list[str]]:
    ranked_lists: list[list[dict[str, Any]]] = []
    successful: list[CQLQuery] = []
    failed: list[str] = []
    unique_page_ids: set[str] = set()
    target_results = limit
    weights: list[float] = []

    for query in sorted(queries, key=lambda item: item.stage):
        enough_results = len(unique_page_ids) >= target_results
        enough_variants = len(successful) >= 2
        if enough_results and enough_variants and not query.required:
            continue
        try:
            pages = client.search_all(
                query.cql, limit=min(limit, 50), max_results=limit
            )
        except Exception as exc:
            failed.append(f"{query.name}: {exc}")
            continue
        ranked_lists.append(pages)
        successful.append(query)
        weights.append(query.weight)
        unique_page_ids.update(str(page.get("id")) for page in pages)
    return ranked_lists, successful, failed


def search_pages(
    query: str,
    space: str = "",
    limit: int = DEFAULT_HITS,
    client: ConfluenceClient | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    space_key = resolve_space(space)
    cap = max(1, min(int(limit or DEFAULT_HITS), MAX_HITS))
    client = client or make_client(SEARCH_TIMEOUT)
    planner = CQLPlanner()
    intent = planner.normalize({}, query, catalog={"spaces": [{"key": space_key}]})
    queries = planner.compile(intent, spaces=[space_key])
    ranked_lists, _successful, failed = execute_cql_plan(client, queries, cap)
    fused = reciprocal_rank_fusion(
        ranked_lists,
        id_key="id",
        weights=[query.weight for query in _successful] if _successful else None,
    )[:cap]
    hits = [summarize_hit(client, page) for page in fused]
    return hits, failed


def format_search(hits: list[dict[str, Any]], failed: list[str]) -> str:
    lines = [LAYER_NOTE, SEARCH_RENDER_RULE, ""]
    if not hits:
        lines.append("Aucun hit. Elargir la question, ou verifier l'espace allowlist.")
        if failed:
            lines.append("CQL en echec : " + " | ".join(failed[:4]))
        return "\n".join(lines)
    lines.append(f"{len(hits)} hit(s), sans corps :")
    for index, hit in enumerate(hits, start=1):
        labels = ", ".join(hit.get("labels") or []) or "-"
        title = hit.get("title") or "sans titre"
        url = hit.get("url") or ""
        link = f"[{title}]({url})" if url else title
        lines.append(
            f"{index}. [{hit['space']}] {link}  id={hit['id']}  "
            f"v{hit['version'] or '?'}  {hit['last_modified'] or '?'}  "
            f"{hit['author'] or '?'}"
        )
        lines.append(f"   labels: {labels}  {format_attachments(hit.get('attachments') or [])}")
    if failed:
        lines.append("")
        lines.append("CQL partiel en echec : " + " | ".join(failed[:4]))
    lines.append("")
    lines.append(
        "Attends que l'utilisateur designe une page avant wiki_get / wiki_stage."
    )
    return "\n".join(lines)


def load_page(page_id: str, client: ConfluenceClient | None = None) -> dict[str, Any]:
    page_id = parse_page_id(page_id)
    client = client or make_client(GET_TIMEOUT)
    page = client.get_page(page_id)
    space = space_key_of(page)
    if not space:
        raise WikiError(5, f"page {page_id} sans cle d'espace, refusee.")
    resolve_space(space)
    attachments = attachments_from_page(page)
    if not attachments:
        try:
            attachments = client.list_attachments(page_id)
            page["_attachments"] = attachments
        except Exception:
            attachments = []
    meta = summarize_hit(client, page)
    meta["text"] = extract_page_text(page)
    meta["attachments"] = attachments
    return meta


def format_get(meta: dict[str, Any], max_chars: int) -> str:
    cap = max(200, int(max_chars or 4000))
    body = meta.get("text") or ""
    truncated = body[:cap]
    marker = ""
    if len(body) > cap:
        marker = "\n\n[tronque — wiki_stage pour le texte complet]\n"
    labels = ", ".join(meta.get("labels") or []) or "-"
    lines = [
        LAYER_NOTE,
        "",
        f"produced_by: {TOOL} {VERSION}",
        f"layer: wiki",
        f"title: {meta.get('title')}",
        f"space: {meta.get('space')}",
        f"page_id: {meta.get('id')}",
        f"version: {meta.get('version') or '?'}",
        f"last_modified: {meta.get('last_modified') or '?'}",
        f"author: {meta.get('author') or '?'}",
        f"url: [{meta.get('title') or 'ouvrir'}]({meta.get('url') or ''})",
        f"labels: {labels}",
        format_attachments(meta.get("attachments") or []),
        "",
        truncated + marker,
    ]
    return "\n".join(lines)


def wiki_dir(root: Path) -> Path:
    return root / "extracts" / "wiki"


def index_path(root: Path) -> Path:
    return wiki_dir(root) / "_index.json"


def load_index(root: Path) -> dict[str, Any]:
    path = index_path(root)
    if not path.is_file():
        return {"produced_by": f"{TOOL} {VERSION}", "pages": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"produced_by": f"{TOOL} {VERSION}", "pages": []}
    if not isinstance(data, dict):
        return {"produced_by": f"{TOOL} {VERSION}", "pages": []}
    data.setdefault("pages", [])
    return data


def write_index(root: Path, data: dict[str, Any]) -> None:
    path = index_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def yaml_quote(value: str) -> str:
    text = str(value or "").replace("\n", " ").strip()
    if not text:
        return '""'
    if re.search(r'[:#\[\]{}"\']', text) or text != text.strip():
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return text


def staged_markdown(meta: dict[str, Any]) -> str:
    names = [item.get("title") or "" for item in meta.get("attachments") or [] if item.get("title")]
    front = [
        "---",
        f"produced_by: {TOOL} {VERSION}",
        "layer: wiki",
        f"title: {yaml_quote(meta.get('title') or '')}",
        f"space: {yaml_quote(meta.get('space') or '')}",
        f"page_id: {yaml_quote(meta.get('id') or '')}",
        f"version: {yaml_quote(meta.get('version') or '')}",
        f"last_modified: {yaml_quote(meta.get('last_modified') or '')}",
        f"author: {yaml_quote(meta.get('author') or '')}",
        f"url: {yaml_quote(meta.get('url') or '')}",
        f"attachment_names: {yaml_quote('; '.join(names))}",
        "---",
        "",
        LAYER_NOTE,
        "",
        f"# {meta.get('title') or 'page'}",
        "",
        f"Source : {meta.get('url')}",
        "",
        meta.get("text") or "",
        "",
    ]
    return "\n".join(front)


def staged_path(root: Path, page_id: str) -> Path | None:
    """Fichier deja ancre pour cet id, sans appel reseau."""
    wanted = parse_page_id(page_id)
    for entry in load_index(root).get("pages", []):
        if str(entry.get("page_id")) == wanted:
            rel = entry.get("path") or ""
            path = (root / rel) if rel else None
            if path and path.is_file():
                return path
    return None


def already_staged(root: Path, page_id: str, version: str) -> Path | None:
    data = load_index(root)
    for entry in data.get("pages", []):
        if str(entry.get("page_id")) == str(page_id) and str(entry.get("version")) == str(version):
            rel = entry.get("path") or ""
            path = root / rel if rel else None
            if path and path.is_file():
                return path
    return None


def stage_page(
    page_id: str,
    root: Path,
    client: ConfluenceClient | None = None,
    force: bool = False,
) -> tuple[Path, bool]:
    if not force:
        existing = staged_path(root, page_id)
        if existing:
            return existing, False
    meta = load_page(page_id, client=client)
    existing = already_staged(root, meta["id"], meta.get("version") or "")
    if existing and not force:
        return existing, False
    space = meta.get("space") or DEFAULT_SPACE
    dest_dir = wiki_dir(root) / space
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{meta['id']}_{slugify(meta.get('title') or '')}.md"
    dest.write_text(staged_markdown(meta), encoding="utf-8")
    data = load_index(root)
    pages = [
        entry
        for entry in data.get("pages", [])
        if str(entry.get("page_id")) != str(meta["id"])
    ]
    rel = dest.relative_to(root).as_posix()
    pages.append(
        {
            "page_id": meta["id"],
            "title": meta.get("title"),
            "space": space,
            "url": meta.get("url"),
            "version": meta.get("version"),
            "last_modified": meta.get("last_modified"),
            "author": meta.get("author"),
            "path": rel,
            "staged_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
    )
    data["produced_by"] = f"{TOOL} {VERSION}"
    data["pages"] = pages
    write_index(root, data)
    return dest, True


def format_stage(path: Path, created: bool, root: Path | None = None) -> str:
    rel_path = path
    if root is not None:
        try:
            rel_path = path.relative_to(root)
        except ValueError:
            pass
    rel = Path(rel_path).as_posix()
    if created:
        action = "Ancree"
    else:
        action = "Deja ancree (meme page_id)"
    return (
        f"{LAYER_NOTE}\n\n"
        f"{action} : {rel}\n"
        "Lis ce fichier. Ne rappelle pas wiki_get ni wiki_stage. "
        "Retélécharger : wiki.py stage --force, seulement si l'utilisateur le demande.\n"
        "A coller dans NOTES.md : titre, date, URL, « memoire, pas mesure ». "
        "N'adopte une spec chiffree que si l'utilisateur le dit."
    )


def format_staged_hit(path: Path, root: Path) -> str:
    rel = path.relative_to(root).as_posix()
    return (
        f"{LAYER_NOTE}\n\n"
        f"Deja ancree : {rel}\n"
        "Lis ce fichier. Ne rappelle pas wiki_get ni wiki_stage."
    )


def confined_file(root: Path, rel: str, prefix: str, *, suffix: str = "") -> Path:
    """Chemin relatif sous prefix. Refuse absolu, .., _index.json, ou une sortie."""
    text = (rel or "").strip().replace("\\", "/")
    if not text or text.startswith("/") or re.match(r"^[A-Za-z]:", text):
        raise WikiError(5, f"chemin hors affaire : {rel}")
    path = Path(text)
    if path.is_absolute() or ".." in path.parts:
        raise WikiError(5, f"chemin hors affaire : {text}")
    prefix_norm = prefix.strip("/")
    if not text.startswith(prefix_norm + "/"):
        raise WikiError(5, f"chemin hors affaire : {text}")
    if path.name == "_index.json":
        raise WikiError(5, f"chemin hors affaire : {text}")
    if suffix and not text.endswith(suffix):
        raise WikiError(5, f"chemin hors affaire : {text}")
    resolved_root = root.resolve()
    target = (resolved_root / path).resolve()
    base = (resolved_root / prefix_norm).resolve()
    try:
        target.relative_to(base)
        target.relative_to(resolved_root)
    except ValueError as exc:
        raise WikiError(5, f"chemin hors affaire : {text}") from exc
    if target.is_dir():
        raise WikiError(5, f"chemin hors affaire : {text}")
    return target


def citation_files(root: Path, needles: list[str]) -> list[str]:
    wanted = [item for item in needles if item]
    if not wanted:
        return []
    candidates: list[Path] = []
    notes = root / "NOTES.md"
    if notes.is_file():
        candidates.append(notes)
    for folder in ("output", "analysis"):
        base = root / folder
        if base.is_dir():
            candidates.extend(sorted(base.rglob("*.md")))
    hits: list[str] = []
    resolved_root = root.resolve()
    for path in candidates:
        try:
            path.resolve().relative_to(resolved_root)
        except ValueError:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if any(needle in text for needle in wanted):
            hits.append(path.resolve().relative_to(resolved_root).as_posix())
    return hits


def unstage_page(root: Path, page_id: str) -> str:
    """Retire l'ancrage local. N'appelle pas Confluence."""
    wanted = parse_page_id(page_id)
    data = load_index(root)
    pages = [item for item in (data.get("pages") or []) if isinstance(item, dict)]
    current = next((item for item in pages if str(item.get("page_id")) == wanted), None)
    if current is None:
        raise WikiError(5, "page non ancree.")
    rel = str(current.get("path") or "").strip()
    path = confined_file(root, rel, "extracts/wiki", suffix=".md")
    cites = citation_files(root, [rel])
    if path.is_file():
        path.unlink()
        lines = [f"Desancree : {rel}"]
    else:
        lines = [f"Deja absent : {rel}", "Journal retire."]
    data["pages"] = [item for item in pages if str(item.get("page_id")) != wanted]
    data["produced_by"] = f"{TOOL} {VERSION}"
    write_index(root, data)
    if cites:
        lines.append("Citations restantes : " + ", ".join(cites))
        lines.append("Retire ces lignes. Ce tool ne les reecrit pas.")
    else:
        lines.append("Aucune citation dans NOTES.md, output/, analysis/.")
    return "\n".join(lines)


def get_page_text(
    page_id: str,
    root: Path,
    max_chars: int = 4000,
    client: ConfluenceClient | None = None,
) -> str:
    existing = staged_path(root, page_id)
    if existing:
        return format_staged_hit(existing, root)
    meta = load_page(page_id, client=client)
    return format_get(meta, max_chars)


def cmd_diagnose() -> str:
    client = make_client(SEARCH_TIMEOUT)
    user = client.get_current_user()
    name = user.get("displayName") or user.get("username") or user.get("userKey") or "?"
    lines = [
        f"{TOOL} {VERSION}",
        f"base: {client.base_url}",
        f"user: {name}",
        f"ssl_verify: {client.verify_ssl}",
        f"allowlist: {', '.join(allowed_spaces())}",
    ]
    missing = []
    for space in allowed_spaces():
        try:
            info = client.get_space(space)
            lines.append(f"espace {space}: {info.get('name') or 'ok'}")
        except Exception as exc:
            missing.append(f"{space}: {exc}")
            lines.append(f"espace {space}: INTROUVABLE ({exc})")
    if missing:
        raise WikiError(5, "\n".join(lines))
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="wiki.py", description=__doc__)
    ap.add_argument("--version", action="version", version=f"{TOOL} {VERSION}")
    sub = ap.add_subparsers(dest="command", required=True)

    sub.add_parser("diagnose", help="auth + allowlist d'espaces")

    p_search = sub.add_parser("search", help="CQL borne, hits sans corps")
    p_search.add_argument("--query", required=True)
    p_search.add_argument("--space", default="")
    p_search.add_argument("--limit", default=str(DEFAULT_HITS))

    p_get = sub.add_parser("get", help="corps tronque + URL + PJ")
    p_get.add_argument("--page-id", required=True)
    p_get.add_argument("--max-chars", default="4000")
    p_get.add_argument("--root", default=".")

    p_stage = sub.add_parser("stage", help="ecrit extracts/wiki/<espace>/")
    p_stage.add_argument("--page-id", required=True)
    p_stage.add_argument("--root", default=".")
    p_stage.add_argument("--force", action="store_true")

    p_unstage = sub.add_parser("unstage", help="retire extracts/wiki/")
    p_unstage.add_argument("--page-id", required=True)
    p_unstage.add_argument("--root", default=".")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    try:
        if args.command == "diagnose":
            print(cmd_diagnose())
            return 0
        if args.command == "search":
            try:
                limit = int(args.limit)
            except ValueError:
                limit = DEFAULT_HITS
            hits, failed = search_pages(args.query, space=args.space, limit=limit)
            print(format_search(hits, failed))
            return 0
        if args.command == "get":
            try:
                max_chars = int(args.max_chars)
            except ValueError:
                max_chars = 4000
            root = Path(args.root).expanduser().resolve()
            print(get_page_text(args.page_id, root, max_chars=max_chars))
            return 0
        if args.command == "stage":
            root = Path(args.root).expanduser().resolve()
            path, created = stage_page(args.page_id, root, force=args.force)
            print(format_stage(path, created, root=root))
            return 0
        if args.command == "unstage":
            root = Path(args.root).expanduser().resolve()
            print(unstage_page(root, args.page_id))
            return 0
        ap.error("commande inconnue")
        return 2
    except WikiError as exc:
        print(exc.message, file=sys.stderr)
        return exc.code
    except ModuleNotFoundError as exc:
        print(f"dependance absente : {exc}. pip install -r requirements.txt", file=sys.stderr)
        return 4
    except Exception as exc:
        print(f"echec wiki : {exc}", file=sys.stderr)
        return 5


if __name__ == "__main__":
    sys.exit(main())
