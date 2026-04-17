from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .answer_contracts import (
    AnswerCitation,
    AnswerMode,
    AnswerStyle,
    AnswerTraceReference,
    StructuredAnswerResponse,
)
from .retrieval_rerank import RetrievalRerankRequest, RetrievalReranker
from .retrieval_contracts import RetrievalUnitLevel
from .retrieval_index import RetrievalIndexStore, RetrievalRecallRequest
from .settings import DeploymentEnvironment
from .trace_store import TraceStore


DEFAULT_MIN_RETRIEVAL_CONFIDENCE = 0.15
DEFAULT_MIN_GENERATION_CONFIDENCE = 0.2


class AnswerComposerUnavailableError(RuntimeError):
    """Raised when the answer composition path cannot produce a generated answer."""


class AnswerSafetyPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    minimum_retrieval_confidence: float = Field(
        default=DEFAULT_MIN_RETRIEVAL_CONFIDENCE,
        ge=0.0,
        le=1.0,
    )
    minimum_generation_confidence: float = Field(
        default=DEFAULT_MIN_GENERATION_CONFIDENCE,
        ge=0.0,
        le=1.0,
    )
    permitted_departments: list[str] = Field(default_factory=list)
    permitted_classifications: list[str] = Field(default_factory=list)


class RetrievalOnlyAnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    environment: DeploymentEnvironment
    enabled_unit_levels: list[RetrievalUnitLevel] = Field(
        default_factory=lambda: list(RetrievalUnitLevel)
    )
    top_k: int = Field(default=5, ge=1, le=20)
    safety_policy: AnswerSafetyPolicy = Field(default_factory=AnswerSafetyPolicy)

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


@dataclass(frozen=True)
class ComposedAnswer:
    answer_text: str
    answer_style: AnswerStyle


class RuleBasedAnswerComposer:
    def compose(
        self,
        *,
        query: str,
        citations: list[AnswerCitation],
        retrieval_index: RetrievalIndexStore,
    ) -> ComposedAnswer:
        if not citations:
            raise AnswerComposerUnavailableError("No citations were available for answer composition.")
        answer_style = _select_answer_style(
            query=query,
            citations=citations,
            retrieval_index=retrieval_index,
        )
        return ComposedAnswer(
            answer_style=answer_style,
            answer_text=_format_answer_text(answer_style=answer_style, citations=citations),
        )


