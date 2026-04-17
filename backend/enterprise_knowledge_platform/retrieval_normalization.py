from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

from .retrieval_contracts import NormalizedQuery, QueryNormalizationAction, QueryNormalizationRecord


QUESTION_PREFIX_PATTERNS = (
    r"^\s*how do i\s+",
    r"^\s*how to\s+",
    r"^\s*what is\s+",
    r"^\s*where can i find\s+",
)

TYPO_CORRECTIONS = {
    "passwrod": "password",
    "polciy": "policy",
    "benfits": "benefits",
    "proceduer": "procedure",
}

ACRONYM_EXPANSIONS = {
    "vpn": "virtual private network",
    "sso": "single sign on",
    "mfa": "multi factor authentication",
    "hr": "human resources",
}

SYNONYM_EXPANSIONS = {
    "benefits": ["allowances"],
    "password": ["credential"],
    "policy": ["rule"],
    "vacation": ["leave"],
}


class RetrievalNormalizationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    query: str = Field(min_length=1)


def normalize_query(payload: RetrievalNormalizationRequest) -> NormalizedQuery:
    operations: list[QueryNormalizationRecord] = []
    normalized_query = payload.query.strip()

    rewritten_query = _rewrite_query(normalized_query)
    if rewritten_query != normalized_query:
        operations.append(
            QueryNormalizationRecord(
                action=QueryNormalizationAction.QUERY_REWRITE,
                input_text=normalized_query,
                output_text=rewritten_query,
                reason="Removed interrogative scaffolding to produce a retrieval-oriented query phrase.",
            )
        )
        normalized_query = rewritten_query

    normalized_query, typo_operations = _replace_terms(
        normalized_query,
        replacements=TYPO_CORRECTIONS,
        action=QueryNormalizationAction.TYPO_CORRECTION,
        reason_template="Corrected the misspelling '{source}' to stabilize recall.",
    )
    operations.extend(typo_operations)

    normalized_query, acronym_operations = _replace_terms(
        normalized_query,
        replacements=ACRONYM_EXPANSIONS,
        action=QueryNormalizationAction.ACRONYM_EXPANSION,
        reason_template="Expanded the acronym '{source}' into its canonical expression before recall.",
    )
    operations.extend(acronym_operations)

    normalized_query, synonym_operations = _expand_synonyms(normalized_query)
    operations.extend(synonym_operations)

    return NormalizedQuery(
        trace_id=payload.trace_id,
        original_query=payload.query,
        normalized_query=normalized_query,
        operations=operations,
    )


def _rewrite_query(query: str) -> str:
    rewritten = query
    for pattern in QUESTION_PREFIX_PATTERNS:
        rewritten = re.sub(pattern, "", rewritten, flags=re.IGNORECASE)
    rewritten = re.sub(r"[?!.]+$", "", rewritten).strip()
    return rewritten


def _replace_terms(
    query: str,
    *,
    replacements: dict[str, str],
    action: QueryNormalizationAction,
    reason_template: str,
) -> tuple[str, list[QueryNormalizationRecord]]:
    updated_query = query
    operations: list[QueryNormalizationRecord] = []
    for source, target in replacements.items():
        pattern = re.compile(rf"\b{re.escape(source)}\b", re.IGNORECASE)
        if not pattern.search(updated_query):
            continue
        next_query = pattern.sub(target, updated_query)
        operations.append(
            QueryNormalizationRecord(
                action=action,
                input_text=updated_query,
                output_text=next_query,
                reason=reason_template.format(source=source),
            )
        )
        updated_query = next_query
    return updated_query, operations


def _expand_synonyms(query: str) -> tuple[str, list[QueryNormalizationRecord]]:
    expanded_query = query
    operations: list[QueryNormalizationRecord] = []
    for source, expansions in SYNONYM_EXPANSIONS.items():
        pattern = re.compile(rf"\b{re.escape(source)}\b", re.IGNORECASE)
        if not pattern.search(expanded_query):
            continue
        appended_terms = [term for term in expansions if term not in expanded_query.lower()]
        if not appended_terms:
            continue
        next_query = f"{expanded_query} {' '.join(appended_terms)}".strip()
        operations.append(
            QueryNormalizationRecord(
                action=QueryNormalizationAction.SYNONYM_EXPANSION,
                input_text=expanded_query,
                output_text=next_query,
                reason=f"Expanded '{source}' with retrieval synonyms to widen recall while preserving the original trace.",
            )
        )
        expanded_query = next_query
    return expanded_query, operations
