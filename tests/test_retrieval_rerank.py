from datetime import UTC, datetime

from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import (
    canonical_document_id,
    canonical_document_version_id,
    create_app,
)
from backend.enterprise_knowledge_platform.retrieval_rerank import RetrievalRerankProviderUnavailableError


class UnavailableProvider:
    name = "rule_based"

    def rank(self, **_: object) -> object:
        raise RetrievalRerankProviderUnavailableError("rerank backend offline")


def build_index_request(
    *,
    source_key: str,
    section_heading: str,
    section_content: str,
) -> dict[str, object]:
    document_id = canonical_document_id(source_type="markdown", source_key=source_key)
    version_id = canonical_document_version_id(document_id=document_id, version_label="v1")
    return {
        "environment": "dev",
        "document": {
            "document_id": document_id,
            "title": section_heading,
            "source_type": "markdown",
            "source_key": source_key,
            "owner": {"owner_id": "u-999", "display_name": "Grace Hopper"},
            "department": "security",
            "classification": "internal",
            "lifecycle_status": "active",
            "current_version_id": version_id,
        },
        "version": {
            "document_id": document_id,
            "document_version_id": version_id,
            "version_label": "v1",
            "effective_at": datetime(2026, 4, 1, 9, 0, tzinfo=UTC).isoformat(),
            "expires_at": None,
            "owner": {"owner_id": "u-999", "display_name": "Grace Hopper"},
            "department": "security",
            "classification": "internal",
            "source_type": "markdown",
            "lifecycle_status": "active",
        },
        "sections": [
            {
                "section_id": "body",
                "heading": section_heading,
                "content": section_content,
            }
        ],
        "target_levels": ["document"],
    }


def build_candidate(
    *,
    document_id: str,
    version_id: str,
    score: float,
    trace_id: str = "trace-rerank-001",
) -> dict[str, object]:
    return {
        "candidate_id": f"{version_id}#document",
        "document_id": document_id,
        "document_version_id": version_id,
        "recall_strategy": "keyword",
        "unit_level": "document",
        "candidate_locator": f"document://{version_id}",
        "score": score,
        "trace_id": trace_id,
    }


def test_rerank_endpoint_uses_traceable_features_and_candidate_sources() -> None:
    client = TestClient(create_app())
    exact_request = build_index_request(
        source_key="kb/security/remote-vpn-policy",
        section_heading="Remote VPN Policy",
        section_content="Remote VPN policy requires MFA approval before access is granted.",
    )
    loose_request = build_index_request(
        source_key="kb/security/vpn-overview",
        section_heading="VPN Overview",
        section_content="VPN access follows policy guidance for remote teams and contractors.",
    )
    client.post("/api/v1/retrieval/indexes/build", json=exact_request)
    client.post("/api/v1/retrieval/indexes/build", json=loose_request)

    exact_document_id = exact_request["document"]["document_id"]
    exact_version_id = exact_request["version"]["document_version_id"]
    loose_document_id = loose_request["document"]["document_id"]
    loose_version_id = loose_request["version"]["document_version_id"]

    response = client.post(
        "/api/v1/retrieval/rerank",
        json={
            "trace_id": "trace-rerank-001",
            "query": "remote vpn policy",
            "provider": "rule_based",
            "allow_fallback": True,
            "candidates": [
                build_candidate(
                    document_id=loose_document_id,
                    version_id=loose_version_id,
                    score=0.92,
                ),
                build_candidate(
                    document_id=exact_document_id,
                    version_id=exact_version_id,
                    score=0.35,
                ),
            ],
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "rule_based"
    assert body["fallback_applied"] is False
    assert body["candidates"][0]["document_version_id"] == exact_version_id
    assert body["candidates"][0]["rerank_provider"] == "rule_based"
    assert body["candidates"][0]["candidate_sources"][0]["candidate_locator"] == f"document://{exact_version_id}"
    assert {"original_score", "term_coverage", "ordered_overlap", "exact_phrase"}.issubset(
        set(body["candidates"][0]["ranking_features"])
    )
    assert body["candidates"][0]["trace_id"] == "trace-rerank-001"


def test_rerank_falls_back_to_baseline_recall_when_provider_is_unavailable() -> None:
    client = TestClient(create_app())
    first_request = build_index_request(
        source_key="kb/security/password-baseline-a",
        section_heading="Password Baseline A",
        section_content="Password baseline A covers help desk recovery.",
    )
    second_request = build_index_request(
        source_key="kb/security/password-baseline-b",
        section_heading="Password Baseline B",
        section_content="Password baseline B covers portal recovery.",
    )
    client.post("/api/v1/retrieval/indexes/build", json=first_request)
    client.post("/api/v1/retrieval/indexes/build", json=second_request)
    client.app.state.retrieval_reranker.providers["rule_based"] = UnavailableProvider()

    first_candidate = build_candidate(
        document_id=first_request["document"]["document_id"],
        version_id=first_request["version"]["document_version_id"],
        score=0.77,
    )
    second_candidate = build_candidate(
        document_id=second_request["document"]["document_id"],
        version_id=second_request["version"]["document_version_id"],
        score=0.61,
    )
    response = client.post(
        "/api/v1/retrieval/rerank",
        json={
            "trace_id": "trace-rerank-002",
            "query": "password recovery",
            "provider": "rule_based",
            "allow_fallback": True,
            "candidates": [first_candidate, second_candidate],
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "rule_based"
    assert body["fallback_applied"] is True
    assert [candidate["candidate_id"] for candidate in body["candidates"]] == [
        first_candidate["candidate_id"],
        second_candidate["candidate_id"],
    ]
    assert [candidate["rerank_score"] for candidate in body["candidates"]] == [0.77, 0.61]
    assert {candidate["rerank_provider"] for candidate in body["candidates"]} == {"baseline_recall"}
