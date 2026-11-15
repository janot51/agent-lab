"""Staging wiki : journal, idempotence, pas d'orphelins case_lint. Hors reseau."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "scripts"))

from wiki import (  # noqa: E402
    WikiError,
    format_get,
    format_search,
    load_page,
    parse_page_id,
    search_pages,
    stage_page,
    get_page_text,
    unstage_page,
)


@pytest.fixture(autouse=True)
def allowlist_athena(monkeypatch):
    monkeypatch.setenv("CONFLUENCE_SPACES", "ATHENA-XIFU")
    monkeypatch.delenv("CONFLUENCE_USER", raising=False)
    monkeypatch.delenv("CONFLUENCE_TOKEN", raising=False)


def fake_page(page_id: str = "42", space: str = "ATHENA-XIFU", html: str = "<p>Helium 4 K</p>"):
    return {
        "id": page_id,
        "title": "Procedure cryo",
        "space": {"key": space, "name": "Athena X-IFU"},
        "version": {
            "number": 3,
            "when": "2026-01-15T10:00:00.000Z",
            "by": {"displayName": "Ada"},
        },
        "body": {"storage": {"value": html}},
        "_links": {"webui": f"/pages/viewpage.action?pageId={page_id}"},
        "metadata": {"labels": {"results": [{"name": "xifu"}]}},
        "children": {
            "attachment": {
                "results": [
                    {
                        "title": "schema.pdf",
                        "extensions": {"mediaType": "application/pdf", "fileSize": 2048},
                    }
                ]
            }
        },
    }


class FakeClient:
    base_url = "https://confluence.cnes.fr"

    def __init__(self, page=None, pages=None):
        self.page = page or fake_page()
        self.pages = pages or [self.page]
        self.calls: list[str] = []
        self.page_reads = 0

    def search_all(self, cql, limit=8, max_results=8, expand=""):
        self.calls.append(cql)
        return list(self.pages)

    def get_page(self, page_id, expand=""):
        self.page_reads += 1
        if str(self.page["id"]) != str(page_id):
            raise WikiError(5, "introuvable")
        return dict(self.page)

    def list_attachments(self, page_id, limit=50):
        return []

    def page_web_url(self, page):
        return self.base_url + page.get("_links", {}).get("webui", "")


def test_search_format_has_url_and_attachments_no_body():
    client = FakeClient()
    hits, failed = search_pages("procedure cryo", space="ATHENA-XIFU", client=client)
    assert failed == []
    text = format_search(hits, failed)
    assert "[Procedure cryo](https://confluence.cnes.fr/pages/viewpage.action?pageId=42)" in text
    assert "schema.pdf" in text
    assert "Helium 4 K" not in text
    assert "PAS une preuve" in text
    assert "TELLE QUELLE" in text
    assert "en repondant dans le chat" in text
    assert "tool question" not in text
    assert "wiki_get ni wiki_stage" in text


def test_search_honors_requested_limit():
    pages = [fake_page(page_id=str(i)) for i in range(20)]
    client = FakeClient(page=pages[0], pages=pages)
    hits, failed = search_pages(
        "procedure cryo", space="ATHENA-XIFU", limit=20, client=client
    )
    assert failed == []
    assert len(hits) == 20


def test_get_truncates_and_keeps_header():
    client = FakeClient(page=fake_page(html="<p>" + ("abcde " * 200) + "</p>"))
    meta = load_page("42", client=client)
    text = format_get(meta, max_chars=80)
    assert "produced_by: agent-lab/wiki.py" in text
    assert "tronque" in text
    assert "schema.pdf" in text


def test_stage_writes_markdown_and_index(tmp_path: Path):
    client = FakeClient()
    path, created = stage_page("42", tmp_path, client=client)
    assert created
    text = path.read_text(encoding="utf-8")
    assert "produced_by: agent-lab/wiki.py" in text
    assert "layer: wiki" in text
    assert "Helium 4 K" in text
    index = json.loads((tmp_path / "extracts" / "wiki" / "_index.json").read_text(encoding="utf-8"))
    assert index["pages"][0]["page_id"] == "42"
    assert index["pages"][0]["url"].endswith("pageId=42")
    again, created_again = stage_page("42", tmp_path, client=client)
    assert created_again is False
    assert again == path
    assert client.page_reads == 1
    text = get_page_text("42", tmp_path, client=client)
    assert client.page_reads == 1
    assert "Deja ancree" in text
    assert "Ne rappelle pas" in text


def test_stage_rejects_page_outside_allowlist(tmp_path: Path):
    client = FakeClient(page=fake_page(space="RH"))
    with pytest.raises(WikiError) as exc:
        stage_page("42", tmp_path, client=client)
    assert exc.value.code == 5


def test_case_lint_does_not_treat_wiki_as_orphan(tmp_path: Path):
    client = FakeClient()
    stage_page("42", tmp_path, client=client)
    (tmp_path / "sources").mkdir()
    (tmp_path / "AGENTS.md").write_text("x", encoding="utf-8")
    (tmp_path / "NOTES.md").write_text("x", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(HOME / "scripts" / "case_lint.py"), "--root", "."],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
    )
    assert result.returncode == 0
    assert "ORPHELINS" not in (result.stdout or "")


def test_parse_page_id_rejects_garbage():
    with pytest.raises(WikiError):
        parse_page_id("https://confluence.cnes.fr/display/ATHENA-XIFU/Home")


def test_unstage_removes_the_page_without_calling_confluence(tmp_path: Path):
    client = FakeClient()
    path, created = stage_page("42", tmp_path, client=client)
    assert created
    rel = path.relative_to(tmp_path).as_posix()
    notes = tmp_path / "NOTES.md"
    notes.write_text(f"memoire {rel}\n", encoding="utf-8")
    before = notes.read_text(encoding="utf-8")
    text = unstage_page(tmp_path, "42")
    assert client.page_reads == 1
    assert text.startswith(f"Desancree : {rel}")
    assert "Citations restantes : NOTES.md" in text
    assert notes.read_text(encoding="utf-8") == before
    assert not path.exists()
    index = json.loads((tmp_path / "extracts" / "wiki" / "_index.json").read_text(encoding="utf-8"))
    assert index["pages"] == []
    with pytest.raises(WikiError) as exc:
        unstage_page(tmp_path, "42")
    assert exc.value.code == 5


def test_unstage_refuses_a_path_outside_extracts_wiki(tmp_path: Path):
    client = FakeClient()
    stage_page("42", tmp_path, client=client)
    secret = tmp_path.parent / "secret.md"
    secret.write_text("keep", encoding="utf-8")
    index_path = tmp_path / "extracts" / "wiki" / "_index.json"
    data = json.loads(index_path.read_text(encoding="utf-8"))
    data["pages"][0]["path"] = "../secret.md"
    index_path.write_text(json.dumps(data), encoding="utf-8")
    anchored = next((tmp_path / "extracts" / "wiki").rglob("*.md"))
    with pytest.raises(WikiError) as exc:
        unstage_page(tmp_path, "42")
    assert exc.value.code == 5
    assert secret.read_text(encoding="utf-8") == "keep"
    assert anchored.is_file()
    still = json.loads(index_path.read_text(encoding="utf-8"))
    assert still["pages"][0]["page_id"] == "42"
