"""Crossref cherche dans le titre, OpenAlex dans les six dernières années.

arXiv part en HTTPS, un mot par ``all:``, avec un agent que le filtre laisse passer.
HAL : une date déjà en chaîne ne passe pas par isoformat.
"""

from __future__ import annotations

import importlib.util
from datetime import date, datetime
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent


def _load():
    path = HOME / "scripts" / "papers_query.py"
    spec = importlib.util.spec_from_file_location("papers_query", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_crossref_query_becomes_title_search():
    mod = _load()
    out = mod.rewrite_crossref_params(
        {"query": "graphene superconductivity", "rows": 8, "sort": "relevance"}
    )
    assert "query" not in out
    assert out["query.title"] == "graphene superconductivity"
    assert out["rows"] == 8
    assert out["sort"] == "relevance"
    assert "filter" not in out


def test_crossref_keeps_an_explicit_field_query():
    mod = _load()
    out = mod.rewrite_crossref_params({"query.author": "Irwin", "rows": 3})
    assert out["query.author"] == "Irwin"
    assert "query.title" not in out
    assert "filter" not in out


def test_crossref_keeps_a_filter_the_caller_set():
    mod = _load()
    out = mod.rewrite_crossref_params(
        {"query": "LIGO", "filter": "type:report", "rows": 3}
    )
    assert out["query.title"] == "LIGO"
    assert out["filter"] == "type:report"


def test_crossref_doi_lookup_is_not_a_title_search():
    mod = _load()
    out = mod.rewrite_crossref_params({"mailto": "lab@example.org"})
    assert out == {"mailto": "lab@example.org"}


def test_openalex_window_and_sigil_are_not_tied_to_one_subject():
    mod = _load()
    graphene = mod.rewrite_openalex_params(
        {"search": "graphene superconductivity", "per_page": 8},
        today=date(2026, 11, 7),
    )
    assert graphene["search"] == "graphene superconductivity"
    assert graphene["filter"] == "from_publication_date:2020-01-01"
    assert graphene["sort"] == "relevance_score:desc"

    dna = mod.rewrite_openalex_params(
        {"search": "DNA methylation", "per_page": 5}, today=date(2026, 11, 7)
    )
    assert dna["search"] == '"DNA" methylation'

    shouted = mod.quote_focus_terms("ENERGY RESOLUTION CALORIMETER")
    assert shouted == "ENERGY RESOLUTION CALORIMETER"
    assert mod.quote_focus_terms("LIGO neutron star") == '"LIGO" neutron star'
    assert mod.quote_focus_terms("COVID-19 vaccine") == '"COVID-19" vaccine'
    assert mod.is_sigil("AND") is False


def test_arxiv_uses_https_and_a_browser_agent():
    mod = _load()

    class _Session:
        headers: dict[str, str] = {}

    class _Searcher:
        BASE_URL = "http://export.arxiv.org/api/query"
        session = _Session()

    searcher = _Searcher()
    mod.configure_arxiv(searcher)
    assert searcher.BASE_URL == "https://export.arxiv.org/api/query"
    agent = searcher.session.headers["User-Agent"]
    assert agent.startswith("Mozilla/5.0")
    assert "Chrome/" in agent
    assert "Safari/" in agent
    assert "agent-lab-biblio/" in agent


def test_openalex_does_not_override_an_existing_date_filter():
    mod = _load()
    out = mod.rewrite_openalex_params(
        {"filter": "from_publication_date:2010-01-01"}, today=date(2026, 11, 7)
    )
    assert out["filter"] == "from_publication_date:2010-01-01"
    assert "sort" not in out


def test_arxiv_repeats_all_on_each_word():
    mod = _load()
    out = mod.rewrite_arxiv_params(
        {"search_query": "all:graphene superconductivity", "max_results": 8}
    )
    assert out["search_query"] == "all:graphene AND all:superconductivity"
    assert out["max_results"] == 8
    phrase = mod.rewrite_arxiv_params(
        {"search_query": "all:energy resolution of a calorimeter"}
    )
    assert (
        phrase["search_query"]
        == "all:energy AND all:resolution AND all:of AND all:a AND all:calorimeter"
    )


def test_arxiv_leaves_a_single_word_and_an_explicit_query():
    mod = _load()
    single = mod.rewrite_arxiv_params({"search_query": "all:electron"})
    assert single["search_query"] == "all:electron"
    explicit = mod.rewrite_arxiv_params({"search_query": "all:ti:TES AND au:Irwin"})
    assert explicit["search_query"] == "ti:TES AND au:Irwin"


def _notice(**overrides: object) -> object:
    class _Paper:
        paper_id = "hal:1"
        title = "Multiplexage"
        authors: object = ["Martin"]
        abstract = ""
        doi = ""
        published_date: object = None
        pdf_url = ""
        url = "https://hal.archives-ouvertes.fr/hal-1"
        source = "hal"
        updated_date: object = None
        categories: object = []
        keywords: object = []
        citations = 0
        references: object = []
        extra: object = {}

    paper = _Paper()
    for key, value in overrides.items():
        setattr(paper, key, value)
    return paper


def test_hal_string_date_is_copied_and_authors_stay_whole():
    mod = _load()
    out = mod.paper_dict(
        _notice(
            published_date="2019",
            updated_date="2019-04-02",
            authors="Martin, Durand",
        )
    )
    assert out["published_date"] == "2019"
    assert out["updated_date"] == "2019-04-02"
    assert out["authors"] == "Martin, Durand"
    assert out["source"] == "hal"


def test_datetime_date_still_uses_isoformat_and_author_list_is_joined():
    mod = _load()
    when = datetime(2020, 3, 4, 12, 0, 0)
    out = mod.paper_dict(_notice(published_date=when, authors=["Martin", "Durand"]))
    assert out["published_date"] == "2020-03-04T12:00:00"
    assert out["updated_date"] == ""
    assert out["authors"] == "Martin; Durand"


def test_empty_result_with_an_http_error_is_raised():
    mod = _load()

    class _Response:
        status_code = 403

    class _Session:
        def get(self, url: str, params: dict | None = None, **kwargs: object) -> _Response:
            return _Response()

    class _Searcher:
        def __init__(self) -> None:
            self.session = _Session()

        def search(self, query: str, max_results: int = 10, **kwargs: object) -> list:
            self.session.get("https://example.test", params={})
            return []

    searcher = _Searcher()
    mod._wrap_get(searcher.session, None)
    mod._wrap_search(searcher)
    try:
        searcher.search("graphene superconductivity", max_results=4)
    except RuntimeError as exc:
        assert "catalogue HTTP 403" in str(exc)
    else:
        raise AssertionError("le 403 aurait dû remonter")
