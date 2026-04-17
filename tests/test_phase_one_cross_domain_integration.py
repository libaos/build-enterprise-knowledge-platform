from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import EvaluationDatasetDefinition, create_app
from backend.enterprise_knowledge_platform.tracing import TRACE_HEADER


FIXTURE_TIME = datetime(2026, 4, 17, 9, 0, tzinfo=UTC)
SEED_OWNER = {"owner_id": "u-phase-one", "display_name": "Phase One Operator"}
TEST_ENVIRONMENT = "test"
MISSING_FAQ_SOURCE_KEY = "seed/hr/benefits-faq"
HAPPY_TRACE_ID = "phase-one-happy-trace"
REFUSAL_TRACE_ID = "phase-one-refusal-trace"


def _queue_phase_one_document(
    client: TestClient,
    app,
    *,
    seed_document: dict[str, object],
    ordinal: int,
) -> dict[str, object]:
    queued = client.post(
        "/api/v1/ingestion/jobs/manual-upload",
        headers={TRACE_HEADER: f"phase-one-ingest-{ordinal}-queued"},
        json={
            "environment": TEST_ENVIRONMENT,
            "source_type": seed_document["source_type"],
            "source_key": seed_document["source_key"],
            "workflow_kind": "manual_upload",
            "title": seed_document["title"],
            "version_label": seed_document["version_label"],
            "effective_at": FIXTURE_TIME.isoformat(),
            "expires_at": None,
            "owner": SEED_OWNER,
            "department": seed_document["department"],
            "classification": seed_document["classification"],
            "lifecycle_status": "active",
        },
    )
    assert queued.status_code == 202
    job = queued.json()["job"]

    started = client.post(
        f"/api/v1/ingestion/jobs/{job['job_id']}/start",
        headers={TRACE_HEADER: f"phase-one-ingest-{ordinal}-running"},
    )
    succeeded = client.post(
        f"/api/v1/ingestion/jobs/{job['job_id']}/succeed",
        headers={TRACE_HEADER: f"phase-one-ingest-{ordinal}-succeeded"},
        json={"deduplication_status": "unique"},
    )
    assert started.status_code == 200
    assert succeeded.status_code == 200

    document = app.state.ingestion_orchestrator.get_document(
        job["document_id"],
        environment=TEST_ENVIRONMENT,
    )
    version = app.state.ingestion_orchestrator.get_document_version(
        job["document_version_id"],
        environment=TEST_ENVIRONMENT,
    )
    return {
        "job_id": job["job_id"],
        "source_key": seed_document["source_key"],
        "title": seed_document["title"],
        "content": seed_document["content"],
        "document": document.model_dump(mode="json"),
        "version": version.model_dump(mode="json"),
    }


def _build_retrieval_units(client: TestClient, bootstrapped_document: dict[str, object]) -> None:
    response = client.post(
        "/api/v1/retrieval/indexes/build",
        json={
            "environment": TEST_ENVIRONMENT,
            "document": bootstrapped_document["document"],
            "version": bootstrapped_document["version"],
            "sections": [
                {
                    "section_id": "body",
                    "heading": bootstrapped_document["title"],
                    "content": bootstrapped_document["content"],
                }
            ],
            "target_levels": ["document", "section", "chunk"],
        },
    )
    assert response.status_code == 201


def _metric_value(execution_body: dict[str, object], metric_name: str) -> float:
    for metric_result in execution_body["metric_results"]:
        if metric_result["metric_name"] == metric_name:
            return metric_result["metric_value"]
    raise AssertionError(f"Missing metric result '{metric_name}'.")


