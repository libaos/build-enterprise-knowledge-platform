from datetime import UTC, datetime

from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import (
    canonical_document_id,
    canonical_document_version_id,
    create_app,
)


def build_index_request() -> dict[str, object]:
    source_key = "kb/security/vpn-access"
    document_id = canonical_document_id(source_type="markdown", source_key=source_key)
    document_version_id = canonical_document_version_id(
        document_id=document_id,
        version_label="2026-q2",
    )
    return {
        "environment": "dev",
        "document": {
            "document_id": document_id,
            "title": "VPN Access",
            "source_type": "markdown",
            "source_key": source_key,
            "owner": {"owner_id": "u-654", "display_name": "Mary Jackson"},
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
            "owner": {"owner_id": "u-654", "display_name": "Mary Jackson"},
            "department": "security",
            "classification": "internal",
            "source_type": "markdown",
            "lifecycle_status": "active",
        },
        "sections": [
            {
                "section_id": "vpn-steps",
                "heading": "VPN Access Steps",
                "content": "Employees request VPN access through the security portal and confirm multi factor authentication.",
            }
        ],
        "target_levels": ["document", "section"],
    }


def test_retrieval_only_mode_returns_structured_evidence_without_answer_text() -> None:
    client = TestClient(create_app())
    client.post("/api/v1/retrieval/indexes/build", json=build_index_request())

    response = client.post(
        "/api/v1/answer/retrieval-only",
        json={
            "trace_id": "trace-answer-mode-001",
            "query": "vpn access security portal",
            "environment": "dev",
            "enabled_unit_levels": ["document", "section"],
            "top_k": 5,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "retrieval_only"
    assert body["answer_supported"] is True
    assert body["answer_text"] is None
    assert body["citations"]
    assert body["citations"][0]["candidate_locator"].startswith(("document://", "section://"))
    assert body["trace"] == {
        "trace_id": "trace-answer-mode-001",
        "retrieval_trace_id": "trace-answer-mode-001",
    }


def test_mode_switching_keeps_trace_and_citation_shapes_compatible() -> None:
    client = TestClient(create_app())
    client.post("/api/v1/retrieval/indexes/build", json=build_index_request())
    retrieval_only = client.post(
        "/api/v1/answer/retrieval-only",
        json={
            "trace_id": "trace-answer-mode-002",
            "query": "vpn access security portal",
            "environment": "dev",
            "enabled_unit_levels": ["document"],
            "top_k": 1,
        },
    ).json()

    generation_preview = client.post(
        "/api/v1/answer/preview",
        json={
            "mode": "retrieval_generation",
            "answer_supported": True,
            "confidence": retrieval_only["confidence"],
            "answer_text": "Employees can request VPN access through the security portal.",
            "answer_style": "product_overview",
            "citations": retrieval_only["citations"],
            "trace": retrieval_only["trace"],
        },
    )

    assert generation_preview.status_code == 200
    generation_body = generation_preview.json()
    assert generation_body["trace"] == retrieval_only["trace"]
    assert generation_body["citations"] == retrieval_only["citations"]
    assert generation_body["mode"] == "retrieval_generation"
