from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum
from hashlib import sha256
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


DOCUMENT_ID_PATTERN = r"^doc_[a-f0-9]{16}$"
DOCUMENT_VERSION_ID_PATTERN = r"^doc_[a-f0-9]{16}@[a-z0-9-]+$"


def _slugify_version_label(version_label: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", version_label.strip().lower()).strip("-")
    if not slug:
        raise ValueError("Version label must contain at least one alphanumeric character.")
    return slug


def canonical_document_id(*, source_type: str, source_key: str) -> str:
    fingerprint = sha256(f"{source_type}:{source_key}".encode("utf-8")).hexdigest()[:16]
    return f"doc_{fingerprint}"


def canonical_document_version_id(*, document_id: str, version_label: str) -> str:
    return f"{document_id}@{_slugify_version_label(version_label)}"


class DocumentLifecycleStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    RETIRED = "retired"
    SUPERSEDED = "superseded"


class DocumentOwner(BaseModel):
    model_config = ConfigDict(extra="forbid")

    owner_id: str = Field(min_length=1)
    display_name: str = Field(min_length=1)


class DocumentReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    document_version_id: str = Field(pattern=DOCUMENT_VERSION_ID_PATTERN)


class DocumentRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    title: str = Field(min_length=1)
    source_type: str = Field(min_length=1)
    source_key: str = Field(min_length=1)
    owner: DocumentOwner
    department: str = Field(min_length=1)
    classification: str = Field(min_length=1)
    lifecycle_status: DocumentLifecycleStatus
    current_version_id: str | None = Field(default=None, pattern=DOCUMENT_VERSION_ID_PATTERN)

    @model_validator(mode="after")
    def validate_current_version_identifier(self) -> Self:
        if self.current_version_id and not self.current_version_id.startswith(f"{self.document_id}@"):
            raise ValueError("Current version identifier must reference the owning document identifier.")
        return self


class DocumentVersionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    document_version_id: str = Field(pattern=DOCUMENT_VERSION_ID_PATTERN)
    version_label: str = Field(min_length=1)
    effective_at: datetime
    expires_at: datetime | None = None
    owner: DocumentOwner
    department: str = Field(min_length=1)
    classification: str = Field(min_length=1)
    source_type: str = Field(min_length=1)
    lifecycle_status: DocumentLifecycleStatus

    @model_validator(mode="after")
    def validate_version_contract(self) -> Self:
        if self.expires_at and self.expires_at <= self.effective_at:
            raise ValueError("Version expiry must be later than the effective time.")
        if self.document_version_id != canonical_document_version_id(
            document_id=self.document_id,
            version_label=self.version_label,
        ):
            raise ValueError("Document version identifiers must be generated from the shared canonical rule.")
        return self

    def as_reference(self) -> DocumentReference:
        return DocumentReference(
            document_id=self.document_id,
            document_version_id=self.document_version_id,
        )

    def deduplication_key(self) -> tuple[str, str, datetime, datetime | None, DocumentLifecycleStatus]:
        return (
            self.document_id,
            self.version_label,
            self.effective_at,
            self.expires_at,
            self.lifecycle_status,
        )

    def is_active_at(self, as_of: datetime) -> bool:
        if self.lifecycle_status != DocumentLifecycleStatus.ACTIVE:
            return False
        if self.effective_at > as_of:
            return False
        if self.expires_at and self.expires_at <= as_of:
            return False
        return True
