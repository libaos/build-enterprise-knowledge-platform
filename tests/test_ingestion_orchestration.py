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


def build_incremental_change(
    *,
    document_source_key: str,
    title: str,
    version_label: str,
    effective_at: str | None = None,
) -> dict[str, object]:
    payload = build_manual_upload_payload()
    return {
        "document_source_key": document_source_key,
        "title": title,
        "version_label": version_label,
        "effective_at": effective_at or payload["effective_at"],
        "expires_at": payload["expires_at"],
        "owner": payload["owner"],
        "department": payload["department"],
        "classification": payload["classification"],
        "lifecycle_status": payload["lifecycle_status"],
    }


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


def test_directory_registrations_and_incremental_sync_only_queue_new_or_changed_documents() -> None:
    client = TestClient(create_app())
    registration = client.post(
        "/api/v1/ingestion/sources/directory-sync",
        json={
            "environment": "dev",
            "source_type": "internal-wiki",
            "source_key": "wiki/security",
            "sync_cursor": "scan-000",
        },
    )

    assert registration.status_code == 201
    registered_source = registration.json()["source"]
    source_id = registered_source["source"]["source_id"]
    assert registered_source["source"]["workflow_kind"] == "directory_sync"
    assert registered_source["sync_cursor"] == "scan-000"

    first_sync = client.post(
        f"/api/v1/ingestion/sources/{source_id}/incremental-sync",
        json={
            "sync_cursor": "scan-001",
            "changes": [
                build_incremental_change(
                    document_source_key="wiki/security/password-policy.md",
                    title="Password Policy",
                    version_label="v1",
                )
            ],
        },
    )

    assert first_sync.status_code == 202
    first_job = first_sync.json()["jobs"][0]
    client.post(f"/api/v1/ingestion/jobs/{first_job['job_id']}/start")
    client.post(f"/api/v1/ingestion/jobs/{first_job['job_id']}/succeed", json={"deduplication_status": "unique"})

    second_sync = client.post(
        f"/api/v1/ingestion/sources/{source_id}/incremental-sync",
        json={
            "sync_cursor": "scan-002",
            "changes": [
                build_incremental_change(
                    document_source_key="wiki/security/password-policy.md",
                    title="Password Policy",
                    version_label="v1",
                ),
                build_incremental_change(
                    document_source_key="wiki/security/vpn-access.md",
                    title="VPN Access",
                    version_label="v1",
                ),
            ],
        },
    )

    assert second_sync.status_code == 202
    second_body = second_sync.json()
    assert len(second_body["jobs"]) == 1
    assert second_body["skipped_document_source_keys"] == ["wiki/security/password-policy.md"]
    assert second_body["source"]["sync_cursor"] == "scan-002"

    third_sync = client.post(
        f"/api/v1/ingestion/sources/{source_id}/incremental-sync",
        json={
            "sync_cursor": "scan-003",
            "changes": [
                build_incremental_change(
                    document_source_key="wiki/security/password-policy.md",
                    title="Password Policy",
                    version_label="v2",
                )
            ],
        },
    )

    assert third_sync.status_code == 202
    assert len(third_sync.json()["jobs"]) == 1

    jobs = client.get("/api/v1/ingestion/jobs").json()["jobs"]

    assert len(jobs) == 3
    assert {job["source_id"] for job in jobs} == {source_id}
    assert {job["workflow_kind"] for job in jobs} == {"incremental_sync"}


def test_scheduled_sync_registrations_remain_environment_isolated() -> None:
    client = TestClient(create_app())
    dev_registration = client.post(
        "/api/v1/ingestion/sources/scheduled-sync",
        json={
            "environment": "dev",
            "source_type": "internal-wiki",
            "source_key": "wiki/hr",
            "schedule": "0 * * * *",
        },
    )
    test_registration = client.post(
        "/api/v1/ingestion/sources/scheduled-sync",
        json={
            "environment": "test",
            "source_type": "internal-wiki",
            "source_key": "wiki/hr",
            "schedule": "0 * * * *",
        },
    )

    assert dev_registration.status_code == 201
    assert test_registration.status_code == 201
    dev_source_id = dev_registration.json()["source"]["source"]["source_id"]
    test_source_id = test_registration.json()["source"]["source"]["source_id"]
    assert dev_source_id != test_source_id

    listed_sources = client.get("/api/v1/ingestion/sources")

    assert listed_sources.status_code == 200
    sources = listed_sources.json()["sources"]
    assert {source["source"]["source_id"] for source in sources} == {dev_source_id, test_source_id}
    assert {source["source"]["workflow_kind"] for source in sources} == {"scheduled_sync"}

    sync_response = client.post(
        f"/api/v1/ingestion/sources/{test_source_id}/incremental-sync",
        json={
            "sync_cursor": "sync-001",
            "changes": [
                build_incremental_change(
                    document_source_key="wiki/hr/benefits.md",
                    title="Benefits",
                    version_label="v1",
                )
            ],
        },
    )

    assert sync_response.status_code == 202
    queued_job = sync_response.json()["jobs"][0]
    assert queued_job["environment"] == "test"

    sources_after_sync = {
        source["source"]["source_id"]: source
        for source in client.get("/api/v1/ingestion/sources").json()["sources"]
    }

    assert sources_after_sync[dev_source_id]["sync_cursor"] is None
    assert sources_after_sync[test_source_id]["sync_cursor"] == "sync-001"
    assert sources_after_sync[test_source_id]["schedule"] == "0 * * * *"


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
