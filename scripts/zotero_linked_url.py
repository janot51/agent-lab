#!/usr/bin/env python3
"""Lien Web Zotero : ``attach_file`` + ``url`` + ``link_mode=linked``.

Le paquet ``zotero-mcp-server`` refuse cette combinaison
(``link_mode='linked' needs file_path, not url``) et, avec ``import``,
télécharge un PDF. Un enfant « Lien Web » (``linked_url``) n'a besoin
ni de chemin local ni de fetch. Le lanceur pose le correctif avant
``serve``, comme ``papers_query`` pour le catalogue papers.
"""

from __future__ import annotations

import functools
import os
from typing import Any, Callable
from urllib.parse import unquote, urlparse

_OLD_LINKED_SENTENCE = (
    "'linked' requires file_path (not url) and a writable library; "
    "filename then only sets the title."
)
_NEW_LINKED_SENTENCE = (
    "'linked' with file_path records the absolute path (Add Link to File). "
    "'linked' with an http(s) url creates a Lien Web (linked_url) child "
    "without downloading; filename then only sets the title."
)


def parse_http_url(url: str) -> str | None:
    """URL http(s) telle quelle, sinon None. Pas de fetch."""
    text = (url or "").strip()
    parsed = urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    return text


def display_title(url: str, filename: str | None) -> str:
    if filename and filename.strip():
        return os.path.basename(filename.strip())
    parsed = urlparse(url)
    seg = os.path.basename(unquote(parsed.path).rstrip("/"))
    return seg or parsed.netloc or url


def content_type_for(url: str) -> str:
    path = urlparse(url).path.lower()
    if path.endswith(".pdf"):
        return "application/pdf"
    return "text/html"


def existing_linked_url(children: list[Any], url: str) -> dict[str, Any] | None:
    for kid in children:
        data = kid.get("data", {}) or {}
        if data.get("deleted"):
            continue
        if data.get("linkMode") == "linked_url" and data.get("url") == url:
            return kid
    return None


def patch_attach_file_description(text: str) -> str:
    if not text:
        return _NEW_LINKED_SENTENCE
    if _OLD_LINKED_SENTENCE in text:
        return text.replace(_OLD_LINKED_SENTENCE, _NEW_LINKED_SENTENCE)
    if "linked_url" in text:
        return text
    return text + " " + _NEW_LINKED_SENTENCE


def wrap_attach_file(
    original: Callable[..., str],
    *,
    attach: Callable[..., str] | None = None,
) -> Callable[..., str]:
    """``url`` + ``linked`` → Lien Web. Le reste passe au paquet."""
    do_attach = attach or attach_linked_url

    @functools.wraps(original)
    def attach_file(
        item_key: str,
        file_path: str | None = None,
        url: str | None = None,
        filename: str | None = None,
        *,
        link_mode: str = "import",
        ctx: Any,
    ) -> str:
        if url and not file_path and link_mode == "linked":
            return do_attach(
                item_key=item_key, url=url, filename=filename, ctx=ctx
            )
        return original(
            item_key,
            file_path=file_path,
            url=url,
            filename=filename,
            link_mode=link_mode,
            ctx=ctx,
        )

    attach_file._lab_linked_url = True  # type: ignore[attr-defined]
    return attach_file


def attach_linked_url(
    *,
    item_key: str,
    url: str,
    filename: str | None,
    ctx: Any,
) -> str:
    """Crée un enfant ``linked_url``. N'interroge pas le réseau."""
    parsed = parse_http_url(url)
    if parsed is None:
        return "Error: url must be an http(s) URL."

    from zotero_mcp.client import zotero_api_lock
    from zotero_mcp.tools import _helpers

    try:
        with zotero_api_lock():
            _read_zot, write_zot = _helpers._get_write_client(ctx)
            return _create_linked_url(
                write_zot,
                helpers=_helpers,
                item_key=item_key,
                url=parsed,
                filename=filename,
                ctx=ctx,
            )
    except ValueError as exc:
        return str(exc)


def _create_linked_url(
    write_zot: Any,
    *,
    helpers: Any,
    item_key: str,
    url: str,
    filename: str | None,
    ctx: Any,
) -> str:
    try:
        item = write_zot.item(item_key)
    except Exception as exc:
        return f"Error: Item '{item_key}' not found ({exc})."
    data = item.get("data", {}) or {}
    item_type = data.get("itemType")
    if item_type in ("attachment", "note", "annotation"):
        parent = data.get("parentItem")
        hint = f" Use its parent item key '{parent}' instead." if parent else ""
        return (
            f"Error: '{item_key}' has itemType '{item_type}', not a "
            f"regular item — attachments must go on the parent item.{hint}"
        )

    try:
        kids = helpers._paginate(write_zot.children, item_key)
    except Exception:
        kids = []
    found = existing_linked_url(kids, url)
    if found is not None:
        found_data = found.get("data", {}) or {}
        key = found.get("key") or found_data.get("key")
        title = found_data.get("title") or display_title(url, filename)
        return (
            f"Linked URL already present on `{item_key}`: {title}"
            f" (key `{key}`) — not re-linked."
        )

    title = display_title(url, filename)
    try:
        template = helpers.item_template_for(write_zot, "attachment", "linked_url")
        template["url"] = url
        template["title"] = title
        template["contentType"] = content_type_for(url)
        template["parentItem"] = item_key
        result = write_zot.create_items([template])
    except Exception as exc:
        if ctx is not None and hasattr(ctx, "error"):
            ctx.error(f"Error linking URL: {exc}")
        return f"Error linking URL: {exc}"
    if not (isinstance(result, dict) and result.get("success")):
        return f"Error: failed to create linked URL attachment: {result}"
    key = next(iter(result["success"].values()))
    return (
        f"Linked URL attached to `{item_key}`: {title} (key `{key}`) — "
        f"not downloaded; url: {url}."
    )


def _attach_file_tool(mcp: Any) -> Any:
    for tool in mcp._local_provider._components.values():
        if getattr(tool, "name", None) == "zotero_attach_file":
            return tool
    raise RuntimeError("outil MCP absent : zotero_attach_file")


def install() -> None:
    """À appeler après l'enregistrement des tools, avant ``serve``."""
    from zotero_mcp.tools import write  # noqa: F401  — enregistre les tools
    from zotero_mcp._app import mcp

    tool = _attach_file_tool(mcp)
    if getattr(tool.fn, "_lab_linked_url", False):
        return
    tool.fn = wrap_attach_file(tool.fn)
    tool.description = patch_attach_file_description(tool.description or "")
