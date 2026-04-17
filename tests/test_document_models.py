from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from backend.enterprise_knowledge_platform import (
    DocumentLifecycleStatus,
    DocumentOwner,
    DocumentRecord,
    DocumentVersionRecord,
    canonical_document_id,
    canonical_document_version_id,
)


def build_owner() -> DocumentOwner:
    return DocumentOwner(owner_id="u-123", display_name="Ada Lovelace")


def test_canonical_document_identifiers_are_stable() -> None:
    document_id = canonical_document_id(source_type="internal-wiki", source_key="hr/policies/leave")

    assert document_id == canonical_document_id(
        source_type="internal-wiki",
        source_key="hr/policies/leave",
    )
    assert document_id != canonical_document_id(
        source_type="internal-wiki",
        source_key="finance/policies/expense",
    )
    assert canonical_document_version_id(document_id=document_id, version_label="2026 Q2") == f"{document_id}@2026-q2"


def test_document_contract_schema_requires_shared_metadata_fields() -> None:
    schema = DocumentVersionRecord.model_json_schema()

    assert {
        "classification",
        "department",
        "document_id",
        "document_version_id",
        "effective_at",
        "lifecycle_status",
        "owner",
        "source_type",
        "version_label",
    }.issubset(set(schema["required"]))


def test_document_record_and_version_reference_share_the_same_identifiers() -> None:
    document_id = canonical_document_id(source_type="faq-table", source_key="support/refunds")
    version_id = canonical_document_version_id(document_id=document_id, version_label="v2")

    document = DocumentRecord(
        document_id=document_id,
        title="Refund FAQ",
        source_type="faq-table",
        source_key="support/refunds",
        owner=build_owner(),
        department="support",
        classification="internal",
        lifecycle_status=DocumentLifecycleStatus.ACTIVE,
        current_version_id=version_id,
    )
    version = DocumentVersionRecord(
        document_id=document.document_id,
        document_version_id=version_id,
        version_label="v2",
        effective_at=datetime(2026, 4, 17, 8, 0, tzinfo=UTC),
        expires_at=None,
        owner=document.owner,
        department=document.department,
        classification=document.classification,
        source_type=document.source_type,
        lifecycle_status=document.lifecycle_status,
    )

    reference = version.as_reference()

    assert reference.document_id == document.document_id
    assert reference.document_version_id == version.document_version_id


def test_document_version_activation_is_based_on_time_and_lifecycle() -> None:
    document_id = canonical_document_id(source_type="markdown", source_key="policies/code-of-conduct")
    now = datetime(2026, 4, 17, 10, 0, tzinfo=UTC)
    active_version = DocumentVersionRecord(
        document_id=document_id,
        document_version_id=canonical_document_version_id(document_id=document_id, version_label="v2"),
        version_label="v2",
        effective_at=datetime(2026, 4, 16, 10, 0, tzinfo=UTC),
        expires_at=datetime(2026, 5, 1, 10, 0, tzinfo=UTC),
        owner=build_owner(),
        department="people",
        classification="restricted",
        source_type="markdown",
        lifecycle_status=DocumentLifecycleStatus.ACTIVE,
    )
    expired_version = active_version.model_copy(
        update={
            "document_version_id": canonical_document_version_id(document_id=document_id, version_label="v1"),
            "version_label": "v1",
            "expires_at": datetime(2026, 4, 17, 9, 59, tzinfo=UTC),
        }
    )
    retired_version = active_version.model_copy(
        update={
            "document_version_id": canonical_document_version_id(document_id=document_id, version_label="v3"),
            "version_label": "v3",
            "lifecycle_status": DocumentLifecycleStatus.RETIRED,
        }
    )

    assert active_version.is_active_at(now) is True
    assert expired_version.is_active_at(now) is False
    assert retired_version.is_active_at(now) is False


def test_document_version_contract_rejects_non_canonical_or_incomplete_metadata() -> None:
    document_id = canonical_document_id(source_type="markdown", source_key="policies/code-of-conduct")

    with pytest.raises(ValidationError, match="shared canonical rule"):
        DocumentVersionRecord(
            document_id=document_id,
            document_version_id=f"{document_id}@manual-id",
            version_label="V1",
            effective_at=datetime(2026, 4, 17, 8, 0, tzinfo=UTC),
            expires_at=None,
            owner=build_owner(),
            department="people",
            classification="restricted",
            source_type="markdown",
            lifecycle_status=DocumentLifecycleStatus.ACTIVE,
        )

    with pytest.raises(ValidationError, match="String should have at least 1 character"):
        DocumentRecord(
            document_id=document_id,
            title="Code of Conduct",
            source_type="markdown",
            source_key="policies/code-of-conduct",
            owner=build_owner(),
            department="",
            classification="restricted",
            lifecycle_status=DocumentLifecycleStatus.ACTIVE,
        )
