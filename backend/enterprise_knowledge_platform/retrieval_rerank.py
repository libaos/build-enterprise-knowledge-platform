from __future__ import annotations

from collections.abc import Callable

from pydantic import BaseModel, ConfigDict, Field

from .retrieval_contracts import (
    RetrievedCandidate,
    RerankSourceRecord,
    RerankedCandidate,
    RerankedCandidateCollection,
    RetrievalStrategy,
    RetrievalUnitLevel,
)


class RetrievalRerankProviderUnavailableError(RuntimeError):
    """Raised when the configured rerank provider cannot be used for this request."""


class RetrievalRerankRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    candidates: list[RetrievedCandidate] = Field(default_factory=list)
    provider: str = Field(default="rule_based", min_length=1)
    allow_fallback: bool = True


class RuleBasedRerankProvider:
    name = "rule_based"

    def rank(
        self,
        *,
        trace_id: str,
        query: str,
        candidates: list[RetrievedCandidate],
        content_lookup: Callable[[str], str | None],
    ) -> RerankedCandidateCollection:
        query_terms = _tokenize(query)
        query_phrase = " ".join(query.lower().split())
        ranked_candidates: list[RerankedCandidate] = []

        for candidate in candidates:
            content = content_lookup(candidate.candidate_id) or ""
            normalized_content = " ".join(content.lower().split())
            coverage = _term_coverage(query_terms, content)
            ordered_overlap = _ordered_overlap(query_terms, content)
            exact_phrase = 1.0 if query_phrase and query_phrase in normalized_content else 0.0
            level_bonus = _unit_level_bonus(candidate.unit_level)
            strategy_bonus = _strategy_bonus(candidate.recall_strategy)
            rerank_score = round(
                (candidate.score * 0.35)
                + (coverage * 0.35)
                + (ordered_overlap * 0.18)
                + (exact_phrase * 0.08)
                + level_bonus
                + strategy_bonus,
                6,
            )
            ranked_candidates.append(
                RerankedCandidate(
                    candidate_id=candidate.candidate_id,
                    document_id=candidate.document_id,
                    document_version_id=candidate.document_version_id,
                    representative_unit_level=candidate.unit_level,
                    rerank_score=rerank_score,
                    rerank_reason=_rerank_reason(
                        coverage=coverage,
                        ordered_overlap=ordered_overlap,
                        exact_phrase=exact_phrase,
                        unit_level=candidate.unit_level,
                    ),
                    candidate_sources=[
                        RerankSourceRecord(
                            recall_strategy=candidate.recall_strategy,
                            candidate_locator=candidate.candidate_locator,
                            original_score=candidate.score,
                        )
                    ],
                    ranking_features={
                        "original_score": round(candidate.score, 6),
                        "term_coverage": round(coverage, 6),
                        "ordered_overlap": round(ordered_overlap, 6),
                        "exact_phrase": exact_phrase,
                        "unit_level_bonus": level_bonus,
                        "strategy_bonus": strategy_bonus,
                    },
                    rerank_provider=self.name,
                    trace_id=trace_id,
                )
            )

        ranked_candidates.sort(
            key=lambda candidate: (
                -candidate.rerank_score,
                -candidate.ranking_features["original_score"],
                candidate.representative_unit_level.value,
                candidate.candidate_id,
            )
        )
        return RerankedCandidateCollection(
            provider=self.name,
            fallback_applied=False,
            candidates=ranked_candidates,
        )


class RetrievalReranker:
    def __init__(self) -> None:
        self.providers: dict[str, RuleBasedRerankProvider] = {
            RuleBasedRerankProvider.name: RuleBasedRerankProvider()
        }

    def rerank(
        self,
        payload: RetrievalRerankRequest,
        *,
        content_lookup: Callable[[str], str | None],
    ) -> RerankedCandidateCollection:
        provider = self.providers.get(payload.provider)
        if provider is None:
            if payload.allow_fallback:
                return _fallback_result(
                    trace_id=payload.trace_id,
                    provider_name=payload.provider,
                    candidates=payload.candidates,
                )
            raise RetrievalRerankProviderUnavailableError(
                f"Unknown rerank provider '{payload.provider}'."
            )

        try:
            return provider.rank(
                trace_id=payload.trace_id,
                query=payload.query,
                candidates=payload.candidates,
                content_lookup=content_lookup,
            )
        except RetrievalRerankProviderUnavailableError:
            if not payload.allow_fallback:
                raise
            return _fallback_result(
                trace_id=payload.trace_id,
                provider_name=payload.provider,
                candidates=payload.candidates,
            )


def _fallback_result(
    *,
    trace_id: str,
    provider_name: str,
    candidates: list[RetrievedCandidate],
) -> RerankedCandidateCollection:
    return RerankedCandidateCollection(
        provider=provider_name,
        fallback_applied=True,
        candidates=[
            RerankedCandidate(
                candidate_id=candidate.candidate_id,
                document_id=candidate.document_id,
                document_version_id=candidate.document_version_id,
                representative_unit_level=candidate.unit_level,
                rerank_score=candidate.score,
                rerank_reason="Rerank provider unavailable; preserved baseline recall ordering and scores.",
                candidate_sources=[
                    RerankSourceRecord(
                        recall_strategy=candidate.recall_strategy,
                        candidate_locator=candidate.candidate_locator,
                        original_score=candidate.score,
                    )
                ],
                ranking_features={"original_score": round(candidate.score, 6)},
                rerank_provider="baseline_recall",
                trace_id=trace_id,
            )
            for candidate in candidates
        ],
    )


def _tokenize(text: str) -> list[str]:
    return [token for token in text.lower().replace("-", " ").split() if token]


def _term_coverage(query_terms: list[str], content: str) -> float:
    if not query_terms:
        return 0.0
    content_terms = set(_tokenize(content))
    return len(set(query_terms) & content_terms) / len(set(query_terms))


def _ordered_overlap(query_terms: list[str], content: str) -> float:
    if len(query_terms) < 2:
        return 0.0
    normalized_content = " ".join(_tokenize(content))
    ordered_pairs = [
        f"{query_terms[index]} {query_terms[index + 1]}"
        for index in range(len(query_terms) - 1)
    ]
    return sum(1 for pair in ordered_pairs if pair in normalized_content) / len(ordered_pairs)


def _unit_level_bonus(level: RetrievalUnitLevel) -> float:
    return {
        RetrievalUnitLevel.CHUNK: 0.08,
        RetrievalUnitLevel.SECTION: 0.05,
        RetrievalUnitLevel.DOCUMENT: 0.02,
    }[level]


def _strategy_bonus(strategy: RetrievalStrategy) -> float:
    return {
        RetrievalStrategy.SEMANTIC: 0.05,
        RetrievalStrategy.STRUCTURED: 0.04,
        RetrievalStrategy.METADATA: 0.03,
        RetrievalStrategy.KEYWORD: 0.01,
    }[strategy]


def _rerank_reason(
    *,
    coverage: float,
    ordered_overlap: float,
    exact_phrase: float,
    unit_level: RetrievalUnitLevel,
) -> str:
    reasons = [
        f"Coverage {coverage:.2f}",
        f"ordered match {ordered_overlap:.2f}",
        f"{unit_level.value} granularity boost",
    ]
    if exact_phrase:
        reasons.append("exact phrase match")
    return "; ".join(reasons)
