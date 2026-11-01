"""Legende unique des methodes d'extraction et regle « a confirmer »."""
from __future__ import annotations

import sys

from conftest import HOME

sys.path.insert(0, str(HOME / "scripts"))

import cite_methods as cm  # noqa: E402
from check_citations import split_pages  # noqa: E402


def test_anchor_keeps_hyphenated_office_methods():
    text = (
        "<!-- page:1 method:python-docx -->\nA 1,5 mm\n"
        "<!-- page:2 method:python-pptx -->\nB\n"
        "<!-- page:3 method:vlm vlm_disputed:1.2,1.3 -->\nC\n"
    )
    pages = split_pages(text)
    assert pages[1]["method"] == "python-docx"
    assert pages[2]["method"] == "python-pptx"
    assert pages[3]["method"] == "vlm"
    assert pages[3]["disputed"] == "1.2,1.3"


def test_write_office_anchor_keeps_hyphenated_method():
    sys.path.insert(0, str(HOME / "scripts"))
    import write_office  # noqa: WPS433

    match = write_office.ANCHOR_RE.search("<!-- page:4 method:python-docx -->")
    assert match is not None and match.group(2) == "python-docx"


def test_shared_rule_a_confirmer():
    for method in ("vlm", "ocr", "none"):
        assert cm.needs_confirmation(method, "")
        assert cm.status_of(method) == cm.STATUS_CHECK
    for method in ("native", "layout", "python-docx", "python-pptx", "calamine", "csv", "text"):
        assert not cm.needs_confirmation(method, "")
        assert cm.status_of(method) == cm.STATUS_RELIABLE
    assert cm.needs_confirmation("vlm", "1.2")
    assert cm.needs_confirmation("native", "1.2")


def test_method_display_and_tooltip():
    assert cm.method_display("vlm", "1.2") == "vlm contesté"
    assert cm.method_display("native", "") == "native"
    assert cm.method_display("", "") == "—"
    assert cm.a_confirmer_text("vlm") == "à confirmer (vlm)"
    assert cm.a_confirmer_text("vlm", "3") == "à confirmer (vlm contesté)"
    assert cm.a_confirmer_text("none") == "à confirmer (none)"
    assert cm.a_confirmer_text("native") == ""


def test_legend_texts_are_the_validated_ones():
    legend = dict(cm.LEGEND)
    assert legend["native"] == "texte lu directement dans le PDF, fiable"
    assert legend["layout"].startswith("texte reconstruit par analyse de mise en page, fiable")
    assert "modèle de vision, à confirmer" in legend["vlm"]
    assert "à vérifier impérativement" in legend["vlm contesté"]
    assert legend["none"].startswith("aucun texte extrait")
    assert "fichier Office ou texte, fiable" in legend["python-docx, python-pptx, calamine, csv, text"]


def test_legend_entries_only_used_in_stable_order():
    used = [("vlm", "1"), ("native", ""), ("python-docx", ""), ("native", ""), ("calamine", "")]
    keys = [e["key"] for e in cm.legend_entries(used)]
    assert keys == ["native", "vlm contesté", "python-docx, python-pptx, calamine, csv, text"]
    assert len(cm.legend_entries(None)) == len(cm.LEGEND)


def test_unknown_method_is_listed_not_invented():
    keys = [e["key"] for e in cm.legend_entries([("bidule", "")])]
    assert keys == ["bidule"]
    assert "non documentée" in cm.legend_entries([("bidule", "")])[0]["text"]


BLOCK = (
    "<!-- agent-lab:sources debut sha:0123456789ab -->\n"
    "| 1 | x | 2 | native | fiable |\n"
    "<!-- agent-lab:sources fin -->\n"
)


def test_block_spans_and_strip():
    text = "Corps\n\n" + BLOCK + "Suite\n"
    assert cm.sources_block_line_numbers(text) == {3, 4, 5}
    assert cm.strip_sources_block(text) == "Corps\n\nSuite\n"
    crlf = text.replace("\n", "\r\n")
    assert cm.strip_sources_block(crlf) == "Corps\r\n\r\nSuite\r\n"


def test_broken_block_excludes_nothing():
    text = "Corps\n" + BLOCK.replace("<!-- agent-lab:sources fin -->\n", "")
    spans, broken = cm.sources_block_spans(text.splitlines())
    assert spans == [] and broken
    assert cm.sources_block_line_numbers(text) == set()
    assert cm.strip_sources_block(text) == text


def test_block_markers_inside_prose_are_not_markers():
    text = "Le marqueur <!-- agent-lab:sources debut --> en ligne\n"
    assert cm.sources_block_line_numbers(text) == set()
