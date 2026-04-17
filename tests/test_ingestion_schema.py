import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.enterprise_knowledge_platform import (
    DocumentLifecycleStatus,
    DocumentOwner,
    IngestionJobRecord,
    IngestionJobStatus,
    IngestionVersionPayload,
    IngestionWorkflowKind,
    canonical_document_id,
    canonical_source_id,
)
from backend.enterprise_knowledge_platform.settings import DeploymentEnvironment


SCHEMA_PATH = Path("schema/knowledge_ingestion_hub.sql")


def build_owner() -> DocumentOwner:
    return DocumentOwner(owner_id="u-456", display_name="Grace Hopper")


def load_schema() -> str:
    return SCHEMA_PATH.read_text(encoding="utf-8")


def open_schema_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.executescript(load_schema())
    return connection


def test_ingestion_payload_requires_shared_metadata_and_derives_shared_ids() -> None:
    payload = IngestionVersionPayload(
        environment=DeploymentEnvironment.TEST,
        source_type="markdown",
        source_key="kb/security/password-policy",
        workflow_kind=IngestionWorkflowKind.MANUAL_UPLOAD,
        title="Password Policy",
        version_label="2026-Q2",
        effective_at=datetime(2026, 4, 17, 9, 0, tzinfo=UTC),
        expires_at=None,
        owner=build_owner(),
        department="security",
        classification="restricted",
        lifecycle_status=DocumentLifecycleStatus.ACTIVE,
    )

    assert payload.source_id() == canonical_source_id(
        environment=DeploymentEnvironment.TEST,
        source_type="markdown",
        source_key="kb/security/password-policy",
    )
    assert payload.as_document_record().current_version_id == payload.document_version_id()
    assert payload.as_document_version_record().document_id == payload.document_id()

    with pytest.raises(ValidationError, match="String should have at least 1 character"):
        IngestionVersionPayload(
            environment=DeploymentEnvironment.TEST,
            source_type="markdown",
            source_key="kb/security/password-policy",
            workflow_kind=IngestionWorkflowKind.MANUAL_UPLOAD,
            title="Password Policy",
            version_label="2026-Q2",
            effective_at=datetime(2026, 4, 17, 9, 0, tzinfo=UTC),
            expires_at=None,
            owner=build_owner(),
            department="",
            classification="restricted",
            lifecycle_status=DocumentLifecycleStatus.ACTIVE,
        )


def test_incremental_sync_payload_keeps_source_registration_and_document_identity_separate() -> None:
    payload = IngestionVersionPayload(
        environment=DeploymentEnvironment.TEST,
        source_type="internal-wiki",
        source_key="wiki/security",
        document_source_key="wiki/security/password-policy",
        workflow_kind=IngestionWorkflowKind.INCREMENTAL_SYNC,
        title="Password Policy",
        version_label="2026-Q2",
        effective_at=datetime(2026, 4, 17, 9, 0, tzinfo=UTC),
        expires_at=None,
        owner=build_owner(),
        department="security",
        classification="restricted",
        lifecycle_status=DocumentLifecycleStatus.ACTIVE,
    )

    assert payload.source_id() == canonical_source_id(
        environment=DeploymentEnvironment.TEST,
        source_type="internal-wiki",
        source_key="wiki/security",
    )
    assert payload.document_id() == canonical_document_id(
        source_type="internal-wiki",
        source_key="wiki/security/password-policy",
    )
    assert payload.as_document_record().source_key == "wiki/security/password-policy"


def test_sqlite_schema_creates_the_expected_ingestion_tables_and_triggers() -> None:
    connection = open_schema_connection()
    tables = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    triggers = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger'"
        )
    }

    assert {"sources", "documents", "document_versions", "ingestion_jobs"}.issubset(tables)
    assert {
        "ingestion_jobs_append_only_update",
        "ingestion_jobs_append_only_delete",
    }.issubset(triggers)


def test_ingestion_jobs_are_queryable_and_append_only() -> None:
    connection = open_schema_connection()
    source_id = canonical_source_id(
        environment=DeploymentEnvironment.DEVELOPMENT,
        source_type="internal-wiki",
        source_key="ops/runbooks/ingestion",
    )
    document_id = "doc_0123456789abcdef"
    document_version_id = "doc_0123456789abcdef@v1"
    accepted_at = "2026-04-17T09:15:00+00:00"

    connection.execute(
        """
        INSERT INTO sources (
            source_id, environment, source_type, source_key, workflow_kind, registration_status, sync_cursor, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            source_id,
            "dev",
            "internal-wiki",
            "ops/runbooks/ingestion",
            "directory_sync",
            "active",
            None,
            accepted_at,
            accepted_at,
        ),
    )
    connection.execute(
        """
        INSERT INTO documents (
            document_id, source_id, title, source_type, source_key, owner_id, owner_display_name,
            department, classification, lifecycle_status, current_version_id, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            document_id,
            source_id,
            "Ingestion Runbook",
            "internal-wiki",
            "ops/runbooks/ingestion",
            "u-456",
            "Grace Hopper",
            "operations",
            "internal",
            "active",
            document_version_id,
            accepted_at,
            accepted_at,
        ),
    )
    connection.execute(
        """
        INSERT INTO document_versions (
            document_version_id, document_id, version_label, effective_at, expires_at, owner_id,
            owner_display_name, department, classification, source_type, lifecycle_status, created_at, superseded_by_version_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            document_version_id,
            document_id,
            "v1",
            accepted_at,
            None,
            "u-456",
            "Grace Hopper",
            "operations",
            "internal",
            "internal-wiki",
            "active",
            accepted_at,
            None,
        ),
    )
    connection.execute(
        """
        INSERT INTO ingestion_jobs (
            job_id, source_id, document_id, document_version_id, environment, workflow_kind, status,
            retry_count, failure_reason, deduplication_status, previous_job_id, accepted_at, started_at, completed_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "job_0123456789abcdef",
            source_id,
            document_id,
            document_version_id,
            "dev",
            "directory_sync",
            "queued",
            0,
            None,
            "not_checked",
            None,
            accepted_at,
            None,
            None,
            accepted_at,
        ),
    )

    job_row = connection.execute(
        "SELECT status, source_id, document_version_id FROM ingestion_jobs WHERE job_id = ?",
        ("job_0123456789abcdef",),
    ).fetchone()

    assert job_row == ("queued", source_id, document_version_id)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        connection.execute(
            "UPDATE ingestion_jobs SET status = 'running' WHERE job_id = ?",
            ("job_0123456789abcdef",),
        )


def test_retried_jobs_must_point_to_the_previous_job_record() -> None:
    with pytest.raises(ValidationError, match="previous job record"):
        IngestionJobRecord(
            job_id="job_abcdef0123456789",
            source_id="src_abcdef0123456789",
            document_id="doc_0123456789abcdef",
            document_version_id="doc_0123456789abcdef@v1",
            environment=DeploymentEnvironment.DEVELOPMENT,
            workflow_kind=IngestionWorkflowKind.MANUAL_UPLOAD,
            status=IngestionJobStatus.RETRIED,
            retry_count=1,
            failure_reason="Temporary network issue.",
            accepted_at=datetime(2026, 4, 17, 9, 15, tzinfo=UTC),
        )
