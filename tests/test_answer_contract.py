from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import (
    canonical_document_id,
    canonical_document_version_id,
    create_app,
)


def build_citation() -> dict[str, str]:
    document_id = canonical_document_id(source_type="markdown", source_key="kb/hr/benefits")
    document_version_id = canonical_document_version_id(
        document_id=document_id,
        version_label="2026-q2",
    )
    return {
        "citation_id": "cite-001",
        "document_id": document_id,
        "document_version_id": document_version_id,
        "candidate_id": f"{document_version_id}#document",
        "candidate_locator": f"document://{document_version_id}",
        "excerpt": "Benefits enrollment opens every April for eligible employees.",
    }


def build_trace(trace_id: str = "trace-answer-001") -> dict[str, str]:
    return {
        "trace_id": trace_id,
        "retrieval_trace_id": trace_id,
    }


def test_answer_contract_exposes_unified_envelope_schema_for_both_modes() -> None:
    client = TestClient(create_app())

    response = client.get("/api/v1/answer/contracts/response")

    assert response.status_code == 200
    body = response.json()
    assert body["supported_modes"] == ["retrieval_only", "retrieval_generation"]
    response_properties = body["response_schema"]["properties"]
    assert {
        "mode",
        "answer_supported",
        "confidence",
        "answer_text",
        "answer_style",
        "citations",
        "refusal_reason",
        "trace",
    } == set(response_properties)
    assert body["citation_schema"]["title"] == "AnswerCitation"


def test_retrieval_only_preview_reuses_the_shared_answer_envelope() -> None:
    client = TestClient(create_app())

    response = client.post(
        "/api/v1/answer/preview",
        json={
            "mode": "retrieval_only",
            "answer_supported": True,
            "confidence": 0.72,
            "citations": [build_citation()],
            "trace": build_trace(),
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "retrieval_only"
    assert body["answer_supported"] is True
    assert body["answer_text"] is None
    assert body["refusal_reason"] is None
    assert body["citations"][0]["citation_id"] == "cite-001"
    assert body["trace"]["trace_id"] == "trace-answer-001"


def test_generation_and_refusal_previews_keep_the_same_contract_shape() -> None:
    client = TestClient(create_app())
    generation_response = client.post(
        "/api/v1/answer/preview",
        json={
            "mode": "retrieval_generation",
            "answer_supported": True,
            "confidence": 0.91,
            "answer_text": "Employees can enroll in benefits during the April enrollment window.",
            "answer_style": "product_overview",
            "citations": [build_citation()],
            "trace": build_trace("trace-answer-002"),
        },
    )
    refusal_response = client.post(
        "/api/v1/answer/preview",
        json={
            "mode": "retrieval_generation",
            "answer_supported": False,
            "confidence": 0.18,
            "citations": [],
            "refusal_reason": "Insufficient authorized evidence to answer the question.",
            "trace": build_trace("trace-answer-003"),
        },
    )

    assert generation_response.status_code == 200
    generation_body = generation_response.json()
    assert generation_body["mode"] == "retrieval_generation"
    assert generation_body["answer_text"].startswith("Employees can enroll")
    assert generation_body["answer_style"] == "product_overview"
    assert generation_body["citations"][0]["candidate_locator"].startswith("document://")

    assert refusal_response.status_code == 200
    refusal_body = refusal_response.json()
    assert refusal_body["mode"] == "retrieval_generation"
    assert refusal_body["answer_supported"] is False
    assert refusal_body["answer_text"] is None
    assert refusal_body["answer_style"] is None
    assert refusal_body["citations"] == []
    assert refusal_body["refusal_reason"].startswith("Insufficient authorized evidence")
