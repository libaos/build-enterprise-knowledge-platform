from datetime import UTC, datetime

from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import (
    canonical_document_id,
    canonical_document_version_id,
    create_app,
)


def register_directory_source(
    client: TestClient,
    *,
    environment: str,
    source_key: str,
) -> dict[str, object]:
    response = client.post(
        "/api/v1/ingestion/sources/directory-sync",
        json={
            "environment": environment,
            "source_type": "internal-wiki",
            "source_key": source_key,
            "sync_cursor": "scan-000",
        },
    )
    assert response.status_code == 201
    return response.json()["source"]


def build_change(
    *,
    document_source_key: str,
    title: str,
    version_label: str,
    lifecycle_status: str = "active",
) -> dict[str, object]:
    return {
        "document_source_key": document_source_key,
        "title": title,
        "version_label": version_label,
        "effective_at": datetime(2026, 4, 1, 9, 0, tzinfo=UTC).isoformat(),
        "expires_at": None,
        "owner": {"owner_id": "u-321", "display_name": "Ada Lovelace"},
        "department": "security",
        "classification": "internal",
        "lifecycle_status": lifecycle_status,
    }


def build_index_request(
    *,
    document_source_key: str,
    version_label: str,
    title: str,
    environment: str,
) -> dict[str, object]:
    document_id = canonical_document_id(
        source_type="internal-wiki",
        source_key=document_source_key,
    )
    document_version_id = canonical_document_version_id(
        document_id=document_id,
        version_label=version_label,
    )
    return {
        "environment": environment,
        "document": {
            "document_id": document_id,
            "title": title,
            "source_type": "internal-wiki",
            "source_key": document_source_key,
            "owner": {"owner_id": "u-321", "display_name": "Ada Lovelace"},
            "department": "security",
            "classification": "internal",
            "lifecycle_status": "active",
            "current_version_id": document_version_id,
        },
        "version": {
            "document_id": document_id,
            "document_version_id": document_version_id,
            "version_label": version_label,
            "effective_at": datetime(2026, 4, 1, 9, 0, tzinfo=UTC).isoformat(),
            "expires_at": None,
            "owner": {"owner_id": "u-321", "display_name": "Ada Lovelace"},
            "department": "security",
            "classification": "internal",
            "source_type": "internal-wiki",
            "lifecycle_status": "active",
        },
        "sections": [
            {
                "section_id": "policy",
                "heading": "Password Policy",
                "content": "Employees reset passwords through the self service portal.",
            }
        ],
        "target_levels": ["document", "section"],
    }


def queue_incremental_job(
    client: TestClient,
    *,
    source_id: str,
    document_source_key: str,
    title: str,
    version_label: str,
    lifecycle_status: str = "active",
    sync_cursor: str,
) -> dict[str, object]:
    response = client.post(
        f"/api/v1/ingestion/sources/{source_id}/incremental-sync",
        json={
            "sync_cursor": sync_cursor,
            "changes": [
                build_change(
                    document_source_key=document_source_key,
                    title=title,
                    version_label=version_label,
                    lifecycle_status=lifecycle_status,
                )
            ],
        },
    )
    assert response.status_code == 202
    return response.json()["jobs"][0]


def test_operations_inventory_exposes_collections_documents_jobs_failures_and_index_status() -> None:
    client = TestClient(create_app())
    registration = register_directory_source(
        client,
        environment="dev",
        source_key="wiki/security",
    )
    source_id = registration["source"]["source_id"]
    document_source_key = "wiki/security/password-policy.md"

    version_v1 = queue_incremental_job(
        client,
        source_id=source_id,
        document_source_key=document_source_key,
        title="Password Policy",
        version_label="v1",
        sync_cursor="scan-001",
    )
    client.post(f"/api/v1/ingestion/jobs/{version_v1['job_id']}/start")
    client.post(
        f"/api/v1/ingestion/jobs/{version_v1['job_id']}/succeed",
        json={"deduplication_status": "unique"},
    )

    version_v2 = queue_incremental_job(
        client,
        source_id=source_id,
        document_source_key=document_source_key,
        title="Password Policy",
        version_label="v2",
        lifecycle_status="retired",
        sync_cursor="scan-002",
    )
    client.post(f"/api/v1/ingestion/jobs/{version_v2['job_id']}/start")
    client.post(
        f"/api/v1/ingestion/jobs/{version_v2['job_id']}/succeed",
        json={"deduplication_status": "unique"},
    )

    failed_job = queue_incremental_job(
        client,
        source_id=source_id,
        document_source_key=document_source_key,
        title="Password Policy",
        version_label="v3",
        sync_cursor="scan-003",
    )
    client.post(f"/api/v1/ingestion/jobs/{failed_job['job_id']}/start")
    client.post(
        f"/api/v1/ingestion/jobs/{failed_job['job_id']}/fail",
        json={"reason": "index writer rejected the document batch"},
    )
    retried_job = client.post(
        f"/api/v1/ingestion/jobs/{failed_job['job_id']}/retry",
        json={"reason": "retry after index writer recovered"},
    ).json()["job"]

    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            document_source_key=document_source_key,
            version_label="v1",
            title="Password Policy",
            environment="dev",
        ),
    )

    collections = client.get("/api/v1/operations/collections", params={"environment": "dev"})
    documents = client.get("/api/v1/operations/documents", params={"environment": "dev"})
    jobs = client.get("/api/v1/operations/jobs", params={"environment": "dev"})
    failed_jobs = client.get("/api/v1/operations/jobs/failed", params={"environment": "dev"})
    indexes = client.get("/api/v1/operations/indexes", params={"environment": "dev"})

    assert collections.status_code == 200
    collection_body = collections.json()["collections"]
    assert len(collection_body) == 1
    assert collection_body[0]["source"]["source"]["source_id"] == source_id
    assert collection_body[0]["document_count"] == 1
    assert collection_body[0]["latest_job_id"] == retried_job["job_id"]

    assert documents.status_code == 200
    document_body = documents.json()["documents"]
    assert len(document_body) == 1
    assert document_body[0]["document"]["current_version_id"] == version_v1["document_version_id"]
    assert {version["version_label"] for version in document_body[0]["versions"]} == {"v1", "v2", "v3"}
    assert {version["lifecycle_status"] for version in document_body[0]["versions"]} >= {"active", "retired"}

    assert jobs.status_code == 200
    job_body = jobs.json()["jobs"]
    assert {job["job_id"] for job in job_body} == {
        version_v1["job_id"],
        version_v2["job_id"],
        failed_job["job_id"],
        retried_job["job_id"],
    }

    assert failed_jobs.status_code == 200
    failed_body = failed_jobs.json()["failed_jobs"]
    assert len(failed_body) == 1
    assert failed_body[0]["job"]["job_id"] == failed_job["job_id"]
    assert failed_body[0]["job"]["failure_reason"] == "index writer rejected the document batch"
    assert failed_body[0]["recovery_context"]["latest_retry_job_id"] == retried_job["job_id"]

    assert indexes.status_code == 200
    index_body = indexes.json()["indexes"]
    assert len(index_body) == 1
    assert index_body[0]["document_version_id"] == version_v1["document_version_id"]
    assert index_body[0]["active_document_version_id"] == version_v1["document_version_id"]


