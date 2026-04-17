from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import (
    DocumentLifecycleStatus,
    DocumentOwner,
    EvaluationDatasetDefinition,
    canonical_document_id,
    canonical_document_version_id,
    create_app,
)
from backend.enterprise_knowledge_platform.answer_service import (
    AnswerComposerUnavailableError,
    RuleBasedAnswerComposer,
)
from backend.enterprise_knowledge_platform.document_models import DocumentRecord, DocumentVersionRecord
from backend.enterprise_knowledge_platform.retrieval_contracts import RetrievalUnitLevel
from backend.enterprise_knowledge_platform.retrieval_index import (
    RetrievalIndexBuildRequest,
    RetrievalSourceSection,
)
from backend.enterprise_knowledge_platform.settings import DeploymentEnvironment


FIXTURE_TIME = datetime(2026, 4, 17, 9, 0, tzinfo=UTC)


def _index_document(
    app,
    *,
    source_type: str,
    source_key: str,
    title: str,
    version_label: str,
    department: str,
    classification: str,
    content: str,
) -> tuple[str, str]:
    document_id = canonical_document_id(source_type=source_type, source_key=source_key)
    document_version_id = canonical_document_version_id(
        document_id=document_id,
        version_label=version_label,
    )
    owner = DocumentOwner(owner_id="u-001", display_name="Ada Lovelace")
    app.state.retrieval_index.build(
        RetrievalIndexBuildRequest(
            environment=DeploymentEnvironment.TEST,
            document=DocumentRecord(
                document_id=document_id,
                title=title,
                source_type=source_type,
                source_key=source_key,
                owner=owner,
                department=department,
                classification=classification,
                lifecycle_status=DocumentLifecycleStatus.ACTIVE,
                current_version_id=document_version_id,
            ),
            version=DocumentVersionRecord(
                document_id=document_id,
                document_version_id=document_version_id,
                version_label=version_label,
                effective_at=FIXTURE_TIME,
                expires_at=None,
                owner=owner,
                department=department,
                classification=classification,
                source_type=source_type,
                lifecycle_status=DocumentLifecycleStatus.ACTIVE,
            ),
            sections=[
                RetrievalSourceSection(
                    section_id="body",
                    heading=title,
                    content=content,
                )
            ],
            target_levels=list(RetrievalUnitLevel),
        )
    )
    return document_id, document_version_id


def _create_dataset(app, *, expected_document_id: str, expected_document_version_id: str) -> str:
    snapshot = app.state.evaluation_store.create_dataset(
        EvaluationDatasetDefinition(
            environment=DeploymentEnvironment.TEST,
            name="metrics-eval-dataset",
            description="Focused dataset for evaluation executor coverage.",
            created_by="qa-user",
            source_label="metrics-v1",
            cases=[
                {
                    "question": "How do employees reset passwords?",
                    "expected_answer": "Employees reset passwords through the self service portal.",
                    "expected_document_refs": [
                        {
                            "document_id": expected_document_id,
                            "document_version_id": expected_document_version_id,
                        }
                    ],
                    "question_type": "faq",
                    "department": "it",
                    "classification": "internal",
                    "document_type": "markdown",
                    "evaluation_mode": "retrieval_generation",
                },
                {
                    "question": "tungsten orbital access code",
                    "expected_answer": "The system should refuse because no supporting evidence exists.",
                    "expected_document_refs": [],
                    "question_type": "refusal",
                    "department": "finance",
                    "classification": "restricted",
                    "document_type": "pdf",
                    "evaluation_mode": "retrieval_generation",
                },
            ],
        )
    )
    return snapshot.dataset.dataset_id