def build_retrieval_only_answer(
    payload: RetrievalOnlyAnswerRequest,
    *,
    retrieval_index: RetrievalIndexStore,
    trace_store: TraceStore | None = None,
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

    response: StructuredAnswerResponse
    if citations:
        refusal_reason = _evaluate_refusal(
            retrieval_index=retrieval_index,
            citations=citations,
            top_confidence=max(candidate.score for candidate in recalled_candidates),
            minimum_confidence=payload.safety_policy.minimum_retrieval_confidence,
            permitted_departments=payload.safety_policy.permitted_departments,
            permitted_classifications=payload.safety_policy.permitted_classifications,
        )
        if refusal_reason is not None:
            response = StructuredAnswerResponse(
                mode=AnswerMode.RETRIEVAL_ONLY,
                answer_supported=False,
                confidence=max(candidate.score for candidate in recalled_candidates),
                answer_text=None,
                citations=_visible_citations(refusal_reason, citations),
                refusal_reason=refusal_reason,
                trace=AnswerTraceReference(
                    trace_id=payload.trace_id,
                    retrieval_trace_id=payload.trace_id,
                ),
            )
        else:
            response = StructuredAnswerResponse(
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
    else:
        response = StructuredAnswerResponse(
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
    if trace_store is not None:
        trace_store.record_query_trace(
            trace_id=payload.trace_id,
            environment=payload.environment,
            query=payload.query,
            response=response,
            retrieved_candidates=recalled_candidates,
            reranked_candidates=[],
        )
    return response


def build_retrieval_generation_answer(
    payload: RetrievalGenerationAnswerRequest,
    *,
    retrieval_index: RetrievalIndexStore,
    retrieval_reranker: RetrievalReranker,
    answer_composer: RuleBasedAnswerComposer,
    trace_store: TraceStore | None = None,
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
        response = StructuredAnswerResponse(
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
        if trace_store is not None:
            trace_store.record_query_trace(
                trace_id=payload.trace_id,
                environment=payload.environment,
                query=payload.query,
                response=response,
                retrieved_candidates=[],
                reranked_candidates=[],
            )
        return response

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

    refusal_reason = _evaluate_refusal(
        retrieval_index=retrieval_index,
        citations=citations,
        top_confidence=top_confidence,
        minimum_confidence=payload.safety_policy.minimum_generation_confidence,
        permitted_departments=payload.safety_policy.permitted_departments,
        permitted_classifications=payload.safety_policy.permitted_classifications,
    )
    if refusal_reason is not None:
        response = StructuredAnswerResponse(
            mode=AnswerMode.RETRIEVAL_GENERATION,
            answer_supported=False,
            confidence=round(top_confidence, 6),
            answer_text=None,
            citations=_visible_citations(refusal_reason, citations),
            refusal_reason=refusal_reason,
            trace=AnswerTraceReference(
                trace_id=payload.trace_id,
                retrieval_trace_id=payload.trace_id,
            ),
        )
        if trace_store is not None:
            trace_store.record_query_trace(
                trace_id=payload.trace_id,
                environment=payload.environment,
                query=payload.query,
                response=response,
                retrieved_candidates=recalled_candidates,
                reranked_candidates=reranked.candidates,
            )
        return response

    try:
        composed_answer = answer_composer.compose(
            query=payload.query,
            citations=citations,
            retrieval_index=retrieval_index,
        )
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
                safety_policy=payload.safety_policy,
            ),
            retrieval_index=retrieval_index,
            trace_store=trace_store,
        )

    response = StructuredAnswerResponse(
        mode=AnswerMode.RETRIEVAL_GENERATION,
        answer_supported=True,
        confidence=round(top_confidence, 6),
        answer_text=composed_answer.answer_text,
        answer_style=composed_answer.answer_style,
        citations=citations,
        refusal_reason=None,
        trace=AnswerTraceReference(
            trace_id=payload.trace_id,
            retrieval_trace_id=payload.trace_id,
        ),
    )
    if trace_store is not None:
        trace_store.record_query_trace(
            trace_id=payload.trace_id,
            environment=payload.environment,
            query=payload.query,
            response=response,
            retrieved_candidates=recalled_candidates,
            reranked_candidates=reranked.candidates,
        )
    return response


def _candidate_excerpt(content: str | None) -> str:
    if not content:
        return "No indexed excerpt available."
    normalized = " ".join(content.split())
    return normalized[:240]


def _select_answer_style(
    *,
    query: str,
    citations: list[AnswerCitation],
    retrieval_index: RetrievalIndexStore,
) -> AnswerStyle:
    cited_documents = [
        retrieval_index.document_for_candidate(citation.candidate_id)
        for citation in citations
    ]
    if any(document and document.source_type == "faq-table" for document in cited_documents):
        return AnswerStyle.FAQ

    policy_keywords = {
        "allowed",
        "clause",
        "compliance",
        "forbidden",
        "must",
        "must not",
        "not allowed",
        "policy",
        "prohibited",
        "required",
        "rule",
        "rules",
    }
    lowered_query = query.lower()
    lowered_excerpts = [citation.excerpt.lower() for citation in citations]
    if any(keyword in lowered_query for keyword in policy_keywords) or any(
        keyword in excerpt
        for excerpt in lowered_excerpts
        for keyword in policy_keywords
    ):
        return AnswerStyle.POLICY_CLAUSE

    return AnswerStyle.PRODUCT_OVERVIEW


def _format_answer_text(
    *,
    answer_style: AnswerStyle,
    citations: list[AnswerCitation],
) -> str:
    primary_excerpt = citations[0].excerpt.rstrip(".")
    if answer_style == AnswerStyle.FAQ:
        return f"FAQ answer: {primary_excerpt}."
    if answer_style == AnswerStyle.POLICY_CLAUSE:
        return f"Policy guidance: {primary_excerpt}. Review the cited clause for the exact wording."
    if len(citations) == 1:
        return f"Product overview: {primary_excerpt}."
    supporting_excerpt = citations[1].excerpt.rstrip(".")
    return f"Product overview: {primary_excerpt}. Supporting detail: {supporting_excerpt}."


def _evaluate_refusal(
    *,
    retrieval_index: RetrievalIndexStore,
    citations: list[AnswerCitation],
    top_confidence: float,
    minimum_confidence: float,
    permitted_departments: list[str],
    permitted_classifications: list[str],
) -> str | None:
    if top_confidence < minimum_confidence:
        return "Insufficient evidence is available to answer reliably."
    if _has_conflicting_evidence(citations):
        return "Retrieved evidence is conflicting and cannot support a reliable answer."
    if _is_out_of_scope(
        retrieval_index=retrieval_index,
        citations=citations,
        permitted_departments=permitted_departments,
        permitted_classifications=permitted_classifications,
    ):
        return "The retrieved evidence falls outside the authorized knowledge scope."
    return None


def _has_conflicting_evidence(citations: list[AnswerCitation]) -> bool:
    normalized_excerpts = [citation.excerpt.lower() for citation in citations]
    conflict_pairs = [
        ("required", "not required"),
        ("allowed", "not allowed"),
        ("enabled", "disabled"),
        ("must", "must not"),
        ("can", "cannot"),
    ]
    for positive, negative in conflict_pairs:
        if any(positive in excerpt for excerpt in normalized_excerpts) and any(
            negative in excerpt for excerpt in normalized_excerpts
        ):
            return True
    return False


def _is_out_of_scope(
    *,
    retrieval_index: RetrievalIndexStore,
    citations: list[AnswerCitation],
    permitted_departments: list[str],
    permitted_classifications: list[str],
) -> bool:
    if not permitted_departments and not permitted_classifications:
        return False
    for citation in citations:
        document = retrieval_index.document_for_candidate(citation.candidate_id)
        if document is None:
            continue
        if permitted_departments and document.department not in permitted_departments:
            return True
        if permitted_classifications and document.classification not in permitted_classifications:
            return True
    return False


def _visible_citations(refusal_reason: str, citations: list[AnswerCitation]) -> list[AnswerCitation]:
    if "authorized knowledge scope" in refusal_reason:
        return []
    return citations
