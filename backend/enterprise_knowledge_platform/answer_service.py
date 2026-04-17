from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .answer_contracts import (
    AnswerCitation,
    AnswerMode,
    AnswerTraceReference,
    StructuredAnswerResponse,
)
from .retrieval_rerank import RetrievalRerankRequest, RetrievalReranker
from .retrieval_contracts import RetrievalUnitLevel
from .retrieval_index import RetrievalIndexStore, RetrievalRecallRequest
from .settings import DeploymentEnvironment


MIN_GENERATION_CONFIDENCE = 0.2


class AnswerComposerUnavailableError(RuntimeError):
    """Raised when the answer composition path cannot produce a generated answer."""


class RetrievalOnlyAnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    environment: DeploymentEnvironment
    enabled_unit_levels: list[RetrievalUnitLevel] = Field(
        default_factory=lambda: list(RetrievalUnitLevel)
    )
    top_k: int = Field(default=5, ge=1, le=20)

    @field_validator("enabled_unit_levels")
    @classmethod
    def require_unique_levels(
        cls,
        enabled_unit_levels: list[RetrievalUnitLevel],
    ) -> list[RetrievalUnitLevel]:
        unique_levels = list(dict.fromkeys(enabled_unit_levels))
        if not unique_levels:
            raise ValueError("Retrieval-only mode must enable at least one retrieval unit level.")
        return unique_levels


class RetrievalGenerationAnswerRequest(RetrievalOnlyAnswerRequest):
    rerank_provider: str = Field(default="rule_based", min_length=1)
    allow_rerank_fallback: bool = True
    allow_generation_fallback: bool = True


class RuleBasedAnswerComposer:
    def compose(
        self,
        *,
        query: str,
        citations: list[AnswerCitation],
    ) -> str:
        if not citations:
            raise AnswerComposerUnavailableError("No citations were available for answer composition.")
        lead_excerpt = citations[0].excerpt.rstrip(".")
        if len(citations) == 1:
            return f"{lead_excerpt}."
        supporting_excerpt = citations[1].excerpt.rstrip(".")
        return f"{lead_excerpt}. Supporting evidence: {supporting_excerpt}."


def build_retrieval_only_answer(
    payload: RetrievalOnlyAnswerRequest,
    *,
    retrieval_index: RetrievalIndexStore,
) -> StructuredAnswerResponse:
    recalled_candidates = retrieval_index.recall(
        RetrievalRecallRequest(
            trace_id=payload.trace_id,
            query=payload.query,
            environment=payload.environment,
            enabled_unit_levels=payload.enabled_unit_levels,
            top_k=payload.top_k,
        )
    ).candidates
    citations = [
        AnswerCitation(
            citation_id=f"cite:{candidate.candidate_id}",
            document_id=candidate.document_id,
            document_version_id=candidate.document_version_id,
            candidate_id=candidate.candidate_id,
            candidate_locator=candidate.candidate_locator,
            excerpt=_candidate_excerpt(
                retrieval_index.candidate_content(candidate.candidate_id)
            ),
        )
        for candidate in recalled_candidates
    ]

    if citations:
        return StructuredAnswerResponse(
            mode=AnswerMode.RETRIEVAL_ONLY,
            answer_supported=True,
            confidence=max(candidate.score for candidate in recalled_candidates),
            answer_text=None,
            citations=citations,
            refusal_reason=None,
            trace=AnswerTraceReference(
                trace_id=payload.trace_id,
                retrieval_trace_id=payload.trace_id,
            ),
        )

    return StructuredAnswerResponse(
        mode=AnswerMode.RETRIEVAL_ONLY,
        answer_supported=False,
        confidence=0.0,
        answer_text=None,
        citations=[],
        refusal_reason="No structured evidence is available for the current retrieval-only request.",
        trace=AnswerTraceReference(
            trace_id=payload.trace_id,
            retrieval_trace_id=payload.trace_id,
        ),
    )


def build_retrieval_generation_answer(
    payload: RetrievalGenerationAnswerRequest,
    *,
    retrieval_index: RetrievalIndexStore,
    retrieval_reranker: RetrievalReranker,
    answer_composer: RuleBasedAnswerComposer,
) -> StructuredAnswerResponse:
    recalled_candidates = retrieval_index.recall(
        RetrievalRecallRequest(
            trace_id=payload.trace_id,
            query=payload.query,
            environment=payload.environment,
            enabled_unit_levels=payload.enabled_unit_levels,
            top_k=payload.top_k,
        )
    ).candidates
    if not recalled_candidates:
        return StructuredAnswerResponse(
            mode=AnswerMode.RETRIEVAL_GENERATION,
            answer_supported=False,
            confidence=0.0,
            answer_text=None,
            citations=[],
            refusal_reason="Insufficient evidence is available to generate an answer.",
            trace=AnswerTraceReference(
                trace_id=payload.trace_id,
                retrieval_trace_id=payload.trace_id,
            ),
        )

    reranked = retrieval_reranker.rerank(
        RetrievalRerankRequest(
            trace_id=payload.trace_id,
            query=payload.query,
            candidates=recalled_candidates,
            provider=payload.rerank_provider,
            allow_fallback=payload.allow_rerank_fallback,
        ),
        content_lookup=retrieval_index.candidate_content,
    )

    citations = [
        AnswerCitation(
            citation_id=f"cite:{candidate.candidate_id}",
            document_id=candidate.document_id,
            document_version_id=candidate.document_version_id,
            candidate_id=candidate.candidate_id,
            candidate_locator=candidate.candidate_sources[0].candidate_locator,
            excerpt=_candidate_excerpt(
                retrieval_index.candidate_content(candidate.candidate_id)
            ),
        )
        for candidate in reranked.candidates
    ]
    top_confidence = reranked.candidates[0].rerank_score if reranked.candidates else 0.0

    if top_confidence < MIN_GENERATION_CONFIDENCE:
        return StructuredAnswerResponse(
            mode=AnswerMode.RETRIEVAL_GENERATION,
            answer_supported=False,
            confidence=round(top_confidence, 6),
            answer_text=None,
            citations=citations,
            refusal_reason="Insufficient evidence is available to generate an answer.",
            trace=AnswerTraceReference(
                trace_id=payload.trace_id,
                retrieval_trace_id=payload.trace_id,
            ),
        )

    try:
        answer_text = answer_composer.compose(query=payload.query, citations=citations)
    except AnswerComposerUnavailableError:
        if not payload.allow_generation_fallback:
            raise
        return build_retrieval_only_answer(
            RetrievalOnlyAnswerRequest(
                trace_id=payload.trace_id,
                query=payload.query,
                environment=payload.environment,
                enabled_unit_levels=payload.enabled_unit_levels,
                top_k=payload.top_k,
            ),
            retrieval_index=retrieval_index,
        )

    return StructuredAnswerResponse(
        mode=AnswerMode.RETRIEVAL_GENERATION,
        answer_supported=True,
        confidence=round(top_confidence, 6),
        answer_text=answer_text,
        citations=citations,
        refusal_reason=None,
        trace=AnswerTraceReference(
            trace_id=payload.trace_id,
            retrieval_trace_id=payload.trace_id,
        ),
    )


def _candidate_excerpt(content: str | None) -> str:
    if not content:
        return "No indexed excerpt available."
    normalized = " ".join(content.split())
    return normalized[:240]
