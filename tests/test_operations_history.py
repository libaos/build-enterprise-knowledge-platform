from datetime import UTC, datetime

from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import (
    BadCaseFailureOrigin,
    BadCaseRegistration,
    EvaluationDatasetDefinition,
    EvaluationMetricCategory,
    EvaluationMetricResultInput,
    EvaluationRunRegistration,
    canonical_document_id,
    canonical_document_version_id,
    create_app,
)
from backend.enterprise_knowledge_platform.document_models import DocumentReference
from backend.enterprise_knowledge_platform.tracing import TRACE_HEADER


def build_manual_upload_payload() -> dict[str, object]:
    return {
        "environment": "dev",
        "source_type": "markdown",
        "source_key": "kb/security/password-policy",
        "workflow_kind": "manual_upload",
        "title": "Password Policy",
        "version_label": "v1",
        "effective_at": datetime(2026, 4, 1, 9, 0, tzinfo=UTC).isoformat(),
        "expires_at": None,
        "owner": {"owner_id": "u-111", "display_name": "Grace Hopper"},
        "department": "security",
        "classification": "internal",
        "lifecycle_status": "active",
    }


def build_index_request() -> dict[str, object]:
    document_id = canonical_document_id(
        source_type="markdown",
        source_key="kb/security/password-policy",
    )
    document_version_id = canonical_document_version_id(
        document_id=document_id,
        version_label="v1",
    )
    return {
        "environment": "dev",
        "document": {
            "document_id": document_id,
            "title": "Password Policy",
            "source_type": "markdown",
            "source_key": "kb/security/password-policy",
            "owner": {"owner_id": "u-111", "display_name": "Grace Hopper"},
            "department": "security",
            "classification": "internal",
            "lifecycle_status": "active",
            "current_version_id": document_version_id,
        },
        "version": {
            "document_id": document_id,
            "document_version_id": document_version_id,
            "version_label": "v1",
            "effective_at": datetime(2026, 4, 1, 9, 0, tzinfo=UTC).isoformat(),
            "expires_at": None,
            "owner": {"owner_id": "u-111", "display_name": "Grace Hopper"},
            "department": "security",
            "classification": "internal",
            "source_type": "markdown",
            "lifecycle_status": "active",
        },
        "sections": [
            {
                "section_id": "body",
                "heading": "Password Reset",
                "content": "Employees reset passwords through the self service portal.",
            }
        ],
        "target_levels": ["document", "section"],
    }


def build_expected_reference() -> DocumentReference:
    return DocumentReference(
        document_id="doc_0123456789abcdef",
        document_version_id="doc_0123456789abcdef@v1",
    )


def test_operations_history_exposes_persisted_query_and_ingestion_traces() -> None:
    client = TestClient(create_app())
    queued_job = client.post(
        "/api/v1/ingestion/jobs/manual-upload",
        headers={TRACE_HEADER: "trace-ingest-queued"},
        json=build_manual_upload_payload(),
    ).json()["job"]
    client.post(
        f"/api/v1/ingestion/jobs/{queued_job['job_id']}/start",
        headers={TRACE_HEADER: "trace-ingest-running"},
    )
    client.post(
        f"/api/v1/ingestion/jobs/{queued_job['job_id']}/succeed",
        headers={TRACE_HEADER: "trace-ingest-succeeded"},
        json={"deduplication_status": "unique"},
    )
    client.post("/api/v1/retrieval/indexes/build", json=build_index_request())

    answer = client.post(
        "/api/v1/answer/retrieval-generation",
        json={
            "trace_id": "trace-query-001",
            "query": "password self service portal",
            "environment": "dev",
            "enabled_unit_levels": ["document", "section"],
            "top_k": 5,
        },
    )

    assert answer.status_code == 200
    query_trace = client.get("/api/v1/operations/traces/query/trace-query-001")
    ingestion_trace = client.get(f"/api/v1/operations/traces/ingestion/{queued_job['job_id']}")

    assert query_trace.status_code == 200
    query_body = query_trace.json()["record"]
    assert query_body["trace_id"] == "trace-query-001"
    assert query_body["query"] == "password self service portal"
    assert query_body["retrieved_candidates"]
    assert query_body["reranked_candidates"]
    assert query_body["response"]["trace"]["trace_id"] == "trace-query-001"
    assert query_body["response"]["citations"]

    assert ingestion_trace.status_code == 200
    ingestion_body = ingestion_trace.json()["record"]
    assert ingestion_body["job"]["job_id"] == queued_job["job_id"]
    assert [event["status"] for event in ingestion_body["events"]] == [
        "queued",
        "running",
        "succeeded",
    ]
    assert [event["trace_id"] for event in ingestion_body["events"]] == [
        "trace-ingest-queued",
        "trace-ingest-running",
        "trace-ingest-succeeded",
    ]


