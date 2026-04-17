from datetime import UTC, datetime

from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import (
    AppSettings,
    canonical_document_id,
    canonical_document_version_id,
    create_app,
)


def build_manual_upload_payload(
    *,
    environment: str = "dev",
    source_key: str = "kb/security/password-policy",
    title: str = "Password Policy",
    version_label: str = "v1",
) -> dict[str, object]:
    return {
        "environment": environment,
        "source_type": "markdown",
        "source_key": source_key,
        "workflow_kind": "manual_upload",
        "title": title,
        "version_label": version_label,
        "effective_at": datetime(2026, 4, 1, 9, 0, tzinfo=UTC).isoformat(),
        "expires_at": None,
        "owner": {"owner_id": "u-111", "display_name": "Grace Hopper"},
        "department": "security",
        "classification": "internal",
        "lifecycle_status": "active",
    }


def build_index_request(
    *,
    environment: str = "dev",
    source_key: str,
    title: str,
    version_label: str,
    current_version_label: str,
    content: str,
) -> dict[str, object]:
    document_id = canonical_document_id(source_type="markdown", source_key=source_key)
    document_version_id = canonical_document_version_id(
        document_id=document_id,
        version_label=version_label,
    )
    current_version_id = canonical_document_version_id(
        document_id=document_id,
        version_label=current_version_label,
    )
    return {
        "environment": environment,
        "document": {
            "document_id": document_id,
            "title": title,
            "source_type": "markdown",
            "source_key": source_key,
            "owner": {"owner_id": "u-111", "display_name": "Grace Hopper"},
            "department": "security",
            "classification": "internal",
            "lifecycle_status": "active",
            "current_version_id": current_version_id,
        },
        "version": {
            "document_id": document_id,
            "document_version_id": document_version_id,
            "version_label": version_label,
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
                "heading": title,
                "content": content,
            }
        ],
        "target_levels": ["document", "section"],
    }


def register_directory_source(client: TestClient, *, source_key: str) -> str:
    response = client.post(
        "/api/v1/ingestion/sources/directory-sync",
        json={
            "environment": "dev",
            "source_type": "internal-wiki",
            "source_key": source_key,
            "sync_cursor": "scan-000",
        },
    )
    assert response.status_code == 201
    return response.json()["source"]["source"]["source_id"]


def queue_incremental_job(
    client: TestClient,
    *,
    source_id: str,
    document_source_key: str,
    title: str,
    version_label: str,
    sync_cursor: str,
) -> dict[str, object]:
    response = client.post(
        f"/api/v1/ingestion/sources/{source_id}/incremental-sync",
        json={
            "sync_cursor": sync_cursor,
            "changes": [
                {
                    "document_source_key": document_source_key,
                    "title": title,
                    "version_label": version_label,
                    "effective_at": datetime(2026, 4, 1, 9, 0, tzinfo=UTC).isoformat(),
                    "expires_at": None,
                    "owner": {"owner_id": "u-111", "display_name": "Grace Hopper"},
                    "department": "security",
                    "classification": "internal",
                    "lifecycle_status": "active",
                }
            ],
        },
    )
    assert response.status_code == 202
    return response.json()["jobs"][0]


def test_reingest_document_creates_a_new_job_and_audit_record() -> None:
    client = TestClient(create_app())
    original_job = client.post(
        "/api/v1/ingestion/jobs/manual-upload",
        json=build_manual_upload_payload(),
    ).json()["job"]
    client.post(f"/api/v1/ingestion/jobs/{original_job['job_id']}/start")
    client.post(
        f"/api/v1/ingestion/jobs/{original_job['job_id']}/succeed",
        json={"deduplication_status": "unique"},
    )

    response = client.post(
        "/api/v1/operations/reingest",
        json={
            "requested_by": "ops-user",
            "target_environment": "dev",
            "confirmed_environment": "dev",
            "document_id": original_job["document_id"],
            "note": "reingest after metadata review",
        },
    )

    assert response.status_code == 202
    body = response.json()
    assert body["environment_context"]["environment"] == "dev"
    assert body["operation"]["action"] == "reingest"
    assert body["operation"]["confirmed_environment"] == "dev"
    assert body["operation"]["requested_by"] == "ops-user"
    assert body["jobs"][0]["job_id"] != original_job["job_id"]
    assert body["jobs"][0]["document_id"] == original_job["document_id"]
    assert body["jobs"][0]["document_version_id"] == original_job["document_version_id"]

    audits_response = client.get("/api/v1/operations/audits", params={"environment": "dev"})
    audits = audits_response.json()["records"]
    assert audits_response.json()["environment_context"]["confirmation_required"] is True
    assert len(audits) == 1
    assert audits[0]["created_job_ids"] == [body["jobs"][0]["job_id"]]


