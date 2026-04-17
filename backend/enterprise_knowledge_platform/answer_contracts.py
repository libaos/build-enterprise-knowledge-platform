from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .document_models import DOCUMENT_ID_PATTERN, DOCUMENT_VERSION_ID_PATTERN


class AnswerMode(StrEnum):
    RETRIEVAL_ONLY = "retrieval_only"
    RETRIEVAL_GENERATION = "retrieval_generation"


class AnswerStyle(StrEnum):
    FAQ = "faq"
    POLICY_CLAUSE = "policy_clause"
    PRODUCT_OVERVIEW = "product_overview"


class AnswerCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    citation_id: str = Field(min_length=1)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    document_version_id: str = Field(pattern=DOCUMENT_VERSION_ID_PATTERN)
    candidate_id: str = Field(min_length=1)
    candidate_locator: str = Field(min_length=1)
    excerpt: str = Field(min_length=1)


class AnswerTraceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    retrieval_trace_id: str = Field(min_length=1)


class StructuredAnswerResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: AnswerMode
    answer_supported: bool
    confidence: float = Field(ge=0.0, le=1.0)
    answer_text: str | None = None
    answer_style: AnswerStyle | None = None
    citations: list[AnswerCitation] = Field(default_factory=list)
    refusal_reason: str | None = None
    trace: AnswerTraceReference

    @model_validator(mode="after")
    def validate_mode_specific_fields(self) -> "StructuredAnswerResponse":
        if self.answer_supported:
            if not self.citations:
                raise ValueError("Supported answers must include at least one citation.")
            if self.refusal_reason is not None:
                raise ValueError("Supported answers cannot carry a refusal reason.")
            if self.mode == AnswerMode.RETRIEVAL_GENERATION and not self.answer_text:
                raise ValueError("Retrieval-generation responses must include answer text when supported.")
            if self.mode == AnswerMode.RETRIEVAL_GENERATION and self.answer_style is None:
                raise ValueError("Retrieval-generation responses must declare an answer style when supported.")
            if self.mode == AnswerMode.RETRIEVAL_ONLY and self.answer_text is not None:
                raise ValueError("Retrieval-only responses must not include synthesized answer text.")
            if self.mode == AnswerMode.RETRIEVAL_ONLY and self.answer_style is not None:
                raise ValueError("Retrieval-only responses must not declare a generated answer style.")
        else:
            if self.answer_text is not None:
                raise ValueError("Refused answers must not include answer text.")
            if self.answer_style is not None:
                raise ValueError("Refused answers must not include a generated answer style.")
            if not self.refusal_reason:
                raise ValueError("Refused answers must include an explicit refusal reason.")
        return self


class AnswerContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supported_modes: list[AnswerMode]
    response_schema: dict[str, object]
    citation_schema: dict[str, object]


class AnswerPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: AnswerMode
    answer_supported: bool
    confidence: float = Field(ge=0.0, le=1.0)
    answer_text: str | None = None
    answer_style: AnswerStyle | None = None
    citations: list[AnswerCitation] = Field(default_factory=list)
    refusal_reason: str | None = None
    trace: AnswerTraceReference

    def to_response(self) -> StructuredAnswerResponse:
        return StructuredAnswerResponse(
            mode=self.mode,
            answer_supported=self.answer_supported,
            confidence=self.confidence,
            answer_text=self.answer_text,
            answer_style=self.answer_style,
            citations=self.citations,
            refusal_reason=self.refusal_reason,
            trace=self.trace,
        )


def build_answer_contract() -> AnswerContract:
    return AnswerContract(
        supported_modes=list(AnswerMode),
        response_schema=StructuredAnswerResponse.model_json_schema(),
        citation_schema=AnswerCitation.model_json_schema(),
    )
