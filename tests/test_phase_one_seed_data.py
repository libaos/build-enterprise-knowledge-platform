from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import EvaluationStore, create_app
from backend.enterprise_knowledge_platform.phase_one_seed_data import build_phase_one_seed_bundle


def test_phase_one_seed_bundle_covers_documents_departments_and_question_types() -> None:
    client = TestClient(create_app())

    response = client.get("/api/v1/evaluation/seeds/phase-one")

    assert response.status_code == 200
    body = response.json()
    assert body["version"] == "phase-one-seed-v1"
    assert {document["source_type"] for document in body["documents"]} == {
        "faq-table",
        "markdown",
        "html",
        "pdf",
    }
    assert {document["department"] for document in body["documents"]} == {
        "hr",
        "security",
        "it",
        "finance",
    }
    assert {case["question_type"] for case in body["evaluation_dataset"]["cases"]} == {
        "faq",
        "policy_clause",
        "product_overview",
        "refusal",
    }


def test_phase_one_seed_bundle_is_distinct_from_bad_case_history_and_repeatable() -> None:
    first_bundle = build_phase_one_seed_bundle()
    second_bundle = build_phase_one_seed_bundle()
    store = EvaluationStore()

    first_snapshot = store.create_dataset(first_bundle.evaluation_dataset)
    second_snapshot = store.create_dataset(second_bundle.evaluation_dataset)

    assert first_bundle.documents == second_bundle.documents
    assert [case.question for case in first_bundle.evaluation_dataset.cases] == [
        case.question for case in second_bundle.evaluation_dataset.cases
    ]
    assert first_snapshot.dataset.dataset_id != second_snapshot.dataset.dataset_id
    assert store.list_bad_cases() == []
