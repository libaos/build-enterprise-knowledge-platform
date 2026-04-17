from datetime import UTC, datetime

from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import (
    canonical_document_id,
    canonical_document_version_id,
    create_app,
)
from backend.enterprise_knowledge_platform.answer_service import AnswerComposerUnavailableError


class UnavailableComposer:
    def compose(self, **_: object) -> str:
        raise AnswerComposerUnavailableError("generation backend offline")


def build_index_request(
    *,
    source_key: str,
    title: str,
    content: str,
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
            "title": title,
            "source_type": "markdown",
            "source_key": source_key,
            "owner": {"owner_id": "u-777", "display_name": "Dorothy Vaughan"},
            "department": "security",
            "classification": "internal",
            "lifecycle_status": "active",
            "current_version_id": document_version_id,
        },
        "version": {
            "document_id": document_id,
            "document_version_id": document_version_id,
            "version_label": "2026-q2",
            "effective_at": datetime(2026, 4, 1, 9, 0, tzinfo=UTC).isoformat(),
            "expires_at": None,
            "owner": {"owner_id": "u-777", "display_name": "Dorothy Vaughan"},
            "department": "security",
            "classification": "internal",
            "source_type": "markdown",
            "lifecycle_status": "active",
        },
        "sections": [
            {
                "section_id": "body",
                "heading": title,
                "content": content,
            }
        ],
        "target_levels": ["document", "section"],
    }


def test_retrieval_generation_mode_returns_answer_text_backed_by_citations() -> None:
    client = TestClient(create_app())
    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            source_key="kb/security/vpn-policy",
            title="VPN Policy",
            content="Employees request VPN access through the security portal and confirm multi factor authentication before approval.",
        ),
    )
    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            source_key="kb/security/password-policy",
            title="Password Policy",
            content="Password rotation happens every ninety days.",
        ),
    )

    response = client.post(
        "/api/v1/answer/retrieval-generation",
        json={
            "trace_id": "trace-generation-001",
            "query": "vpn access security portal",
            "environment": "dev",
            "enabled_unit_levels": ["document", "section"],
            "top_k": 3,
            "rerank_provider": "rule_based",
            "allow_rerank_fallback": True,
            "allow_generation_fallback": True,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "retrieval_generation"
    assert body["answer_supported"] is True
    assert body["answer_text"]
    assert "security portal" in body["answer_text"].lower()
    assert body["citations"]
    assert body["trace"] == {
        "trace_id": "trace-generation-001",
        "retrieval_trace_id": "trace-generation-001",
    }


def test_generation_falls_back_to_retrieval_only_when_composer_is_unavailable() -> None:
    client = TestClient(create_app())
    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            source_key="kb/security/vpn-fallback",
            title="VPN Fallback",
            content="VPN access is requested through the security portal.",
        ),
    )
    client.app.state.answer_composer = UnavailableComposer()

    response = client.post(
        "/api/v1/answer/retrieval-generation",
        json={
            "trace_id": "trace-generation-002",
            "query": "vpn security portal",
            "environment": "dev",
            "enabled_unit_levels": ["document"],
            "top_k": 1,
            "rerank_provider": "rule_based",
            "allow_rerank_fallback": True,
            "allow_generation_fallback": True,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "retrieval_only"
    assert body["answer_text"] is None
    assert body["citations"]
    assert body["trace"] == {
        "trace_id": "trace-generation-002",
        "retrieval_trace_id": "trace-generation-002",
    }


def test_generation_fallback_preserves_safety_policy_refusals() -> None:
    client = TestClient(create_app())
    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            source_key="kb/security/vpn-scope-fallback",
            title="VPN Scope Fallback",
            content="VPN access is requested through the security portal.",
        ),
    )
    client.app.state.answer_composer = UnavailableComposer()

    response = client.post(
        "/api/v1/answer/retrieval-generation",
        json={
            "trace_id": "trace-generation-004",
            "query": "vpn security portal approval",
            "environment": "dev",
            "enabled_unit_levels": ["document"],
            "top_k": 1,
            "rerank_provider": "rule_based",
            "allow_rerank_fallback": True,
            "allow_generation_fallback": True,
            "safety_policy": {
                "minimum_retrieval_confidence": 0.95,
                "minimum_generation_confidence": 0.0,
                "permitted_departments": [],
                "permitted_classifications": [],
            },
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "retrieval_only"
    assert body["answer_supported"] is False
    assert body["refusal_reason"].startswith("Insufficient evidence")
    assert body["citations"]


def test_generation_refuses_when_no_evidence_is_available() -> None:
    client = TestClient(create_app())

    response = client.post(
        "/api/v1/answer/retrieval-generation",
        json={
            "trace_id": "trace-generation-003",
            "query": "unindexed question",
            "environment": "dev",
            "enabled_unit_levels": ["document"],
            "top_k": 1,
            "rerank_provider": "rule_based",
            "allow_rerank_fallback": True,
            "allow_generation_fallback": True,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "retrieval_generation"
    assert body["answer_supported"] is False
    assert body["answer_text"] is None
    assert body["citations"] == []
    assert body["refusal_reason"].startswith("Insufficient evidence")
