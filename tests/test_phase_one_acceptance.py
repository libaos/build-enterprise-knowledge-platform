from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import create_app


def test_phase_one_acceptance_contract_covers_scope_boundaries_and_ordering() -> None:
    client = TestClient(create_app())

    response = client.get("/api/v1/evaluation/acceptance/phase-one")

    assert response.status_code == 200
    body = response.json()
    assert body["version"] == "phase-one-v1"
    assert "Selecting a concrete vector database, search engine, queue, or LLM vendor." in body["non_goals"]
    assert "Designing the final frontend page or console visual structure." in body["non_goals"]
    assert "Making multi-agent orchestration a mandatory phase-one deliverable." in body["non_goals"]
    assert [stage["capability"] for stage in body["phase_sequence"]] == [
        "platform_foundation",
        "knowledge_ingestion",
        "retrieval",
        "answer",
        "operations",
        "evaluation",
    ]


def test_phase_one_acceptance_contract_includes_cross_cutting_release_gates() -> None:
    client = TestClient(create_app())

    response = client.get("/api/v1/evaluation/acceptance/phase-one")

    assert response.status_code == 200
    body = response.json()
    gates_by_area = {gate["area"]: gate["required_checks"] for gate in body["gates"]}
    assert set(gates_by_area) == {
        "knowledge_ingestion",
        "retrieval",
        "answer",
        "operations",
        "evaluation",
    }
    assert any("append-only" in check for check in gates_by_area["knowledge_ingestion"])
    assert any("shared answer envelope" in check for check in gates_by_area["answer"])
    assert any("target-environment confirmation" in check for check in gates_by_area["operations"])
    assert any("Trace continuity" in check for check in body["cross_cutting_checks"])
    assert any("Rollback and rebuild actions" in check for check in body["cross_cutting_checks"])