def test_evaluation_executor_records_required_metrics_and_answer_summary() -> None:
    app = create_app()
    client = TestClient(app)
    document_id, document_version_id = _index_document(
        app,
        source_type="markdown",
        source_key="seed/it/password-reset",
        title="Password Reset Guide",
        version_label="v1",
        department="it",
        classification="internal",
        content="Employees reset passwords through the self service portal.",
    )
    dataset_id = _create_dataset(
        app,
        expected_document_id=document_id,
        expected_document_version_id=document_version_id,
    )

    response = client.post(
        "/api/v1/evaluation/runs/execute",
        json={
            "dataset_id": dataset_id,
            "initiated_by": "qa-user",
            "trigger": "baseline",
            "git_commit": "abc1234",
            "top_k": 5,
            "enabled_unit_levels": ["document", "section", "chunk"],
        },
    )

    assert response.status_code == 201
    body = response.json()
    metric_results = {result["metric_name"]: result for result in body["metric_results"]}

    assert body["run"]["status"] == "completed"
    assert set(metric_results) == {
        "recall_at_5",
        "mrr",
        "ndcg_at_5",
        "hit_rate_at_5",
        "refusal_rate",
        "citation_correctness",
    }
    assert metric_results["recall_at_5"]["metric_value"] == pytest.approx(1.0)
    assert metric_results["mrr"]["metric_value"] == pytest.approx(1.0)
    assert metric_results["ndcg_at_5"]["metric_value"] == pytest.approx(1.0)
    assert metric_results["hit_rate_at_5"]["metric_value"] == pytest.approx(1.0)
    assert metric_results["refusal_rate"]["metric_value"] == pytest.approx(0.5)
    assert metric_results["citation_correctness"]["metric_value"] == pytest.approx(1.0)
    assert metric_results["citation_correctness"]["summary"].startswith("Supported 1/2 case(s)")

    assert len(body["retrieval_case_results"]) == 1
    assert body["retrieval_case_results"][0]["first_relevant_rank"] == 1
    assert len(body["answer_case_results"]) == 2
    assert body["answer_result_summary"] == {
        "total_cases": 2,
        "supported_count": 1,
        "refused_count": 1,
        "citation_correct_count": 2,
        "execution_error_count": 0,
        "summary": "Supported 1/2 case(s), refused 1/2, citation-correct 2/2, errors 0.",
    }

    history = client.get(
        "/api/v1/operations/evaluations/runs",
        params={"run_id": body["run"]["run_id"]},
    )
    assert history.status_code == 200
    assert len(history.json()["history"]) == 1
    assert len(history.json()["history"][0]["metric_results"]) == 6


def test_evaluation_executor_keeps_run_history_when_one_case_errors() -> None:
    class BrokenAnswerComposer(RuleBasedAnswerComposer):
        def compose(self, *, query, citations, retrieval_index):  # type: ignore[override]
            raise AnswerComposerUnavailableError("composer offline")

    app = create_app()
    app.state.answer_composer = BrokenAnswerComposer()
    client = TestClient(app)
    document_id, document_version_id = _index_document(
        app,
        source_type="markdown",
        source_key="seed/it/password-reset",
        title="Password Reset Guide",
        version_label="v1",
        department="it",
        classification="internal",
        content="Employees reset passwords through the self service portal.",
    )
    dataset_id = _create_dataset(
        app,
        expected_document_id=document_id,
        expected_document_version_id=document_version_id,
    )

    response = client.post(
        "/api/v1/evaluation/runs/execute",
        json={
            "dataset_id": dataset_id,
            "initiated_by": "qa-user",
            "trigger": "composer-outage",
            "git_commit": "def5678",
            "allow_generation_fallback": False,
        },
    )

    assert response.status_code == 201
    body = response.json()
    metric_results = {result["metric_name"]: result for result in body["metric_results"]}

    assert body["run"]["status"] == "failed"
    assert metric_results["recall_at_5"]["metric_value"] == pytest.approx(1.0)
    assert metric_results["refusal_rate"]["metric_value"] == pytest.approx(0.5)
    assert metric_results["citation_correctness"]["metric_value"] == pytest.approx(0.5)
    assert body["answer_result_summary"]["execution_error_count"] == 1
    assert body["answer_case_results"][0]["execution_error"] == "composer offline"

    history = client.get(
        "/api/v1/operations/evaluations/runs",
        params={"run_id": body["run"]["run_id"]},
    )
    assert history.status_code == 200
    assert len(history.json()["history"]) == 1
    assert len(history.json()["history"][0]["metric_results"]) == 6
