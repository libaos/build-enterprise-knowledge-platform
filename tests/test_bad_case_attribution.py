from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import create_app


EXPECTED_REF = {
    "document_id": "doc_0123456789abcdef",
    "document_version_id": "doc_0123456789abcdef@v1",
}
WRONG_REF = {
    "document_id": "doc_fedcba9876543210",
    "document_version_id": "doc_fedcba9876543210@v1",
}


def _create_bad_case(client: TestClient, payload: dict[str, object]) -> dict[str, object]:
    response = client.post("/api/v1/evaluation/bad-cases", json=payload)
    assert response.status_code == 201
    return response.json()


def test_bad_case_attribution_identifies_retrieval_failure() -> None:
    client = TestClient(create_app())
    bad_case = _create_bad_case(
        client,
        {
            "environment": "test",
            "trace_id": "trace-attribution-retrieval-001",
            "retrieval_trace_id": "trace-attribution-retrieval-001",
            "question": "How do employees reset passwords?",
            "expected_answer": "Employees reset passwords through the self service portal.",
            "actual_answer_summary": "The system refused because no evidence was available.",
            "expected_document_refs": [EXPECTED_REF],
            "actual_citation_refs": [],
            "created_by": "qa-user",
            "answer_supported": False,
            "refusal_observed": True,
            "question_type": "faq",
        },
    )

    assert bad_case["failure_origin_hint"] == "retrieval"
    attribution = client.get(f"/api/v1/evaluation/bad-cases/{bad_case['bad_case_id']}/attribution")

    assert attribution.status_code == 200
    body = attribution.json()
    assert body["failure_origin"] == "retrieval"
    assert body["retrieval_issue_detected"] is True
    assert body["generation_issue_detected"] is False


def test_bad_case_attribution_identifies_generation_failure() -> None:
    client = TestClient(create_app())
    bad_case = _create_bad_case(
        client,
        {
            "environment": "test",
            "trace_id": "trace-attribution-generation-001",
            "retrieval_trace_id": "trace-attribution-generation-001",
            "question": "How do employees reset passwords?",
            "expected_answer": "Employees reset passwords through the self service portal.",
            "actual_answer_summary": "Employees must call the help desk.",
            "expected_document_refs": [EXPECTED_REF],
            "actual_citation_refs": [EXPECTED_REF],
            "created_by": "qa-user",
            "answer_supported": True,
            "refusal_observed": False,
            "question_type": "faq",
        },
    )

    assert bad_case["failure_origin_hint"] == "generation"
    attribution = client.get(f"/api/v1/evaluation/bad-cases/{bad_case['bad_case_id']}/attribution")

    assert attribution.status_code == 200
    body = attribution.json()
    assert body["failure_origin"] == "generation"
    assert body["retrieval_issue_detected"] is False
    assert body["generation_issue_detected"] is True
    assert body["expected_answer_match"] is False


def test_bad_case_attribution_identifies_mixed_failure() -> None:
    client = TestClient(create_app())
    bad_case = _create_bad_case(
        client,
        {
            "environment": "test",
            "trace_id": "trace-attribution-mixed-001",
            "retrieval_trace_id": "trace-attribution-mixed-001",
            "question": "How do employees reset passwords?",
            "expected_answer": "Employees reset passwords through the self service portal.",
            "actual_answer_summary": "Employees must call the help desk.",
            "expected_document_refs": [EXPECTED_REF],
            "actual_citation_refs": [WRONG_REF],
            "created_by": "qa-user",
            "answer_supported": True,
            "refusal_observed": False,
            "question_type": "faq",
        },
    )

    assert bad_case["failure_origin_hint"] == "mixed"
    attribution = client.get(f"/api/v1/evaluation/bad-cases/{bad_case['bad_case_id']}/attribution")

    assert attribution.status_code == 200
    body = attribution.json()
    assert body["failure_origin"] == "mixed"
    assert body["retrieval_issue_detected"] is True
    assert body["generation_issue_detected"] is True
    assert len(body["evidence"]) >= 2