def test_operations_history_exposes_persisted_bad_cases_and_evaluation_runs() -> None:
    app = create_app()
    client = TestClient(app)
    evaluation_store = app.state.evaluation_store
    dataset_snapshot = evaluation_store.create_dataset(
        EvaluationDatasetDefinition(
            environment="test",
            name="seed-eval-dataset",
            description="Representative evaluation cases.",
            created_by="qa-user",
            source_label="seed-v1",
            cases=[
                {
                    "question": "How do employees reset passwords?",
                    "expected_answer": "Employees use the self service portal.",
                    "expected_document_refs": [build_expected_reference()],
                    "question_type": "faq",
                    "department": "security",
                    "classification": "internal",
                    "document_type": "markdown",
                    "evaluation_mode": "retrieval_generation",
                }
            ],
        )
    )
    run = evaluation_store.create_run(
        EvaluationRunRegistration(
            dataset_id=dataset_snapshot.dataset.dataset_id,
            environment="test",
            initiated_by="qa-user",
            trigger="baseline",
            git_commit="abc1234",
            retrieval_config_fingerprint="ret-config-v1",
            answer_config_fingerprint="answer-config-v1",
        )
    )
    metric_result = evaluation_store.record_metric_result(
        run_id=run.run_id,
        payload=EvaluationMetricResultInput(
            metric_name="recall_at_5",
            metric_category=EvaluationMetricCategory.RETRIEVAL,
            metric_value=1.0,
            sample_size=dataset_snapshot.dataset.case_count,
            summary="Representative retrieval quality snapshot.",
        ),
    )
    bad_case = evaluation_store.record_bad_case(
        BadCaseRegistration(
            environment="test",
            trace_id="trace-bad-case-001",
            retrieval_trace_id="trace-bad-case-001",
            question="How do employees reset passwords?",
            expected_answer="Employees use the self service portal.",
            actual_answer_summary="The answer cited an outdated help desk process.",
            expected_document_refs=[build_expected_reference()],
            created_by="ops-user",
            failure_origin_hint=BadCaseFailureOrigin.RETRIEVAL,
            dataset_id=dataset_snapshot.dataset.dataset_id,
            dataset_case_id=dataset_snapshot.cases[0].dataset_case_id,
            originating_run_id=run.run_id,
            department="security",
            classification="internal",
            document_type="markdown",
            question_type="faq",
        )
    )

    evaluation_history = client.get(
        "/api/v1/operations/evaluations/runs",
        params={"run_id": run.run_id},
    )
    bad_cases = client.get(
        "/api/v1/operations/bad-cases",
        params={"originating_run_id": run.run_id},
    )

    assert evaluation_history.status_code == 200
    history = evaluation_history.json()["history"]
    assert len(history) == 1
    assert history[0]["run"]["run_id"] == run.run_id
    assert history[0]["metric_results"][0]["metric_result_id"] == metric_result.metric_result_id

    assert bad_cases.status_code == 200
    bad_case_records = bad_cases.json()["bad_cases"]
    assert len(bad_case_records) == 1
    assert bad_case_records[0]["bad_case_id"] == bad_case.bad_case_id
    assert bad_case_records[0]["originating_run_id"] == run.run_id
