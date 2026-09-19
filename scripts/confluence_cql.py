"""Planification et compilation de recherches CQL multi-requetes.

Porte de confluence_bot.cql_planner. L'intention vient d'une heuristique
sur la question, jamais d'un second LLM, jamais de CQL invente par le modele.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from confluence_client import cql_quote


@dataclass
class SearchFacet:
    name: str
    terms: list[str]


@dataclass
class SearchIntent:
    search_mode: str
    required_concepts: list[SearchFacet]
    spaces: list[str] = field(default_factory=list)
    facets: list[SearchFacet] = field(default_factory=list)
    phrases: list[str] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    ancestor_ids: list[str] = field(default_factory=list)
    date_from: str | None = None
    date_to: str | None = None
    creator: str | None = None
    sort: str = "relevance"
    semantic_queries: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CQLQuery:
    name: str
    cql: str
    stage: int = 1
    required: bool = False
    weight: float = 1.0


class CQLPlanner:
    MAX_TERMS_PER_FACET = 8
    MAX_QUERIES = 9
    SEARCH_MODES = {"broad", "lookup", "procedural", "temporal", "comparison", "multifacet"}
    SORT_MODES = {"relevance", "recent", "oldest"}

    def normalize(
        self,
        payload: dict[str, Any],
        question: str,
        catalog: dict[str, Any] | None = None,
    ) -> SearchIntent:
        catalog = catalog or {}
        search_mode = str(payload.get("search_mode") or "multifacet").lower()
        if search_mode not in self.SEARCH_MODES:
            search_mode = "multifacet"

        required_concepts = normalize_facets(payload.get("required_concepts"), "sujet")
        if not required_concepts:
            legacy_subjects = unique_terms(coerce_terms(payload.get("subject_terms")))
            required_concepts = [
                SearchFacet(name=f"sujet_{index + 1}", terms=[term])
                for index, term in enumerate(legacy_subjects[:4])
            ]
        if not required_concepts:
            required_concepts = [
                SearchFacet(name=f"acronyme_{index + 1}", terms=[term])
                for index, term in enumerate(extract_acronyms(question)[:4])
            ]
        search_mode = infer_search_mode(question, search_mode, len(required_concepts))

        facets = normalize_facets(payload.get("facets"), "facette")

        if not facets and search_mode in {"multifacet", "temporal"}:
            excluded = [term for concept in required_concepts for term in concept.terms]
            fallback_terms = extract_query_terms(question, excluded=excluded)
            if fallback_terms:
                facets = [SearchFacet(name="concepts", terms=fallback_terms[: self.MAX_TERMS_PER_FACET])]

        phrases = unique_terms(coerce_terms(payload.get("phrases")))[:4]
        if search_mode == "lookup":
            phrases = unique_terms(phrases + match_catalog_titles(question, catalog.get("titles", [])))[:4]
        spaces = select_allowed(
            coerce_terms(payload.get("spaces")),
            [str(item.get("key", "")) for item in catalog.get("spaces", []) if isinstance(item, dict)],
        )[:4]
        labels = select_allowed(
            coerce_terms(payload.get("labels")),
            [str(item) for item in catalog.get("labels", [])],
        )[:4]
        ancestor_ids = select_allowed(
            coerce_terms(payload.get("ancestor_ids")),
            [
                str(item.get("page_id", ""))
                for item in catalog.get("titles", [])
                if isinstance(item, dict)
            ],
        )[:4]
        date_from = normalize_date(payload.get("date_from"))
        date_to = normalize_date(payload.get("date_to"))
        creator = normalize_identifier(payload.get("creator"))
        sort = str(payload.get("sort") or "relevance").lower()
        if sort not in self.SORT_MODES:
            sort = "relevance"
        semantic_queries = unique_terms(
            coerce_terms(payload.get("semantic_queries"))
            + coerce_terms(payload.get("semantic_query"))
            + [question]
        )[:5]
        return SearchIntent(
            search_mode=search_mode,
            required_concepts=required_concepts[:4],
            spaces=spaces,
            facets=facets[:4],
            phrases=phrases,
            labels=labels,
            ancestor_ids=ancestor_ids,
            date_from=date_from,
            date_to=date_to,
            creator=creator,
            sort=sort,
            semantic_queries=semantic_queries,
        )

    def compile(self, intent: SearchIntent, spaces: list[str] | None) -> list[CQLQuery]:
        base = ["type = page"]
        target_spaces = spaces if spaces is not None else intent.spaces
        if target_spaces:
            quoted = ", ".join(f'"{cql_quote(space)}"' for space in unique_terms(target_spaces))
            base.append(f"space in ({quoted})")
        if intent.date_from:
            base.append(f'lastModified >= "{intent.date_from}"')
        if intent.date_to:
            base.append(f'lastModified <= "{intent.date_to}"')
        if intent.labels:
            labels = " OR ".join(f'label = "{cql_quote(label)}"' for label in intent.labels)
            base.append(f"({labels})")
        if intent.ancestor_ids:
            ancestors = " OR ".join(f"ancestor = {page_id}" for page_id in intent.ancestor_ids)
            base.append(f"({ancestors})")
        if intent.creator:
            base.append(f'creator = "{cql_quote(intent.creator)}"')

        subject_clauses = [or_clause(concept.terms) for concept in intent.required_concepts]
        facet_clauses = [or_clause(facet.terms) for facet in intent.facets]
        base_cql = " AND ".join(base)

        if intent.search_mode == "broad":
            queries = [CQLQuery("exploration", with_sort(base_cql, intent.sort), required=True)]
        elif intent.search_mode == "lookup":
            queries = self._compile_lookup(intent, base, subject_clauses)
        elif intent.search_mode == "procedural":
            queries = self._compile_procedural(intent, base, subject_clauses, facet_clauses)
        elif intent.search_mode == "temporal":
            queries = self._compile_temporal(intent, base, subject_clauses, facet_clauses)
        elif intent.search_mode == "comparison":
            queries = self._compile_comparison(intent, base)
        else:
            queries = self._compile_multifacet(intent, base, subject_clauses, facet_clauses)

        if not queries:
            queries = [CQLQuery("espace", with_sort(base_cql, intent.sort), stage=3)]
        return limit_queries_preserving_required(queries, self.MAX_QUERIES)

    def _compile_lookup(
        self,
        intent: SearchIntent,
        base: list[str],
        subject_clauses: list[str],
    ) -> list[CQLQuery]:
        queries: list[CQLQuery] = []
        for phrase in intent.phrases[:2]:
            exact = " AND ".join(base + [f'title = "{cql_quote(phrase[:100])}"'])
            queries.append(
                CQLQuery(
                    f"titre_exact:{phrase[:20]}",
                    with_sort(exact, intent.sort),
                    stage=1,
                    weight=3.0,
                )
            )
        if intent.required_concepts:
            title_clauses = [field_or_clause("title", concept.terms) for concept in intent.required_concepts]
            queries.append(
                CQLQuery(
                    "titre_approche",
                    with_sort(" AND ".join(base + title_clauses), intent.sort),
                    stage=1,
                    weight=2.0,
                )
            )
        for phrase in intent.phrases[:2]:
            approximate = " AND ".join(base + [field_clause("title", phrase)])
            queries.append(
                CQLQuery(
                    f"titre_contient:{phrase[:20]}",
                    with_sort(approximate, intent.sort),
                    stage=2,
                    weight=1.5,
                )
            )
        if subject_clauses:
            queries.append(
                CQLQuery(
                    "contenu",
                    with_sort(" AND ".join(base + subject_clauses), intent.sort),
                    stage=3,
                    weight=0.8,
                )
            )
        return queries

    def _compile_procedural(
        self,
        intent: SearchIntent,
        base: list[str],
        subject_clauses: list[str],
        facet_clauses: list[str],
    ) -> list[CQLQuery]:
        queries = self._precision_and_facets(intent, base, subject_clauses, facet_clauses)
        document_genres = ["guide", "procédure", "procedure", "tutorial", "configuration", "installation"]
        genre_clause = field_or_clause("title", document_genres)
        queries.insert(
            1,
            CQLQuery(
                "guide_procedure",
                with_sort(" AND ".join(base + subject_clauses + [genre_clause]), intent.sort),
                stage=2,
                weight=1.5,
            ),
        )
        return queries

    def _compile_temporal(
        self,
        intent: SearchIntent,
        base: list[str],
        subject_clauses: list[str],
        facet_clauses: list[str],
    ) -> list[CQLQuery]:
        sort = intent.sort if intent.sort != "relevance" else "recent"
        queries: list[CQLQuery] = []
        if subject_clauses or facet_clauses:
            queries.append(
                CQLQuery(
                    "periode_precision",
                    with_sort(" AND ".join(base + subject_clauses + facet_clauses), sort),
                    stage=1,
                )
            )
        if subject_clauses:
            queries.append(
                CQLQuery("periode_sujet", with_sort(" AND ".join(base + subject_clauses), sort), stage=2)
            )
        queries.append(CQLQuery("periode_large", with_sort(" AND ".join(base), sort), stage=3))
        return queries

    def _compile_comparison(self, intent: SearchIntent, base: list[str]) -> list[CQLQuery]:
        queries: list[CQLQuery] = []
        all_subjects = [or_clause(concept.terms) for concept in intent.required_concepts]
        facet_clauses = [or_clause(facet.terms) for facet in intent.facets]
        if len(all_subjects) > 1:
            queries.append(
                CQLQuery(
                    "comparaison_commune",
                    with_sort(" AND ".join(base + all_subjects + facet_clauses), intent.sort),
                    stage=1,
                )
            )
        for concept, subject_clause in zip(intent.required_concepts, all_subjects):
            detailed = " AND ".join(base + [subject_clause] + facet_clauses)
            queries.append(
                CQLQuery(
                    f"comparaison:{concept.name}",
                    with_sort(detailed, intent.sort),
                    stage=1,
                    required=True,
                )
            )
            relaxed = " AND ".join(base + [subject_clause])
            queries.append(
                CQLQuery(
                    f"comparaison_rappel:{concept.name}",
                    with_sort(relaxed, intent.sort),
                    stage=3,
                    required=True,
                )
            )
        return queries

    def _compile_multifacet(
        self,
        intent: SearchIntent,
        base: list[str],
        subject_clauses: list[str],
        facet_clauses: list[str],
    ) -> list[CQLQuery]:
        return self._precision_and_facets(intent, base, subject_clauses, facet_clauses)

    def _precision_and_facets(
        self,
        intent: SearchIntent,
        base: list[str],
        subject_clauses: list[str],
        facet_clauses: list[str],
    ) -> list[CQLQuery]:
        queries: list[CQLQuery] = []
        if subject_clauses or facet_clauses:
            precision = " AND ".join(base + subject_clauses + facet_clauses)
            queries.append(CQLQuery("precision", with_sort(precision, intent.sort), stage=1))
        if intent.required_concepts:
            title_clauses = [
                field_or_clause("title", concept.terms)
                for concept in intent.required_concepts
            ]
            title_query = " AND ".join(base + title_clauses)
            queries.append(
                CQLQuery(
                    "titre_sujet",
                    with_sort(title_query, intent.sort),
                    stage=2,
                    weight=1.7,
                )
            )
        for facet, facet_clause in zip(intent.facets, facet_clauses):
            cql = " AND ".join(base + subject_clauses + [facet_clause])
            queries.append(
                CQLQuery(f"facette:{facet.name}", with_sort(cql, intent.sort), stage=2)
            )
        if subject_clauses:
            subject = " AND ".join(base + subject_clauses)
            queries.append(CQLQuery("sujet", with_sort(subject, intent.sort), stage=3))
        for phrase in intent.phrases[:2]:
            expression = " AND ".join(base + [term_clause(phrase)])
            queries.append(
                CQLQuery(f"expression:{phrase[:24]}", with_sort(expression, intent.sort), stage=2)
            )
        return queries


def term_clause(term: str) -> str:
    quoted = cql_quote(term.strip()[:100])
    return f'(text ~ "{quoted}" OR title ~ "{quoted}")'


def field_clause(field: str, term: str) -> str:
    quoted = cql_quote(term.strip()[:100])
    return f'{field} ~ "{quoted}"'


def field_or_clause(field: str, terms: list[str]) -> str:
    return "(" + " OR ".join(field_clause(field, term) for term in unique_terms(terms)) + ")"


def or_clause(terms: list[str]) -> str:
    return "(" + " OR ".join(term_clause(term) for term in unique_terms(terms)) + ")"


def with_sort(cql: str, sort: str) -> str:
    if sort == "recent":
        return f"{cql} ORDER BY lastModified DESC"
    if sort == "oldest":
        return f"{cql} ORDER BY lastModified ASC"
    return cql


def reciprocal_rank_fusion(
    ranked_lists: list[list[dict[str, Any]]],
    id_key: str,
    damping: int = 60,
    weights: list[float] | None = None,
) -> list[dict[str, Any]]:
    fused: dict[str, dict[str, Any]] = {}
    for list_index, ranked in enumerate(ranked_lists):
        weight = weights[list_index] if weights and list_index < len(weights) else 1.0
        for rank, item in enumerate(ranked, start=1):
            item_id = str(item[id_key])
            if item_id not in fused:
                fused[item_id] = {**item, "rrf_score": 0.0, "matched_queries": 0}
            fused[item_id]["rrf_score"] += weight / (damping + rank)
            fused[item_id]["matched_queries"] += 1
    return sorted(
        fused.values(),
        key=lambda item: (item["rrf_score"], item["matched_queries"]),
        reverse=True,
    )


def normalize_facets(value: Any, default_prefix: str) -> list[SearchFacet]:
    facets: list[SearchFacet] = []
    if not isinstance(value, list):
        return facets
    for index, raw_facet in enumerate(value):
        if not isinstance(raw_facet, dict):
            continue
        terms = unique_terms(coerce_terms(raw_facet.get("terms")))[: CQLPlanner.MAX_TERMS_PER_FACET]
        if not terms:
            continue
        name = str(raw_facet.get("name") or f"{default_prefix}_{index + 1}")[:40]
        facets.append(SearchFacet(name=name, terms=terms))
    return facets


def coerce_terms(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [part.strip() for part in re.split(r"[,;\n]+", value) if part.strip()]
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def unique_terms(terms: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for term in terms:
        clean = re.sub(r"\s+", " ", term).strip()
        key = clean.casefold()
        if clean and key not in seen:
            seen.add(key)
            result.append(clean)
    return result


def select_allowed(values: list[str], allowed: list[str]) -> list[str]:
    allowed_map = {item.casefold(): item for item in allowed if item}
    return unique_terms(
        [allowed_map[value.casefold()] for value in values if value.casefold() in allowed_map]
    )


def match_catalog_titles(question: str, catalog_titles: Any) -> list[str]:
    if not isinstance(catalog_titles, list):
        return []
    normalized_question = normalize_text(question)
    question_tokens = set(normalized_question.split())
    matches: list[tuple[float, str]] = []
    for item in catalog_titles:
        if not isinstance(item, dict) or not item.get("title"):
            continue
        title = str(item["title"])
        normalized_title = normalize_text(title)
        if len(normalized_title) < 3:
            continue
        if normalized_title in normalized_question:
            matches.append((1.0, title))
            continue
        title_tokens = set(normalized_title.split())
        overlap = len(title_tokens & question_tokens) / max(1, len(title_tokens))
        if overlap >= 0.65:
            matches.append((overlap, title))
    matches.sort(key=lambda item: (item[0], len(item[1])), reverse=True)
    return unique_terms([title for _, title in matches])[:2]


def normalize_text(value: str) -> str:
    return " ".join(re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9_-]+", value.casefold()))


def extract_acronyms(question: str) -> list[str]:
    return unique_terms(re.findall(r"\b[A-Z][A-Z0-9_-]{1,}\b", question))


def extract_query_terms(question: str, excluded: list[str] | None = None) -> list[str]:
    stopwords = {
        "afin", "ainsi", "avec", "besoin", "cause", "comment", "compare", "comparer",
        "comparaison", "concernant", "dans", "des",
        "donne", "dont", "espace", "est", "etre", "être", "fais", "informations", "leur",
        "leurs", "les", "moi", "mon", "necessaire", "necessaires", "nécessaire", "nécessaires",
        "note", "page", "pages", "personnel", "peux", "pour", "que", "qui", "recherche", "résume", "résumes",
        "seront", "sur", "trouve", "une",
    }
    excluded_keys = {term.casefold() for term in excluded or []}
    tokens = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9_-]{3,}", question)
    return unique_terms(
        [
            token.lower()
            for token in tokens
            if token.casefold() not in stopwords and token.casefold() not in excluded_keys
        ]
    )


def infer_search_mode(question: str, llm_mode: str, concept_count: int) -> str:
    normalized = question.casefold()
    if concept_count >= 2 and re.search(r"\b(compare|comparer|comparaison|versus|vs|diff[ée]rence)", normalized):
        return "comparison"
    if re.search(
        r"\b(r[ée]sume|synth[èe]se)\b.*\b(espace|pages|documents|contenu)\b",
        normalized,
    ):
        return "broad"
    if re.search(r"\b(r[ée]cent|derni[èe]re?s?|depuis|cette ann[ée]e|chronologie|latest|recent)\b", normalized):
        return "temporal"
    if re.search(
        r"\b(page|document)\b.*\b(intitul[ée]e?|nomm[ée]e?|appel[ée]e?|retrouver|trouver)\b",
        normalized,
    ):
        return "lookup"
    if re.search(
        r"\b(comment|proc[ée]dure|guide|installer|installation|configurer|configuration|d[ée]ployer|d[ée]ploiement)\b",
        normalized,
    ):
        return "procedural"
    return llm_mode


def normalize_date(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else None


def normalize_identifier(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if re.fullmatch(r"[A-Za-z0-9._@~-]{1,100}", text) else None


def deduplicate_queries(queries: list[CQLQuery]) -> list[CQLQuery]:
    result: list[CQLQuery] = []
    seen: set[str] = set()
    for query in queries:
        if query.cql not in seen:
            seen.add(query.cql)
            result.append(query)
    return result


def limit_queries_preserving_required(
    queries: list[CQLQuery],
    max_queries: int,
) -> list[CQLQuery]:
    deduplicated = deduplicate_queries(queries)
    if len(deduplicated) <= max_queries:
        return deduplicated

    required = [query for query in deduplicated if query.required]
    if len(required) >= max_queries:
        return required

    optional_slots = max_queries - len(required)
    selected_optional = [
        query for query in deduplicated if not query.required
    ][:optional_slots]
    selected_cql = {query.cql for query in required + selected_optional}
    return [query for query in deduplicated if query.cql in selected_cql]
