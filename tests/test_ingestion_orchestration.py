from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import create_app


def build_manual_upload_payload() -> dict[str, object]:
    return {
        "environment": "dev",
        "source_type": "markdown",
        "source_key": "kb/security/password-policy",
        "workflow_kind": "manual_upload",
        "title": "Password Policy",
        "version_label": "2026-Q2",
        "effective_at": datetime(2024, 1, 1, 9, 0, tzinfo=UTC).isoformat(),
        "expires_at": None,
        "owner": {"owner_id": "u-789", "display_name": "Katherine Johnson"},
        "department": "security",
        "classification": "restricted",
        "lifecycle_status": "active",
    }


def build_variant_payload(
    *,
    version_label: str,
    lifecycle_status: str = "active",
    effective_at: str | None = None,
    expires_at: str | None = None,
) -> dict[str, object]:
    payload = build_manual_upload_payload()
    payload["version_label"] = version_label
    payload["lifecycle_status"] = lifecycle_status
    if effective_at is not None:
        payload["effective_at"] = effective_at
    if expires_at is not None:
        payload["expires_at"] = expires_at
    return payload


def test_manual_upload_creates_a_queryable_queued_job() -> None:
    client = TestClient(create_app())

    response = client.post("/api/v1/ingestion/jobs/manual-upload", json=build_manual_upload_payload())

    assert response.status_code == 202
    job = response.json()["job"]
    assert job["status"] == "queued"
    assert job["retry_count"] == 0
    assert job["failure_reason"] is None
    assert job["started_at"] is None
    assert job["completed_at"] is None

    lookup = client.get(f"/api/v1/ingestion/jobs/{job['job_id']}")

    assert lookup.status_code == 200
    assert lookup.json()["job"]["job_id"] == job["job_id"]


@pytest.mark.parametrize(
    "failure_reason",
    [
        "parse failure: malformed markdown front matter",
        "network failure: source endpoint timed out",
        "downstream index failure: vector write rejected",
    ],
)
def test_failed_jobs_capture_failure_reasons_and_preserve_retry_history(failure_reason: str) -> None:
    client = TestClient(create_app())
    queued_job = client.post("/api/v1/ingestion/jobs/manual-upload", json=build_manual_upload_payload()).json()["job"]

    started = client.post(f"/api/v1/ingestion/jobs/{queued_job['job_id']}/start")
    assert started.status_code == 200
    assert started.json()["job"]["status"] == "running"

    failed = client.post(
        f"/api/v1/ingestion/jobs/{queued_job['job_id']}/fail",
        json={"reason": failure_reason, "deduplication_status": "not_checked"},
    )

    assert failed.status_code == 200
    failed_job = failed.json()["job"]
    assert failed_job["status"] == "failed"
    assert failed_job["failure_reason"] == failure_reason

    retried = client.post(
        f"/api/v1/ingestion/jobs/{queued_job['job_id']}/retry",
        json={"reason": f"retry after {failure_reason}"},
    )

    assert retried.status_code == 200
    retried_job = retried.json()["job"]
    assert retried_job["status"] == "retried"
    assert retried_job["retry_count"] == 1
    assert retried_job["previous_job_id"] == queued_job["job_id"]
    assert retried_job["document_id"] == queued_job["document_id"]
    assert retried_job["document_version_id"] == queued_job["document_version_id"]

    job_history = client.get("/api/v1/ingestion/jobs").json()["jobs"]

    assert len(job_history) == 2
    assert {job["job_id"] for job in job_history} == {queued_job["job_id"], retried_job["job_id"]}


def test_successful_jobs_record_deduplication_status() -> None:
    client = TestClient(create_app())
    queued_job = client.post("/api/v1/ingestion/jobs/manual-upload", json=build_manual_upload_payload()).json()["job"]
    client.post(f"/api/v1/ingestion/jobs/{queued_job['job_id']}/start")

    succeeded = client.post(
        f"/api/v1/ingestion/jobs/{queued_job['job_id']}/succeed",
        json={"deduplication_status": "duplicate"},
    )

    assert succeeded.status_code == 200
    job = succeeded.json()["job"]
    assert job["status"] == "succeeded"
    assert job["deduplication_status"] == "duplicate"


def test_only_succeeded_active_versions_are_exposed_for_consumption() -> None:
    client = TestClient(create_app())
    active_job = client.post(
        "/api/v1/ingestion/jobs/manual-upload",
        json=build_variant_payload(version_label="v2"),
    ).json()["job"]
    expired_job = client.post(
        "/api/v1/ingestion/jobs/manual-upload",
        json=build_variant_payload(
            version_label="v1",
            effective_at=datetime(2026, 4, 1, 9, 0, tzinfo=UTC).isoformat(),
            expires_at=datetime(2026, 4, 10, 9, 0, tzinfo=UTC).isoformat(),
        ),
    ).json()["job"]
    retired_job = client.post(
        "/api/v1/ingestion/jobs/manual-upload",
        json=build_variant_payload(version_label="v3", lifecycle_status="retired"),
    ).json()["job"]

    for job_id in (active_job["job_id"], expired_job["job_id"], retired_job["job_id"]):
        client.post(f"/api/v1/ingestion/jobs/{job_id}/start")
        client.post(f"/api/v1/ingestion/jobs/{job_id}/succeed", json={"deduplication_status": "unique"})

    active_versions = client.get("/api/v1/ingestion/versions/active").json()["versions"]

    assert len(active_versions) == 1
    assert active_versions[0]["version_label"] == "v2"


def test_duplicate_submissions_are_marked_and_do_not_create_extra_active_versions() -> None:
    client = TestClient(create_app())
    first_job = client.post("/api/v1/ingestion/jobs/manual-upload", json=build_manual_upload_payload()).json()["job"]
    client.post(f"/api/v1/ingestion/jobs/{first_job['job_id']}/start")
    client.post(f"/api/v1/ingestion/jobs/{first_job['job_id']}/succeed", json={"deduplication_status": "unique"})

    duplicate_job = client.post("/api/v1/ingestion/jobs/manual-upload", json=build_manual_upload_payload()).json()["job"]

    assert duplicate_job["deduplication_status"] == "duplicate"
    client.post(f"/api/v1/ingestion/jobs/{duplicate_job['job_id']}/start")
    client.post(f"/api/v1/ingestion/jobs/{duplicate_job['job_id']}/succeed", json={"deduplication_status": "duplicate"})

    active_versions = client.get("/api/v1/ingestion/versions/active").json()["versions"]
    jobs = client.get("/api/v1/ingestion/jobs").json()["jobs"]

    assert len(active_versions) == 1
    assert len(jobs) == 2
    assert {job["deduplication_status"] for job in jobs} == {"unique", "duplicate"}


def test_invalid_state_transitions_return_conflicts_in_the_shared_error_envelope() -> None:
    client = TestClient(create_app())
    queued_job = client.post("/api/v1/ingestion/jobs/manual-upload", json=build_manual_upload_payload()).json()["job"]

    invalid = client.post(
        f"/api/v1/ingestion/jobs/{queued_job['job_id']}/retry",
        json={"reason": "cannot retry a queued job"},
    )

    assert invalid.status_code == 409
    body = invalid.json()["error"]
    assert body["code"] == "http_error"
    assert "Cannot transition ingestion job" in body["message"]
