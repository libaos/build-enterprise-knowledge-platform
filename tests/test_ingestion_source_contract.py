from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.enterprise_knowledge_platform import IngestionVersionPayload, create_app
from backend.enterprise_knowledge_platform.document_models import DocumentLifecycleStatus, DocumentOwner
from backend.enterprise_knowledge_platform.ingestion_models import IngestionWorkflowKind
from backend.enterprise_knowledge_platform.settings import DeploymentEnvironment


SUPPORTED_SOURCE_TYPES = [
    "pdf",
    "word",
    "markdown",
    "html",
    "faq-table",
    "internal-wiki",
]


def build_manual_upload_payload() -> dict[str, object]:
    return {
        "environment": "dev",
        "source_type": "markdown",
        "source_key": "kb/security/password-policy",
        "workflow_kind": "manual_upload",
        "title": "Password Policy",
        "version_label": "2026-Q2",
        "effective_at": datetime(2026, 4, 17, 9, 0, tzinfo=UTC).isoformat(),
        "expires_at": None,
        "owner": {"owner_id": "u-789", "display_name": "Katherine Johnson"},
        "department": "security",
        "classification": "restricted",
        "lifecycle_status": "active",
    }


@pytest.mark.parametrize("source_type", SUPPORTED_SOURCE_TYPES)
def test_manual_upload_accepts_every_supported_source_type(source_type: str) -> None:
    client = TestClient(create_app())
    payload = build_manual_upload_payload()
    payload["source_type"] = source_type
    payload["source_key"] = f"sources/{source_type}/artifact"

    response = client.post("/api/v1/ingestion/jobs/manual-upload", json=payload)

    assert response.status_code == 202
    assert response.json()["job"]["document_id"].startswith("doc_")


@pytest.mark.parametrize("source_type", SUPPORTED_SOURCE_TYPES)
def test_supported_source_registrations_keep_a_single_api_contract(source_type: str) -> None:
    client = TestClient(create_app())

    response = client.post(
        "/api/v1/ingestion/sources/directory-sync",
        json={
            "environment": "dev",
            "source_type": source_type,
            "source_key": f"registered/{source_type}",
            "sync_cursor": "cursor-001",
        },
    )

    assert response.status_code == 201
    body = response.json()["source"]
    assert body["source"]["source_type"] == source_type
    assert body["source"]["workflow_kind"] == "directory_sync"


def test_unsupported_source_types_return_a_machine_readable_error() -> None:
    client = TestClient(create_app())
    payload = build_manual_upload_payload()
    payload["source_type"] = "spreadsheet"

    response = client.post("/api/v1/ingestion/jobs/manual-upload", json=payload)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "unsupported-source"
    assert "spreadsheet" in error["message"]
    assert "faq-table" in error["message"]


def test_missing_required_metadata_stays_in_the_shared_validation_error_envelope() -> None:
    client = TestClient(create_app())
    payload = build_manual_upload_payload()
    payload.pop("department")

    response = client.post("/api/v1/ingestion/jobs/manual-upload", json=payload)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert "department" in error["message"]


def test_standardization_contract_endpoint_exposes_supported_types_and_normalized_schema() -> None:
    client = TestClient(create_app())

    response = client.get("/api/v1/ingestion/contracts/standardization")

    assert response.status_code == 200
    body = response.json()
    assert [item["source_type"] for item in body["supported_source_types"]] == SUPPORTED_SOURCE_TYPES
    assert body["required_metadata_fields"] == [
        "effective_at",
        "expires_at",
        "owner",
        "department",
        "classification",
        "lifecycle_status",
    ]
    schema = body["normalized_document_schema"]
    assert schema["title"] == "StandardizedSourceDocument"
    assert schema["properties"]["source_type"]["$ref"].endswith("/SupportedSourceType")
    assert schema["properties"]["metadata"]["$ref"].endswith("/StandardizedDocumentMetadata")


def test_ingestion_payload_raises_a_contract_specific_validation_error_for_unknown_types() -> None:
    with pytest.raises(ValidationError, match="Unsupported source type 'spreadsheet'"):
        IngestionVersionPayload(
            environment=DeploymentEnvironment.DEVELOPMENT,
            source_type="spreadsheet",
            source_key="kb/security/password-policy",
            workflow_kind=IngestionWorkflowKind.MANUAL_UPLOAD,
            title="Password Policy",
            version_label="2026-Q2",
            effective_at=datetime(2026, 4, 17, 9, 0, tzinfo=UTC),
            expires_at=None,
            owner=DocumentOwner(owner_id="u-789", display_name="Katherine Johnson"),
            department="security",
            classification="restricted",
            lifecycle_status=DocumentLifecycleStatus.ACTIVE,
        )