def test_phase_one_cross_domain_integration_tracks_repairs_history_and_follow_up_gap() -> None:
    app = create_app()
    client = TestClient(app)

    acceptance = client.get("/api/v1/evaluation/acceptance/phase-one")
    assert acceptance.status_code == 200
    assert [stage["capability"] for stage in acceptance.json()["phase_sequence"]] == [
        "platform_foundation",
        "knowledge_ingestion",
        "retrieval",
        "answer",
        "operations",
        "evaluation",
    ]

    seed_response = client.get("/api/v1/evaluation/seeds/phase-one")
    assert seed_response.status_code == 200
    seed_bundle = seed_response.json()

    bootstrapped_documents: dict[str, dict[str, object]] = {}
    for ordinal, seed_document in enumerate(seed_bundle["documents"], start=1):
        bootstrapped = _queue_phase_one_document(
            client,
            app,
            seed_document=seed_document,
            ordinal=ordinal,
        )
        bootstrapped_documents[bootstrapped["source_key"]] = bootstrapped
        # Leave one FAQ document without retrieval units to create a retrieval-layer repair path.
        if bootstrapped["source_key"] != MISSING_FAQ_SOURCE_KEY:
            _build_retrieval_units(client, bootstrapped)

    documents_in_test = client.get("/api/v1/operations/documents", params={"environment": TEST_ENVIRONMENT})
    documents_in_dev = client.get("/api/v1/operations/documents", params={"environment": "dev"})
    indexes_before_repair = client.get("/api/v1/operations/indexes", params={"environment": TEST_ENVIRONMENT})

    assert documents_in_test.status_code == 200
    assert len(documents_in_test.json()["documents"]) == 4
    assert documents_in_dev.status_code == 200
    assert documents_in_dev.json()["documents"] == []
    assert indexes_before_repair.status_code == 200
    assert len(indexes_before_repair.json()["indexes"]) == 3

    happy_answer = client.post(
        "/api/v1/answer/retrieval-generation",
        json={
            "trace_id": HAPPY_TRACE_ID,
            "query": "What can employees do in the self service portal?",
            "environment": TEST_ENVIRONMENT,
            "enabled_unit_levels": ["document", "section", "chunk"],
            "top_k": 3,
            "rerank_provider": "rule_based",
            "allow_rerank_fallback": True,
            "allow_generation_fallback": True,
        },
    )
    assert happy_answer.status_code == 200
    happy_body = happy_answer.json()
    assert happy_body["answer_supported"] is True
    assert happy_body["answer_style"] == "product_overview"
    assert happy_body["citations"]

    happy_trace = client.get(f"/api/v1/operations/traces/query/{HAPPY_TRACE_ID}")
    assert happy_trace.status_code == 200
    happy_trace_record = happy_trace.json()["record"]
    assert happy_trace_record["retrieved_candidates"]
    assert happy_trace_record["reranked_candidates"]
    assert happy_trace_record["response"]["trace"]["trace_id"] == HAPPY_TRACE_ID

    refusal_answer = client.post(
        "/api/v1/answer/retrieval-generation",
        json={
            "trace_id": REFUSAL_TRACE_ID,
            "query": "Share the payroll cutoff schedule for next month.",
            "environment": TEST_ENVIRONMENT,
            "enabled_unit_levels": ["document", "section", "chunk"],
            "top_k": 3,
            "rerank_provider": "rule_based",
            "allow_rerank_fallback": True,
            "allow_generation_fallback": True,
            "safety_policy": {
                "minimum_retrieval_confidence": 0.15,
                "minimum_generation_confidence": 0.2,
                "permitted_departments": ["hr", "it", "security"],
                "permitted_classifications": ["internal"],
            },
        },
    )
    assert refusal_answer.status_code == 200
    refusal_body = refusal_answer.json()
    assert refusal_body["answer_supported"] is False
    assert "authorized knowledge scope" in refusal_body["refusal_reason"].lower()
    assert refusal_body["citations"] == []

    refusal_trace = client.get(f"/api/v1/operations/traces/query/{REFUSAL_TRACE_ID}")
    assert refusal_trace.status_code == 200
    refusal_trace_record = refusal_trace.json()["record"]
    assert refusal_trace_record["retrieved_candidates"]
    assert refusal_trace_record["reranked_candidates"]
    assert refusal_trace_record["response"]["citations"] == []
    assert "authorized knowledge scope" in refusal_trace_record["response"]["refusal_reason"].lower()

    ingestion_trace = client.get(
        f"/api/v1/operations/traces/ingestion/{bootstrapped_documents[MISSING_FAQ_SOURCE_KEY]['job_id']}"
    )
    assert ingestion_trace.status_code == 200
    assert [event["status"] for event in ingestion_trace.json()["record"]["events"]] == [
        "queued",
        "running",
        "succeeded",
    ]

    dataset_snapshot = app.state.evaluation_store.create_dataset(
        EvaluationDatasetDefinition.model_validate(seed_bundle["evaluation_dataset"])
    )
    baseline_run = client.post(
        "/api/v1/evaluation/runs/execute",
        json={
            "dataset_id": dataset_snapshot.dataset.dataset_id,
            "initiated_by": "phase-one-operator",
            "trigger": "baseline",
            "git_commit": "abc1234",
            "top_k": 5,
            "enabled_unit_levels": ["document", "section", "chunk"],
            "persist_bad_cases": True,
        },
    )
    assert baseline_run.status_code == 201
    baseline_body = baseline_run.json()
    baseline_run_id = baseline_body["run"]["run_id"]
    assert baseline_body["run"]["status"] == "completed"
    assert _metric_value(baseline_body, "recall_at_5") == pytest.approx(0.75)
    assert {"faq", "refusal"}.issubset(
        {bad_case["question_type"] for bad_case in baseline_body["persisted_bad_cases"]}
    )

    baseline_bad_cases = client.get(
        "/api/v1/operations/bad-cases",
        params={"originating_run_id": baseline_run_id},
    )
    assert baseline_bad_cases.status_code == 200
    bad_cases_by_question_type = {
        bad_case["question_type"]: bad_case
        for bad_case in baseline_bad_cases.json()["bad_cases"]
    }
    assert {"faq", "refusal"}.issubset(bad_cases_by_question_type)

    faq_bad_case = bad_cases_by_question_type["faq"]
    faq_attribution = client.get(
        f"/api/v1/evaluation/bad-cases/{faq_bad_case['bad_case_id']}/attribution"
    )
    assert faq_attribution.status_code == 200
    assert faq_attribution.json()["retrieval_issue_detected"] is True

    _build_retrieval_units(client, bootstrapped_documents[MISSING_FAQ_SOURCE_KEY])

    indexes_after_repair = client.get("/api/v1/operations/indexes", params={"environment": TEST_ENVIRONMENT})
    assert indexes_after_repair.status_code == 200
    assert len(indexes_after_repair.json()["indexes"]) == 4

    faq_replay = client.post(
        f"/api/v1/evaluation/bad-cases/{faq_bad_case['bad_case_id']}/replays",
        json={"replayed_by": "phase-one-operator", "git_commit": "def5678"},
    )
    assert faq_replay.status_code == 201
    faq_replay_body = faq_replay.json()["replay"]
    assert faq_replay_body["comparison_outcome"] == "improved"
    assert faq_replay_body["baseline_score"] == 0
    assert faq_replay_body["replay_score"] == 1

    faq_replay_history = client.get(
        f"/api/v1/evaluation/bad-cases/{faq_bad_case['bad_case_id']}/replays"
    )
    assert faq_replay_history.status_code == 200
    assert len(faq_replay_history.json()["replays"]) == 1

    repaired_run = client.post(
        "/api/v1/evaluation/runs/execute",
        json={
            "dataset_id": dataset_snapshot.dataset.dataset_id,
            "initiated_by": "phase-one-operator",
            "trigger": "retrieval-repair",
            "git_commit": "def5678",
            "top_k": 5,
            "enabled_unit_levels": ["document", "section", "chunk"],
            "persist_bad_cases": True,
        },
    )
    assert repaired_run.status_code == 201
    repaired_body = repaired_run.json()
    repaired_run_id = repaired_body["run"]["run_id"]
    assert repaired_run_id != baseline_run_id
    assert _metric_value(repaired_body, "recall_at_5") == pytest.approx(1.0)
    assert _metric_value(repaired_body, "recall_at_5") > _metric_value(baseline_body, "recall_at_5")

    evaluation_history = client.get("/api/v1/operations/evaluations/runs")
    assert evaluation_history.status_code == 200
    history_by_run_id = {
        item["run"]["run_id"]: item
        for item in evaluation_history.json()["history"]
    }
    assert {baseline_run_id, repaired_run_id}.issubset(history_by_run_id)
    assert len(history_by_run_id[baseline_run_id]["metric_results"]) == 6
    assert len(history_by_run_id[repaired_run_id]["metric_results"]) == 6
