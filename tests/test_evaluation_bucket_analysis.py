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


def test_bucket_analysis_groups_and_filters_persisted_case_results() -> None:
    app = create_app()
    client = TestClient(app)
    hr_document_id, hr_document_version_id = _index_document(
        app,
        source_type="faq-table",
        source_key="seed/hr/benefits-faq",
        title="Benefits FAQ",
        version_label="v1",
        department="hr",
        classification="internal",
        content="Benefits enrollment opens every April.",
    )
    it_document_id, it_document_version_id = _index_document(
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
            name="bucket-analysis-dataset",
            description="Dataset with multiple bucket dimensions.",
            created_by="qa-user",
            source_label="bucket-v1",
            cases=[
                {
                    "question": "When does benefits enrollment open?",
                    "expected_answer": "Benefits enrollment opens every April.",
                    "expected_document_refs": [
                        {
                            "document_id": hr_document_id,
                            "document_version_id": hr_document_version_id,
                        }
                    ],
                    "question_type": "faq",
                    "department": "hr",
                    "classification": "internal",
                    "document_type": "faq-table",
                    "evaluation_mode": "retrieval_generation",
                },
                {
                    "question": "How do employees reset passwords?",
                    "expected_answer": "Employees reset passwords through the self service portal.",
                    "expected_document_refs": [
                        {
                            "document_id": it_document_id,
                            "document_version_id": it_document_version_id,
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

    execution = client.post(
        "/api/v1/evaluation/runs/execute",
        json={
            "dataset_id": dataset.dataset.dataset_id,
            "initiated_by": "qa-user",
            "trigger": "bucket-analysis",
            "git_commit": "abc1234",
        },
    )

    assert execution.status_code == 201
    run_id = execution.json()["run"]["run_id"]

    by_department = client.get(
        "/api/v1/evaluation/analysis/buckets",
        params={"run_id": run_id, "group_by": "department"},
    )

    assert by_department.status_code == 200
    department_body = by_department.json()
    assert department_body["total_case_count"] == 3
    assert [bucket["dimension_value"] for bucket in department_body["buckets"]] == [
        "finance",
        "hr",
        "it",
    ]
    finance_bucket = department_body["buckets"][0]
    assert finance_bucket["metrics"]["case_count"] == 1
    assert finance_bucket["metrics"]["refusal_rate"] == 1.0
    assert finance_bucket["metrics"]["citation_correctness"] == 1.0

    by_document_type = client.get(
        "/api/v1/evaluation/analysis/buckets",
        params={
            "run_id": run_id,
            "group_by": "document_type",
            "question_type": "faq",
        },
    )

    assert by_document_type.status_code == 200
    document_type_body = by_document_type.json()
    assert document_type_body["total_case_count"] == 2
    assert [bucket["dimension_value"] for bucket in document_type_body["buckets"]] == [
        "faq-table",
        "markdown",
    ]
    assert all(bucket["metrics"]["citation_correctness"] == 1.0 for bucket in document_type_body["buckets"])
