"""HTML storage Confluence -> texte, sans reseau."""
from __future__ import annotations

import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "scripts"))

from confluence_extract import (  # noqa: E402
    attachments_from_page,
    extract_text_from_confluence_html,
    page_author,
    page_last_modified,
)


MACRO = """
<p>Intro</p>
<ac:structured-macro ac:name="code">
  <ac:plain-text-body><![CDATA[print("ok")]]></ac:plain-text-body>
</ac:structured-macro>
<style>hide me</style>
<p>Fin</p>
"""


def test_extracts_plain_text_macro_and_drops_style():
    text = extract_text_from_confluence_html(MACRO)
    assert "print(\"ok\")" in text
    assert "Intro" in text and "Fin" in text
    assert "hide me" not in text


def test_page_metadata_helpers():
    page = {
        "version": {
            "when": "2026-01-15T10:00:00.000Z",
            "by": {"displayName": "Ada Lovelace"},
        },
        "children": {
            "attachment": {
                "results": [
                    {
                        "id": "9",
                        "title": "icd.pdf",
                        "extensions": {"mediaType": "application/pdf", "fileSize": 12},
                    }
                ]
            }
        },
    }
    assert page_last_modified(page).startswith("2026-01-15")
    assert page_author(page) == "Ada Lovelace"
    attachments = attachments_from_page(page)
    assert attachments[0]["title"] == "icd.pdf"
    assert attachments[0]["file_size"] == 12
