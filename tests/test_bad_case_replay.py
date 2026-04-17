from datetime import UTC, datetime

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
    RetrievalIndexStore,
    RetrievalSourceSection,
)
from backend.enterprise_knowledge_platform.settings import DeploymentEnvironment


FIXTURE_TIME = datetime(2026, 4, 17, 9, 0, tzinfo=UTC)


class BrokenAnswerComposer(RuleBasedAnswerComposer):
    def compose(self, *, query, citations, retrieval_index):  # type: ignore[override]
        raise AnswerComposerUnavailableError("composer offline")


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


def test_evaluation_execution_can_persist_bad_case_and_replay_to_improved() -> None:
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
    dataset = app.state.evaluation_store.create_dataset(
        EvaluationDatasetDefinition(
            environment="test",
            name="bad-case-source-dataset",
            description="Dataset that intentionally creates one replayable bad case.",
            created_by="qa-user",
            source_label="bad-case-source-v1",
            cases=[
                {
                    "question": "How do employees reset passwords?",
                    "expected_answer": "Employees reset passwords through the self service portal.",
                    "expected_document_refs": [
                        {
                            "document_id": document_id,
                            "document_version_id": document_version_id,
                        }
                    ],
                    "question_type": "faq",
                    "department": "it",
                    "classification": "internal",
                    "document_type": "markdown",
                    "evaluation_mode": "retrieval_generation",
                }
            ],
        )
    )

    execution = client.post(
        "/api/v1/evaluation/runs/execute",
        json={
            "dataset_id": dataset.dataset.dataset_id,
            "initiated_by": "qa-user",
            "trigger": "persist-bad-case",
            "git_commit": "abc1234",
            "allow_generation_fallback": False,
            "persist_bad_cases": True,
        },
    )

    assert execution.status_code == 201
    execution_body = execution.json()
    assert execution_body["run"]["status"] == "failed"
    assert len(execution_body["persisted_bad_cases"]) == 1
    bad_case = execution_body["persisted_bad_cases"][0]
    assert bad_case["originating_run_id"] == execution_body["run"]["run_id"]
    assert bad_case["execution_error"] == "composer offline"
    assert bad_case["answer_supported"] is False
    assert bad_case["enabled_unit_levels"] == ["section", "chunk", "document"]

    app.state.answer_composer = RuleBasedAnswerComposer()
    replay = client.post(
        f"/api/v1/evaluation/bad-cases/{bad_case['bad_case_id']}/replays",
        json={"replayed_by": "qa-user", "git_commit": "def5678"},
    )

    assert replay.status_code == 201
    replay_body = replay.json()
    assert replay_body["replay"]["replay_status"] == "succeeded"
    assert replay_body["replay"]["comparison_outcome"] == "improved"
    assert replay_body["replay"]["baseline_score"] == 0
    assert replay_body["replay"]["replay_score"] == 2

    replay_history = client.get(f"/api/v1/evaluation/bad-cases/{bad_case['bad_case_id']}/replays")
    assert replay_history.status_code == 200
    assert len(replay_history.json()["replays"]) == 1


def test_bad_case_replay_can_degrade_and_persist_failed_replays_without_mutating_original() -> None:
    app = create_app()
    client = TestClient(app)
    expected_document_id, expected_document_version_id = _index_document(
        app,
        source_type="markdown",
        source_key="seed/it/password-reset",
        title="Password Reset Guide",
        version_label="v1",
        department="it",
        classification="internal",
        content="Employees reset passwords through the self service portal.",
    )
    wrong_document_id, wrong_document_version_id = _index_document(
        app,
        source_type="markdown",
        source_key="seed/it/outdated-helpdesk",
        title="Outdated Help Desk Flow",
        version_label="v1",
        department="it",
        classification="internal",
        content="Employees must call the help desk for all password resets.",
    )

    created = client.post(
        "/api/v1/evaluation/bad-cases",
        json={
            "environment": "test",
            "trace_id": "trace-bad-case-001",
            "retrieval_trace_id": "trace-bad-case-001",
            "question": "How do employees reset passwords?",
            "expected_answer": "Employees reset passwords through the self service portal.",
            "actual_answer_summary": "The answer cited the outdated help desk flow.",
            "expected_document_refs": [
                {
                    "document_id": expected_document_id,
                    "document_version_id": expected_document_version_id,
                }
            ],
            "actual_citation_refs": [
                {
                    "document_id": wrong_document_id,
                    "document_version_id": wrong_document_version_id,
                }
            ],
            "created_by": "ops-user",
            "evaluation_mode": "retrieval_generation",
            "top_k": 5,
            "enabled_unit_levels": ["document", "section", "chunk"],
            "rerank_provider": "rule_based",
            "allow_rerank_fallback": True,
            "allow_generation_fallback": False,
            "answer_supported": True,
            "refusal_observed": False,
            "document_type": "markdown",
            "department": "it",
            "classification": "internal",
            "question_type": "faq",
        },
    )

    assert created.status_code == 201
    bad_case_id = created.json()["bad_case_id"]

    app.state.retrieval_index = RetrievalIndexStore()
    degraded = client.post(
        f"/api/v1/evaluation/bad-cases/{bad_case_id}/replays",
        json={"replayed_by": "ops-user", "git_commit": "1111111"},
    )

    assert degraded.status_code == 201
    degraded_body = degraded.json()
    assert degraded_body["replay"]["replay_status"] == "succeeded"
    assert degraded_body["replay"]["comparison_outcome"] == "degraded"
    assert degraded_body["replay"]["baseline_score"] == 1
    assert degraded_body["replay"]["replay_score"] == 0

    _index_document(
        app,
        source_type="markdown",
        source_key="seed/it/password-reset",
        title="Password Reset Guide",
        version_label="v1",
        department="it",
        classification="internal",
        content="Employees reset passwords through the self service portal.",
    )
    app.state.answer_composer = BrokenAnswerComposer()
    failed = client.post(
        f"/api/v1/evaluation/bad-cases/{bad_case_id}/replays",
        json={"replayed_by": "ops-user", "git_commit": "2222222"},
    )

    assert failed.status_code == 201
    failed_body = failed.json()
    assert failed_body["replay"]["replay_status"] == "failed"
    assert failed_body["replay"]["comparison_outcome"] is None
    assert failed_body["replay"]["execution_error"] == "composer offline"

    replay_history = client.get(f"/api/v1/evaluation/bad-cases/{bad_case_id}/replays")
    assert replay_history.status_code == 200
    assert len(replay_history.json()["replays"]) == 2
    assert replay_history.json()["bad_case"]["actual_answer_summary"] == "The answer cited the outdated help desk flow."