def test_reingest_source_creates_jobs_for_each_document_under_the_source() -> None:
    client = TestClient(create_app())
    source_id = register_directory_source(client, source_key="wiki/security")

    first_job = queue_incremental_job(
        client,
        source_id=source_id,
        document_source_key="wiki/security/password-policy.md",
        title="Password Policy",
        version_label="v1",
        sync_cursor="scan-001",
    )
    second_job = queue_incremental_job(
        client,
        source_id=source_id,
        document_source_key="wiki/security/vpn-policy.md",
        title="VPN Policy",
        version_label="v1",
        sync_cursor="scan-002",
    )
    for job in (first_job, second_job):
        client.post(f"/api/v1/ingestion/jobs/{job['job_id']}/start")
        client.post(
            f"/api/v1/ingestion/jobs/{job['job_id']}/succeed",
            json={"deduplication_status": "unique"},
        )

    response = client.post(
        "/api/v1/operations/reingest",
        json={
            "requested_by": "ops-user",
            "target_environment": "dev",
            "confirmed_environment": "dev",
            "source_id": source_id,
            "note": "source-wide reingest",
        },
    )

    assert response.status_code == 202
    body = response.json()
    assert body["environment_context"]["environment"] == "dev"
    assert body["operation"]["action"] == "reingest"
    assert body["operation"]["target_source_id"] == source_id
    assert len(body["jobs"]) == 2
    assert {job["document_id"] for job in body["jobs"]} == {
        first_job["document_id"],
        second_job["document_id"],
    }


def test_rebuild_index_offline_and_rollback_are_audited_and_reversible() -> None:
    client = TestClient(create_app())
    first_job = client.post(
        "/api/v1/ingestion/jobs/manual-upload",
        json=build_manual_upload_payload(version_label="v1"),
    ).json()["job"]
    second_job = client.post(
        "/api/v1/ingestion/jobs/manual-upload",
        json=build_manual_upload_payload(version_label="v2"),
    ).json()["job"]
    for job in (first_job, second_job):
        client.post(f"/api/v1/ingestion/jobs/{job['job_id']}/start")
        client.post(
            f"/api/v1/ingestion/jobs/{job['job_id']}/succeed",
            json={"deduplication_status": "unique"},
        )

    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            environment="dev",
            source_key="kb/security/password-policy",
            title="Password Policy v1",
            version_label="v1",
            current_version_label="v2",
            content="Legacy password resets require help desk assistance.",
        ),
    )
    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            environment="dev",
            source_key="kb/security/password-policy",
            title="Password Policy v2",
            version_label="v2",
            current_version_label="v2",
            content="Modern password resets use the self service portal.",
        ),
    )

    rebuild = client.post(
        "/api/v1/operations/indexes/rebuild",
        json={
            "requested_by": "ops-user",
            "target_environment": "dev",
            "confirmed_environment": "dev",
            "document_version_id": second_job["document_version_id"],
            "target_levels": ["document"],
            "note": "rebuild after stale index alert",
        },
    )
    assert rebuild.status_code == 200
    rebuild_body = rebuild.json()
    assert rebuild_body["environment_context"]["index_target"] == "ekp-dev-index"
    assert rebuild_body["operation"]["action"] == "rebuild_index"
    assert rebuild_body["index_status"]["document_version_id"] == second_job["document_version_id"]

    offline = client.post(
        f"/api/v1/operations/documents/{first_job['document_id']}/offline",
        json={
            "requested_by": "ops-user",
            "target_environment": "dev",
            "confirmed_environment": "dev",
            "note": "take the document offline during investigation",
        },
    )
    assert offline.status_code == 200
    assert offline.json()["document"]["current_version_id"] is None

    no_results = client.post(
        "/api/v1/retrieval/recall",
        json={
            "trace_id": "trace-operations-001",
            "query": "password reset portal",
            "environment": "dev",
            "enabled_unit_levels": ["document"],
            "top_k": 5,
        },
    ).json()["candidates"]
    assert no_results == []

    rollback = client.post(
        f"/api/v1/operations/documents/{first_job['document_id']}/rollback",
        json={
            "requested_by": "ops-user",
            "target_environment": "dev",
            "confirmed_environment": "dev",
            "target_document_version_id": first_job["document_version_id"],
            "note": "rollback to the earlier approved version",
        },
    )
    assert rollback.status_code == 200
    assert rollback.json()["document"]["current_version_id"] == first_job["document_version_id"]

    rollback_results = client.post(
        "/api/v1/retrieval/recall",
        json={
            "trace_id": "trace-operations-002",
            "query": "password reset help desk",
            "environment": "dev",
            "enabled_unit_levels": ["document"],
            "top_k": 5,
        },
    ).json()["candidates"]
    assert rollback_results
    assert {candidate["document_version_id"] for candidate in rollback_results} == {
        first_job["document_version_id"]
    }

    audits = client.get("/api/v1/operations/audits", params={"environment": "dev"}).json()["records"]
    assert [record["action"] for record in audits] == [
        "rebuild_index",
        "offline_document",
        "rollback_document_version",
    ]


