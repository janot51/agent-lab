"""attach_file + url + linked crée un enfant Lien Web, sans fetch."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent


def _load():
    path = HOME / "scripts" / "zotero_linked_url.py"
    spec = importlib.util.spec_from_file_location("zotero_linked_url", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_parse_http_url_keeps_https_and_rejects_the_rest():
    mod = _load()
    assert mod.parse_http_url("https://koddex.io/industries/space") == (
        "https://koddex.io/industries/space"
    )
    assert mod.parse_http_url(" http://example.org/a ") == "http://example.org/a"
    assert mod.parse_http_url("file:///tmp/x") is None
    assert mod.parse_http_url("ftp://example.org/a") is None
    assert mod.parse_http_url("https://") is None
    assert mod.parse_http_url("") is None


def test_display_title_and_content_type():
    mod = _load()
    url = "https://koddex.io/industries/space"
    assert mod.display_title(url, None) == "space"
    assert mod.display_title(url, "Plateforme space.md") == "Plateforme space.md"
    assert mod.display_title("https://koddex.io/", None) == "koddex.io"
    assert mod.content_type_for(url) == "text/html"
    assert mod.content_type_for("https://ex.org/a.PDF?x=1") == "application/pdf"


def test_existing_linked_url_matches_live_child_only():
    mod = _load()
    kids = [
        {"data": {"linkMode": "linked_url", "url": "https://a.example/", "deleted": True}},
        {"data": {"linkMode": "linked_file", "url": "https://b.example/"}},
        {
            "key": "CHILD1",
            "data": {"linkMode": "linked_url", "url": "https://b.example/", "title": "B"},
        },
    ]
    found = mod.existing_linked_url(kids, "https://b.example/")
    assert found is not None and found["key"] == "CHILD1"
    assert mod.existing_linked_url(kids, "https://a.example/") is None


def test_wrap_sends_url_linked_to_lien_web_and_leaves_the_rest():
    mod = _load()
    calls: list[dict] = []

    def original(item_key, file_path=None, url=None, filename=None, *, link_mode="import", ctx):
        calls.append(
            {
                "item_key": item_key,
                "file_path": file_path,
                "url": url,
                "link_mode": link_mode,
            }
        )
        return "orig"

    def attach(*, item_key, url, filename, ctx):
        return f"lien:{item_key}:{url}:{filename}"

    wrapped = mod.wrap_attach_file(original, attach=attach)
    assert wrapped._lab_linked_url is True
    assert (
        wrapped(
            "XALJZIEC",
            url="https://koddex.io/industries/space",
            filename="Space",
            link_mode="linked",
            ctx=None,
        )
        == "lien:XALJZIEC:https://koddex.io/industries/space:Space"
    )
    assert calls == []
    assert (
        wrapped("KEY", file_path="/abs/a.pdf", link_mode="linked", ctx=None) == "orig"
    )
    assert calls[-1]["file_path"] == "/abs/a.pdf"
    assert (
        wrapped(
            "KEY",
            url="https://ex.org/a.pdf",
            link_mode="import",
            ctx=None,
        )
        == "orig"
    )
    assert calls[-1]["link_mode"] == "import"


def test_create_linked_url_writes_template_without_download():
    mod = _load()

    class Helpers:
        def item_template_for(self, zot, item_type, link_mode):
            return {"itemType": item_type, "linkMode": link_mode, "title": "", "url": ""}

        def _paginate(self, method, key):
            return method(key)

    class Zot:
        def item(self, key):
            return {"data": {"itemType": "webpage"}}

        def children(self, key):
            return []

        def create_items(self, items):
            self.payload = items
            return {"success": {"0": "NEWKEY"}}

    zot = Zot()
    msg = mod._create_linked_url(
        zot,
        helpers=Helpers(),
        item_key="XALJZIEC",
        url="https://koddex.io/platform/ai",
        filename=None,
        ctx=None,
    )
    assert "NEWKEY" in msg
    assert "not downloaded" in msg
    payload = zot.payload[0]
    assert payload["linkMode"] == "linked_url"
    assert payload["parentItem"] == "XALJZIEC"
    assert payload["url"] == "https://koddex.io/platform/ai"
    assert payload["title"] == "ai"
    assert payload["contentType"] == "text/html"


def test_create_linked_url_is_idempotent_on_same_url():
    mod = _load()

    class Helpers:
        def _paginate(self, method, key):
            return method(key)

        def item_template_for(self, zot, item_type, link_mode):
            raise AssertionError("ne doit pas recréer")

    class Zot:
        def item(self, key):
            return {"data": {"itemType": "webpage"}}

        def children(self, key):
            return [
                {
                    "key": "OLD",
                    "data": {
                        "linkMode": "linked_url",
                        "url": "https://koddex.io/platform/ai",
                        "title": "ai",
                    },
                }
            ]

        def create_items(self, items):
            raise AssertionError("ne doit pas recréer")

    msg = mod._create_linked_url(
        Zot(),
        helpers=Helpers(),
        item_key="XALJZIEC",
        url="https://koddex.io/platform/ai",
        filename=None,
        ctx=None,
    )
    assert "OLD" in msg
    assert "not re-linked" in msg


def test_create_linked_url_refuses_attachment_parent():
    mod = _load()

    class Helpers:
        def _paginate(self, method, key):
            raise AssertionError("inutile")

    class Zot:
        def item(self, key):
            return {"data": {"itemType": "attachment", "parentItem": "PARENT"}}

    msg = mod._create_linked_url(
        Zot(),
        helpers=Helpers(),
        item_key="CHILD",
        url="https://example.org/",
        filename=None,
        ctx=None,
    )
    assert "parent item key 'PARENT'" in msg


def test_patch_description_replaces_the_file_path_ban():
    mod = _load()
    text = "x. " + mod._OLD_LINKED_SENTENCE + " y."
    out = mod.patch_attach_file_description(text)
    assert "file_path (not url)" not in out
    assert "Lien Web" in out
    assert "linked_url" in out


def test_install_wraps_the_registered_attach_file_tool():
    if sys.platform == "win32":
        zpy = HOME / ".venv-zotero" / "Scripts" / "python.exe"
    else:
        zpy = HOME / ".venv-zotero" / "bin" / "python"
    if not zpy.is_file():
        return
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        f"sys.path.insert(0, {str(HOME / 'scripts')!r})\n"
        "from zotero_linked_url import install\n"
        "install()\n"
        "from zotero_mcp._app import mcp\n"
        "tool = next(\n"
        "    t for t in mcp._local_provider._components.values()\n"
        "    if getattr(t, 'name', None) == 'zotero_attach_file'\n"
        ")\n"
        "assert getattr(tool.fn, '_lab_linked_url', False)\n"
        "assert 'Lien Web' in (tool.description or '')\n"
        "install()\n"
        "assert getattr(tool.fn, '_lab_linked_url', False)\n"
    )
    proc = subprocess.run(
        [str(zpy), "-c", code],
        cwd=HOME,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
