"""HTML Confluence storage/view -> texte. Porte de confluence_bot.extract."""
from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup

from confluence_client import normalize_attachment


def extract_page_text(page: dict[str, Any]) -> str:
    body = page.get("body", {})
    storage = (body.get("storage") or {}).get("value")
    view = (body.get("view") or {}).get("value")
    html = storage or view or ""
    return extract_text_from_confluence_html(html)


def extract_text_from_confluence_html(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")

    for tag in soup(["script", "style"]):
        tag.decompose()

    for macro in soup.find_all(["ac:structured-macro", "structured-macro"]):
        plain_body = macro.find(["ac:plain-text-body", "plain-text-body"])
        rich_body = macro.find(["ac:rich-text-body", "rich-text-body"])
        if plain_body:
            macro.replace_with(plain_body.get_text("\n"))
        elif rich_body:
            macro.replace_with(rich_body.get_text("\n"))

    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines()]
    compact = "\n".join(line for line in lines if line)
    return re.sub(r"\n{3,}", "\n\n", compact).strip()


def page_last_modified(page: dict[str, Any]) -> str:
    when = (page.get("version") or {}).get("when") or ""
    if when:
        return str(when)
    history = page.get("history") or {}
    last = history.get("lastUpdated") or {}
    return str(last.get("when") or "")


def page_author(page: dict[str, Any]) -> str:
    by = (page.get("version") or {}).get("by") or {}
    name = by.get("displayName") or by.get("username") or ""
    if name:
        return str(name)
    history = page.get("history") or {}
    created = history.get("createdBy") or {}
    return str(created.get("displayName") or created.get("username") or "")


def page_labels(page: dict[str, Any]) -> list[str]:
    results = ((page.get("metadata") or {}).get("labels") or {}).get("results", [])
    return [str(item.get("name")) for item in results if item.get("name")]


def attachments_from_page(page: dict[str, Any]) -> list[dict[str, Any]]:
    extra = page.get("_attachments")
    if isinstance(extra, list) and extra:
        return extra
    children = ((page.get("children") or {}).get("attachment") or {}).get("results", [])
    return [normalize_attachment(item) for item in children if isinstance(item, dict)]
