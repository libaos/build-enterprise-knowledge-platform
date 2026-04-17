from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import create_app


def test_normalize_query_records_rewrite_typo_acronym_and_synonym_trace() -> None:
    client = TestClient(create_app())
    response = client.post(
        "/api/v1/retrieval/normalize",
        json={
            "trace_id": "trace-normalize-001",
            "query": "How do I update my passwrod polciy for VPN access?",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["trace_id"] == "trace-normalize-001"
    assert body["original_query"] == "How do I update my passwrod polciy for VPN access?"
    assert "How do I" not in body["normalized_query"]
    assert "passwrod" not in body["normalized_query"]
    assert "polciy" not in body["normalized_query"]
    assert "virtual private network" in body["normalized_query"]
    assert "credential" in body["normalized_query"]
    assert "rule" in body["normalized_query"]
    assert {
        operation["action"]
        for operation in body["operations"]
    } == {
        "query_rewrite",
        "typo_correction",
        "acronym_expansion",
        "synonym_expansion",
    }


def test_normalize_query_falls_back_to_the_original_query_when_no_rule_matches() -> None:
    client = TestClient(create_app())
    response = client.post(
        "/api/v1/retrieval/normalize",
        json={
            "trace_id": "trace-normalize-002",
            "query": "incident playbook",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["normalized_query"] == "incident playbook"
    assert body["operations"] == []
