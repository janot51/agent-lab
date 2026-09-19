"""CQLPlanner porte de confluence_bot, sans pipeline RAG."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "scripts"))

from confluence_cql import (  # noqa: E402
    CQLPlanner,
    CQLQuery,
    limit_queries_preserving_required,
    reciprocal_rank_fusion,
)
from wiki import WikiError, execute_cql_plan, parse_page_id, resolve_space  # noqa: E402


@pytest.fixture(autouse=True)
def allowlist_athena(monkeypatch):
    monkeypatch.setenv("CONFLUENCE_SPACES", "ATHENA-XIFU")


def test_compiles_subject_and_independent_facets():
    planner = CQLPlanner()
    payload = {
        "search_mode": "multifacet",
        "required_concepts": [{"name": "equipement", "terms": ["RAS"]}],
        "facets": [
            {"name": "evolutions", "terms": ["évolution", "modification", "correction"]},
            {"name": "causes", "terms": ["anomalie", "erreur", "design"]},
        ],
        "phrases": ["erreur de conception du RAS"],
        "semantic_queries": ["évolutions nécessaires du RAS"],
    }
    intent = planner.normalize(payload, "évolutions du RAS à cause d'anomalies")
    queries = planner.compile(intent, spaces=["DRE"])
    assert queries[0].name == "precision"
    assert 'space in ("DRE")' in queries[0].cql
    assert 'text ~ "RAS"' in queries[0].cql
    assert any(query.name == "facette:evolutions" for query in queries)
    assert any(query.name == "sujet" for query in queries)
    assert "erreur de conception du RAS" not in queries[0].cql


def test_fallback_preserves_acronym():
    intent = CQLPlanner().normalize({}, "trouve les corrections nécessaires sur le RAS")
    assert any("RAS" in concept.terms for concept in intent.required_concepts)


def test_broad_summary_does_not_invent_keywords():
    intent = CQLPlanner().normalize(
        {"search_mode": "broad", "semantic_queries": ["contenu général de l'espace"]},
        "résume les pages de cet espace",
    )
    queries = CQLPlanner().compile(intent, spaces=["DOC"])
    assert queries[0].name == "exploration"
    assert queries[0].cql == 'type = page AND space in ("DOC")'


def test_aliases_of_one_concept_are_joined_with_or():
    intent = CQLPlanner().normalize(
        {
            "search_mode": "lookup",
            "required_concepts": [{"name": "outil", "terms": ["GitLab", "Git Lab"]}],
        },
        "documentation GitLab",
    )
    cql = CQLPlanner().compile(intent, spaces=["DEV"])[0].cql
    assert 'title ~ "GitLab"' in cql
    assert " OR " in cql
    assert 'GitLab") AND title ~ "Git Lab' not in cql


def test_explicit_page_lookup_has_priority_over_procedural_words():
    intent = CQLPlanner().normalize(
        {"search_mode": "procedural", "phrases": ["Guide de Configuration GitLab"]},
        "retrouve la page intitulée Guide de Configuration GitLab",
    )
    assert intent.search_mode == "lookup"


def test_catalog_validates_space_label_and_ancestor():
    catalog = {
        "spaces": [{"key": "DEV", "name": "Développement"}],
        "labels": ["architecture"],
        "titles": [{"page_id": "123", "title": "Architecture", "space_key": "DEV"}],
    }
    intent = CQLPlanner().normalize(
        {
            "search_mode": "lookup",
            "spaces": ["dev", "INVENTE"],
            "labels": ["architecture", "invente"],
            "ancestor_ids": ["123", "999"],
            "phrases": ["Architecture"],
        },
        "retrouve la page Architecture",
        catalog=catalog,
    )
    cql = CQLPlanner().compile(intent, spaces=None)[0].cql
    assert intent.spaces == ["DEV"]
    assert intent.labels == ["architecture"]
    assert intent.ancestor_ids == ["123"]
    assert 'space in ("DEV")' in cql


def test_title_results_receive_more_rrf_weight():
    fused = reciprocal_rank_fusion(
        [[{"id": "text"}], [{"id": "title"}]],
        id_key="id",
        weights=[1.0, 2.0],
    )
    assert fused[0]["id"] == "title"


def test_required_queries_survive_query_limit():
    queries = [
        CQLQuery(f"optional-{index}", f"optional-{index}") for index in range(5)
    ] + [
        CQLQuery(f"required-{index}", f"required-{index}", required=True)
        for index in range(4)
    ]
    limited = limit_queries_preserving_required(queries, max_queries=6)
    assert len(limited) == 6
    assert all(any(query.name == f"required-{index}" for query in limited) for index in range(4))


def test_comparison_runs_each_subject_separately():
    intent = CQLPlanner().normalize(
        {
            "search_mode": "comparison",
            "required_concepts": [
                {"name": "gitlab", "terms": ["GitLab"]},
                {"name": "github", "terms": ["GitHub"]},
            ],
            "facets": [{"name": "ci", "terms": ["CI/CD", "pipeline"]}],
        },
        "compare GitLab et GitHub pour la CI",
    )
    queries = CQLPlanner().compile(intent, spaces=["DEV"])
    gitlab = next(query for query in queries if query.name == "comparaison:gitlab")
    github = next(query for query in queries if query.name == "comparaison:github")
    assert 'text ~ "GitLab"' in gitlab.cql
    assert 'text ~ "GitHub"' not in gitlab.cql
    assert 'text ~ "GitHub"' in github.cql
    assert gitlab.required and github.required


def test_comparison_cue_overrides_wrong_mode():
    intent = CQLPlanner().normalize(
        {
            "search_mode": "multifacet",
            "required_concepts": [
                {"name": "ras", "terms": ["RAS"]},
                {"name": "wfee", "terms": ["WFEE"]},
            ],
        },
        "compare le RAS et le WFEE",
    )
    assert intent.search_mode == "comparison"


def test_rrf_rewards_results_seen_by_multiple_queries():
    fused = reciprocal_rank_fusion(
        [[{"id": "a"}, {"id": "b"}], [{"id": "b"}, {"id": "c"}]],
        id_key="id",
    )
    assert fused[0]["id"] == "b"
    assert fused[0]["matched_queries"] == 2


def test_execute_cql_plan_stops_when_enough():
    class FakeConfluence:
        def __init__(self) -> None:
            self.calls: list[str] = []

        def search_all(self, cql: str, limit: int, max_results: int):
            self.calls.append(cql)
            if cql == "strict":
                return []
            if cql == "balanced":
                return [{"id": str(index)} for index in range(5)]
            return [{"id": "broad"}]

    client = FakeConfluence()
    queries = [
        CQLQuery("precision", "strict", stage=1),
        CQLQuery("facette", "balanced", stage=2),
        CQLQuery("sujet", "broad", stage=3),
    ]
    _, successful, failed = execute_cql_plan(client, queries, limit=5)
    assert [query.name for query in successful] == ["precision", "facette"]
    assert client.calls == ["strict", "balanced"]
    assert failed == []


def test_parse_page_id_from_url_and_bare():
    assert parse_page_id("4242") == "4242"
    assert parse_page_id(
        "https://confluence.cnes.fr/pages/viewpage.action?pageId=12345"
    ) == "12345"


def test_resolve_space_rejects_outside_allowlist(monkeypatch):
    monkeypatch.setenv("CONFLUENCE_SPACES", "ATHENA-XIFU")
    assert resolve_space("") == "ATHENA-XIFU"
    assert resolve_space("athena-xifu") == "ATHENA-XIFU"
    try:
        resolve_space("RH")
        assert False, "devait refuser RH"
    except WikiError as exc:
        assert exc.code == 5