def test_manual_operations_require_matching_environment_confirmation() -> None:
    client = TestClient(create_app())
    original_job = client.post(
        "/api/v1/ingestion/jobs/manual-upload",
        json=build_manual_upload_payload(),
    ).json()["job"]
    client.post(f"/api/v1/ingestion/jobs/{original_job['job_id']}/start")
    client.post(
        f"/api/v1/ingestion/jobs/{original_job['job_id']}/succeed",
        json={"deduplication_status": "unique"},
    )

    response = client.post(
        "/api/v1/operations/reingest",
        json={
            "requested_by": "ops-user",
            "target_environment": "dev",
            "confirmed_environment": "prod",
            "document_id": original_job["document_id"],
        },
    )

    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "validation_error"
    assert "confirmed_environment" in body["message"]


def test_manual_operations_stay_isolated_when_document_ids_overlap_across_environments() -> None:
    client = TestClient(create_app())
    dev_job = client.post(
        "/api/v1/ingestion/jobs/manual-upload",
        json=build_manual_upload_payload(environment="dev", version_label="v1"),
    ).json()["job"]
    test_job = client.post(
        "/api/v1/ingestion/jobs/manual-upload",
        json=build_manual_upload_payload(environment="test", version_label="v1"),
    ).json()["job"]
    for job in (dev_job, test_job):
        client.post(f"/api/v1/ingestion/jobs/{job['job_id']}/start")
        client.post(
            f"/api/v1/ingestion/jobs/{job['job_id']}/succeed",
            json={"deduplication_status": "unique"},
        )

    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            environment="dev",
            source_key="kb/security/password-policy",
            title="Password Policy Dev",
            version_label="v1",
            current_version_label="v1",
            content="Development password resets use the staging portal.",
        ),
    )
    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            environment="test",
            source_key="kb/security/password-policy",
            title="Password Policy Test",
            version_label="v1",
            current_version_label="v1",
            content="Test password resets use the validation portal.",
        ),
    )

    offline = client.post(
        f"/api/v1/operations/documents/{dev_job['document_id']}/offline",
        json={
            "requested_by": "ops-user",
            "target_environment": "dev",
            "confirmed_environment": "dev",
            "note": "offline only the development copy",
        },
    )

    assert offline.status_code == 200
    assert offline.json()["document"]["current_version_id"] is None

    dev_documents = client.get("/api/v1/operations/documents", params={"environment": "dev"}).json()
    test_documents = client.get("/api/v1/operations/documents", params={"environment": "test"}).json()
    assert dev_documents["documents"][0]["document"]["current_version_id"] is None
    assert test_documents["documents"][0]["document"]["current_version_id"] == test_job["document_version_id"]

    dev_recall = client.post(
        "/api/v1/retrieval/recall",
        json={
            "trace_id": "trace-dev-isolation",
            "query": "staging portal",
            "environment": "dev",
            "enabled_unit_levels": ["document"],
            "top_k": 5,
        },
    ).json()["candidates"]
    test_recall = client.post(
        "/api/v1/retrieval/recall",
        json={
            "trace_id": "trace-test-isolation",
            "query": "validation portal",
            "environment": "test",
            "enabled_unit_levels": ["document"],
            "top_k": 5,
        },
    ).json()["candidates"]

    assert dev_recall == []
    assert test_recall
    assert all(candidate["candidate_id"].startswith("test:") for candidate in test_recall)


def test_manual_operations_can_be_disabled_for_production_via_settings() -> None:
    settings = AppSettings.from_mapping(
        {
            "EKP_MANUAL_OPERATION_ENVIRONMENTS": "dev,test",
        }
    )
    client = TestClient(create_app(settings))
    prod_job = client.post(
        "/api/v1/ingestion/jobs/manual-upload",
        json=build_manual_upload_payload(environment="prod"),
    ).json()["job"]
    client.post(f"/api/v1/ingestion/jobs/{prod_job['job_id']}/start")
    client.post(
        f"/api/v1/ingestion/jobs/{prod_job['job_id']}/succeed",
        json={"deduplication_status": "unique"},
    )

    response = client.post(
        "/api/v1/operations/reingest",
        json={
            "requested_by": "ops-user",
            "target_environment": "prod",
            "confirmed_environment": "prod",
            "document_id": prod_job["document_id"],
        },
    )

    assert response.status_code == 403
    body = response.json()["error"]
    assert body["code"] == "authentication_error"
    assert "disabled for environment 'prod'" in body["message"]
