from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

from .document_models import DocumentReference
from .evaluation_models import BadCaseFailureOrigin, BadCaseRecord


TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


class BadCaseAttributionReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bad_case_id: str | None = None
    failure_origin: BadCaseFailureOrigin
    retrieval_issue_detected: bool
    generation_issue_detected: bool
    citation_overlap_count: int = Field(ge=0)
    expected_answer_match: bool | None = None
    evidence: list[str] = Field(default_factory=list)


def attribute_bad_case(bad_case: BadCaseRecord) -> BadCaseAttributionReport:
    report = attribute_failure_context(
        expected_refs=bad_case.expected_document_refs,
        actual_refs=bad_case.actual_citation_refs,
        expected_answer=bad_case.expected_answer,
        actual_answer_summary=bad_case.actual_answer_summary,
        question_type=bad_case.question_type,
        answer_supported=bad_case.answer_supported,
        refusal_observed=bad_case.refusal_observed,
        execution_error=bad_case.execution_error,
    )
    return report.model_copy(update={"bad_case_id": bad_case.bad_case_id})


def attribute_failure_context(
    *,
    expected_refs: list[DocumentReference],
    actual_refs: list[DocumentReference],
    expected_answer: str | None,
    actual_answer_summary: str | None,
    question_type: str | None,
    answer_supported: bool | None,
    refusal_observed: bool | None,
    execution_error: str | None,
) -> BadCaseAttributionReport:
    expected_keys = {_reference_key(reference) for reference in expected_refs}
    actual_keys = {_reference_key(reference) for reference in actual_refs}
    citation_overlap_count = len(expected_keys & actual_keys)
    refusal_expected = (question_type or "").lower() == "refusal"
    expected_answer_match = _expected_answer_match(
        expected_answer=expected_answer,
        actual_answer_summary=actual_answer_summary,
    )

    retrieval_issue_detected = False
    generation_issue_detected = False
    evidence: list[str] = []

    if expected_keys and citation_overlap_count == 0:
        retrieval_issue_detected = True
        evidence.append("Retrieved or cited evidence does not overlap the expected document references.")
    if not expected_keys and actual_keys:
        generation_issue_detected = True
        evidence.append("The case expected no supporting citations, but the answer exposed evidence anyway.")
    if execution_error:
        generation_issue_detected = True
        evidence.append(f"Answer generation raised an execution error: {execution_error}.")
    if refusal_expected and not refusal_observed:
        generation_issue_detected = True
        evidence.append("The case expected a refusal, but the system returned a supported answer.")
    if not refusal_expected and refusal_observed and not actual_keys:
        retrieval_issue_detected = True
        evidence.append("The system refused an answerable case without preserving relevant evidence.")
    if answer_supported and expected_answer_match is False:
        generation_issue_detected = True
        evidence.append("The answer summary does not align with the expected answer despite producing an answer.")
    if refusal_observed and actual_keys:
        generation_issue_detected = True
        evidence.append("The system refused while still surfacing citations, indicating answer-layer inconsistency.")

    if retrieval_issue_detected and generation_issue_detected:
        failure_origin = BadCaseFailureOrigin.MIXED
    elif retrieval_issue_detected:
        failure_origin = BadCaseFailureOrigin.RETRIEVAL
    else:
        failure_origin = BadCaseFailureOrigin.GENERATION
        if not evidence:
            evidence.append("Failure evidence stayed within the answer-generation layer.")

    return BadCaseAttributionReport(
        failure_origin=failure_origin,
        retrieval_issue_detected=retrieval_issue_detected,
        generation_issue_detected=generation_issue_detected,
        citation_overlap_count=citation_overlap_count,
        expected_answer_match=expected_answer_match,
        evidence=evidence,
    )


def _reference_key(reference: DocumentReference) -> tuple[str, str]:
    return (reference.document_id, reference.document_version_id)


def _expected_answer_match(
    *,
    expected_answer: str | None,
    actual_answer_summary: str | None,
) -> bool | None:
    if not expected_answer or not actual_answer_summary:
        return None
    expected_tokens = set(TOKEN_PATTERN.findall(expected_answer.lower()))
    actual_tokens = set(TOKEN_PATTERN.findall(actual_answer_summary.lower()))
    if not expected_tokens:
        return None
    overlap_ratio = len(expected_tokens & actual_tokens) / len(expected_tokens)
    return overlap_ratio >= 0.6
