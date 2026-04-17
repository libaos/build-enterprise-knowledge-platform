from datetime import UTC, datetime

from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import (
    canonical_document_id,
    canonical_document_version_id,
    create_app,
)


def build_index_request(
    *,
    source_key: str,
    content: str,
    classification: str = "internal",
    department: str = "security",
) -> dict[str, object]:
    document_id = canonical_document_id(source_type="markdown", source_key=source_key)
    document_version_id = canonical_document_version_id(
        document_id=document_id,
        version_label="2026-q2",
    )
    return {
        "environment": "dev",
        "document": {
            "document_id": document_id,
            "title": source_key,
            "source_type": "markdown",
            "source_key": source_key,
            "owner": {"owner_id": "u-888", "display_name": "Katherine Johnson"},
            "department": department,
            "classification": classification,
            "lifecycle_status": "active",
            "current_version_id": document_version_id,
        },
        "version": {
            "document_id": document_id,
            "document_version_id": document_version_id,
            "version_label": "2026-q2",
            "effective_at": datetime(2026, 4, 1, 9, 0, tzinfo=UTC).isoformat(),
            "expires_at": None,
            "owner": {"owner_id": "u-888", "display_name": "Katherine Johnson"},
            "department": department,
            "classification": classification,
            "source_type": "markdown",
            "lifecycle_status": "active",
        },
        "sections": [
            {
                "section_id": "body",
                "heading": "Policy",
                "content": content,
            }
        ],
        "target_levels": ["document", "section"],
    }


def test_generation_refuses_when_evidence_confidence_is_below_threshold() -> None:
    client = TestClient(create_app())
    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            source_key="kb/security/weak-evidence",
            content="VPN portal.",
        ),
    )

    response = client.post(
        "/api/v1/answer/retrieval-generation",
        json={
            "trace_id": "trace-refusal-001",
            "query": "vpn access security policy requirements",
            "environment": "dev",
            "enabled_unit_levels": ["document"],
            "top_k": 1,
            "rerank_provider": "rule_based",
            "allow_rerank_fallback": True,
            "allow_generation_fallback": True,
            "safety_policy": {
                "minimum_retrieval_confidence": 0.15,
                "minimum_generation_confidence": 0.95,
                "permitted_departments": [],
                "permitted_classifications": [],
            },
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["answer_supported"] is False
    assert body["refusal_reason"].startswith("Insufficient evidence")


def test_generation_refuses_conflicting_evidence() -> None:
    client = TestClient(create_app())
    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            source_key="kb/security/vpn-required",
            content="VPN access is required for remote work.",
        ),
    )
    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            source_key="kb/security/vpn-not-required",
            content="VPN access is not required for remote work.",
        ),
    )

    response = client.post(
        "/api/v1/answer/retrieval-generation",
        json={
            "trace_id": "trace-refusal-002",
            "query": "vpn access required remote work",
            "environment": "dev",
            "enabled_unit_levels": ["document"],
            "top_k": 2,
            "rerank_provider": "rule_based",
            "allow_rerank_fallback": True,
            "allow_generation_fallback": True,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["answer_supported"] is False
    assert "evidence is conflicting" in body["refusal_reason"].lower()
    assert len(body["citations"]) == 2


def test_retrieval_only_refuses_out_of_scope_results_without_leaking_citations() -> None:
    client = TestClient(create_app())
    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            source_key="kb/security/internal-policy",
            content="Internal security policy covers privileged VPN access.",
            classification="internal",
            department="security",
        ),
    )

    response = client.post(
        "/api/v1/answer/retrieval-only",
        json={
            "trace_id": "trace-refusal-003",
            "query": "privileged vpn access",
            "environment": "dev",
            "enabled_unit_levels": ["document"],
            "top_k": 1,
            "safety_policy": {
                "minimum_retrieval_confidence": 0.15,
                "minimum_generation_confidence": 0.2,
                "permitted_departments": ["finance"],
                "permitted_classifications": ["public"],
            },
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["answer_supported"] is False
    assert "authorized knowledge scope" in body["refusal_reason"].lower()
    assert body["citations"] == []
