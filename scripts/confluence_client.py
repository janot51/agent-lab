"""Client REST Confluence Server / Data Center, lecture seule.

Porte de confluence_bot.confluence_client : Basic Auth username+token,
prefixe /rest/api/, pas d'ecriture. Ajout : metadonnees des pieces jointes.
"""
from __future__ import annotations

from typing import Any

import requests
from requests.auth import HTTPBasicAuth


DEFAULT_PAGE_EXPAND = (
    "body.storage,body.view,version,space,history,metadata.labels,"
    "children.attachment"
)
SEARCH_EXPAND = "version,space,history,metadata.labels,children.attachment"


class ConfluenceClient:
    def __init__(
        self,
        user: str,
        token: str,
        base_url: str,
        timeout: float = 30,
        verify_ssl: bool = False,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.verify_ssl = verify_ssl
        self.session = requests.Session()
        self.session.auth = HTTPBasicAuth(user, token)
        if not self.verify_ssl:
            requests.packages.urllib3.disable_warnings()  # type: ignore[attr-defined]

    def _request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        url = f"{self.base_url}/rest/api{path}"
        kwargs.setdefault("timeout", self.timeout)
        kwargs.setdefault("verify", self.verify_ssl)
        response = self.session.request(method, url, **kwargs)
        response.raise_for_status()
        return response

    def get_current_user(self) -> dict[str, Any]:
        return self._request("GET", "/user/current").json()

    def get_space(self, space_key: str) -> dict[str, Any]:
        return self._request("GET", f"/space/{space_key}").json()

    def get_page(self, page_id: str, expand: str = DEFAULT_PAGE_EXPAND) -> dict[str, Any]:
        return self._request("GET", f"/content/{page_id}", params={"expand": expand}).json()

    def search(
        self,
        cql: str,
        limit: int = 8,
        start: int = 0,
        expand: str = SEARCH_EXPAND,
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            "/content/search",
            params={"cql": cql, "limit": limit, "start": start, "expand": expand},
        ).json()

    def search_all(
        self,
        cql: str,
        limit: int = 8,
        max_results: int = 8,
        expand: str = SEARCH_EXPAND,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        start = 0
        while len(results) < max_results:
            batch_limit = min(limit, max_results - len(results))
            try:
                data = self.search(cql, limit=batch_limit, start=start, expand=expand)
            except requests.HTTPError:
                if expand != "version,space":
                    data = self.search(
                        cql,
                        limit=batch_limit,
                        start=start,
                        expand="version,space",
                    )
                else:
                    raise
            batch = data.get("results", [])
            if not batch:
                break
            results.extend(batch)
            if not data.get("_links", {}).get("next"):
                break
            start += len(batch)
        return results

    def list_attachments(self, page_id: str, limit: int = 50) -> list[dict[str, Any]]:
        data = self._request(
            "GET",
            f"/content/{page_id}/child/attachment",
            params={"limit": limit, "expand": "version"},
        ).json()
        return [normalize_attachment(item) for item in data.get("results", [])]

    def page_web_url(self, page: dict[str, Any]) -> str:
        webui = page.get("_links", {}).get("webui") or ""
        if webui.startswith("http"):
            return webui
        return f"{self.base_url}{webui}"


def cql_quote(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def normalize_attachment(item: dict[str, Any]) -> dict[str, Any]:
    extensions = item.get("extensions") or {}
    return {
        "id": str(item.get("id") or ""),
        "title": str(item.get("title") or ""),
        "media_type": str(extensions.get("mediaType") or ""),
        "file_size": extensions.get("fileSize"),
    }
