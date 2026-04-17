from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field
from pydantic_core import PydanticCustomError

from .document_models import DocumentLifecycleStatus, DocumentOwner


class SupportedSourceType(StrEnum):
    PDF = "pdf"
    WORD = "word"
    MARKDOWN = "markdown"
    HTML = "html"
    FAQ_TABLE = "faq-table"
    INTERNAL_WIKI = "internal-wiki"


SUPPORTED_SOURCE_TYPE_DESCRIPTIONS: dict[SupportedSourceType, str] = {
    SupportedSourceType.PDF: "Portable document files normalized into shared text and section output.",
    SupportedSourceType.WORD: "Word documents normalized into shared text and section output.",
    SupportedSourceType.MARKDOWN: "Markdown documents normalized without changing the ingestion API contract.",
    SupportedSourceType.HTML: "HTML content normalized into shared text and section output.",
    SupportedSourceType.FAQ_TABLE: "FAQ tables normalized into question and answer entries with shared metadata.",
    SupportedSourceType.INTERNAL_WIKI: "Internal wiki pages normalized into shared text, section, and metadata output.",
}

REQUIRED_SOURCE_METADATA_FIELDS = (
    "effective_at",
    "expires_at",
    "owner",
    "department",
    "classification",
    "lifecycle_status",
)


def supported_source_type_values() -> list[str]:
    return [source_type.value for source_type in SupportedSourceType]


def coerce_supported_source_type(value: SupportedSourceType | str) -> SupportedSourceType:
    if isinstance(value, SupportedSourceType):
        return value
    normalized = str(value).strip().lower().replace("_", "-").replace(" ", "-")
    try:
        return SupportedSourceType(normalized)
    except ValueError as exc:
        raise PydanticCustomError(
            "unsupported_source",
            "Unsupported source type '{source_type}'. Supported types: {supported_types}.",
            {
                "source_type": value,
                "supported_types": ", ".join(supported_source_type_values()),
            },
        ) from exc


class StandardizedContentFormat(StrEnum):
    MARKDOWN = "markdown"
    HTML = "html"
    PLAIN_TEXT = "plain_text"
    FAQ_ENTRIES = "faq_entries"


class StandardizedSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_id: str = Field(min_length=1)
    heading: str | None = Field(default=None, min_length=1)
    body_text: str = Field(min_length=1)
    body_markdown: str | None = Field(default=None, min_length=1)


class StandardizedFaqEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entry_id: str = Field(min_length=1)
    question: str = Field(min_length=1)
    answer: str = Field(min_length=1)
    source_locator: str = Field(min_length=1)


class StandardizedDocumentMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_label: str = Field(min_length=1)
    effective_at: datetime
    expires_at: datetime | None = None
    owner: DocumentOwner
    department: str = Field(min_length=1)
    classification: str = Field(min_length=1)
    lifecycle_status: DocumentLifecycleStatus


class StandardizedSourceDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_type: SupportedSourceType
    source_key: str = Field(min_length=1)
    title: str = Field(min_length=1)
    content_format: StandardizedContentFormat
    body_text: str = Field(min_length=1)
    body_markdown: str | None = Field(default=None, min_length=1)
    sections: list[StandardizedSection] = Field(default_factory=list)
    faq_entries: list[StandardizedFaqEntry] = Field(default_factory=list)
    metadata: StandardizedDocumentMetadata


class SupportedSourceContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_type: SupportedSourceType
    description: str = Field(min_length=1)


class IngestionStandardizationContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supported_source_types: list[SupportedSourceContract]
    required_metadata_fields: list[str]
    normalized_document_schema: dict[str, object]


def build_ingestion_standardization_contract() -> IngestionStandardizationContract:
    return IngestionStandardizationContract(
        supported_source_types=[
            SupportedSourceContract(source_type=source_type, description=description)
            for source_type, description in SUPPORTED_SOURCE_TYPE_DESCRIPTIONS.items()
        ],
        required_metadata_fields=list(REQUIRED_SOURCE_METADATA_FIELDS),
        normalized_document_schema=StandardizedSourceDocument.model_json_schema(),
    )