def test_operations_inventory_filters_results_by_environment() -> None:
    client = TestClient(create_app())
    dev_registration = register_directory_source(
        client,
        environment="dev",
        source_key="wiki/security-dev",
    )
    test_registration = register_directory_source(
        client,
        environment="test",
        source_key="wiki/security-test",
    )

    dev_job = queue_incremental_job(
        client,
        source_id=dev_registration["source"]["source_id"],
        document_source_key="wiki/security-dev/password-policy.md",
        title="Dev Password Policy",
        version_label="v1",
        sync_cursor="dev-001",
    )
    client.post(f"/api/v1/ingestion/jobs/{dev_job['job_id']}/start")
    client.post(
        f"/api/v1/ingestion/jobs/{dev_job['job_id']}/succeed",
        json={"deduplication_status": "unique"},
    )

    test_job = queue_incremental_job(
        client,
        source_id=test_registration["source"]["source_id"],
        document_source_key="wiki/security-test/password-policy.md",
        title="Test Password Policy",
        version_label="v1",
        sync_cursor="test-001",
    )
    client.post(f"/api/v1/ingestion/jobs/{test_job['job_id']}/start")
    client.post(
        f"/api/v1/ingestion/jobs/{test_job['job_id']}/succeed",
        json={"deduplication_status": "unique"},
    )

    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            document_source_key="wiki/security-dev/password-policy.md",
            version_label="v1",
            title="Dev Password Policy",
            environment="dev",
        ),
    )
    client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            document_source_key="wiki/security-test/password-policy.md",
            version_label="v1",
            title="Test Password Policy",
            environment="test",
        ),
    )

    dev_collections = client.get("/api/v1/operations/collections", params={"environment": "dev"}).json()
    test_collections = client.get("/api/v1/operations/collections", params={"environment": "test"}).json()
    dev_documents = client.get("/api/v1/operations/documents", params={"environment": "dev"}).json()
    test_documents = client.get("/api/v1/operations/documents", params={"environment": "test"}).json()
    dev_jobs = client.get("/api/v1/operations/jobs", params={"environment": "dev"}).json()
    test_jobs = client.get("/api/v1/operations/jobs", params={"environment": "test"}).json()
    dev_indexes = client.get("/api/v1/operations/indexes", params={"environment": "dev"}).json()
    test_indexes = client.get("/api/v1/operations/indexes", params={"environment": "test"}).json()

    assert {item["source"]["source"]["source_id"] for item in dev_collections["collections"]} == {
        dev_registration["source"]["source_id"]
    }
    assert {item["source"]["source"]["source_id"] for item in test_collections["collections"]} == {
        test_registration["source"]["source_id"]
    }
    assert {item["document"]["title"] for item in dev_documents["documents"]} == {"Dev Password Policy"}
    assert {item["document"]["title"] for item in test_documents["documents"]} == {"Test Password Policy"}
    assert {job["job_id"] for job in dev_jobs["jobs"]} == {dev_job["job_id"]}
    assert {job["job_id"] for job in test_jobs["jobs"]} == {test_job["job_id"]}
    assert {item["document_id"] for item in dev_indexes["indexes"]} != {
        item["document_id"] for item in test_indexes["indexes"]
    }
