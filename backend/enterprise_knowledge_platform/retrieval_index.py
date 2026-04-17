from __future__ import annotations

import re
from collections import OrderedDict

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .document_models import (
    DOCUMENT_ID_PATTERN,
    DOCUMENT_VERSION_ID_PATTERN,
    DocumentRecord,
    DocumentVersionRecord,
)
from .retrieval_contracts import (
    RetrievedCandidate,
    RetrievedCandidateCollection,
    RetrievalStrategy,
    RetrievalUnitLevel,
)
from .settings import DeploymentEnvironment


TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
CHUNK_BOUNDARY_PATTERN = re.compile(r"\n{2,}|(?<=[.!?])\s+")


class RetrievalIndexNotFoundError(KeyError):
    """Raised when the caller asks for a document version that has no indexed units."""


class RetrievalSourceSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_id: str = Field(min_length=1)
    heading: str = Field(min_length=1)
    content: str = Field(min_length=1)


class RetrievalIndexBuildRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment: DeploymentEnvironment
    document: DocumentRecord
    version: DocumentVersionRecord
    sections: list[RetrievalSourceSection] = Field(min_length=1)
    target_levels: list[RetrievalUnitLevel] = Field(
        default_factory=lambda: list(RetrievalUnitLevel)
    )

    @field_validator("target_levels")
    @classmethod
    def require_unique_target_levels(
        cls,
        target_levels: list[RetrievalUnitLevel],
    ) -> list[RetrievalUnitLevel]:
        unique_levels = list(dict.fromkeys(target_levels))
        if not unique_levels:
            raise ValueError("At least one retrieval unit level must be selected for index building.")
        return unique_levels

    @model_validator(mode="after")
    def validate_document_reference(self) -> "RetrievalIndexBuildRequest":
        if self.version.document_id != self.document.document_id:
            raise ValueError("Indexed document versions must reference the same canonical document identifier.")
        return self


class IndexedRetrievalUnit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unit_id: str = Field(min_length=1)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    document_version_id: str = Field(pattern=DOCUMENT_VERSION_ID_PATTERN)
    unit_level: RetrievalUnitLevel
    environment: DeploymentEnvironment
    locator: str = Field(min_length=1)
    content: str = Field(min_length=1)


class RetrievalIndexLevelStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unit_level: RetrievalUnitLevel
    unit_count: int = Field(ge=0)
    unit_ids: list[str] = Field(default_factory=list)


class RetrievalIndexVersionStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    document_version_id: str = Field(pattern=DOCUMENT_VERSION_ID_PATTERN)
    active_document_version_id: str | None = Field(default=None, pattern=DOCUMENT_VERSION_ID_PATTERN)
    levels: list[RetrievalIndexLevelStatus] = Field(default_factory=list)


class RetrievalRecallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    environment: DeploymentEnvironment
    enabled_unit_levels: list[RetrievalUnitLevel] = Field(
        default_factory=lambda: list(RetrievalUnitLevel)
    )
    top_k: int = Field(default=10, ge=1, le=50)

    @field_validator("enabled_unit_levels")
    @classmethod
    def require_unique_enabled_levels(
        cls,
        enabled_unit_levels: list[RetrievalUnitLevel],
    ) -> list[RetrievalUnitLevel]:
        unique_levels = list(dict.fromkeys(enabled_unit_levels))
        if not unique_levels:
            raise ValueError("Recall must enable at least one retrieval unit level.")
        return unique_levels


class RetrievalIndexStore:
    def __init__(self) -> None:
        self.documents: dict[tuple[DeploymentEnvironment, str], DocumentRecord] = {}
        self.document_versions: dict[tuple[DeploymentEnvironment, str], DocumentVersionRecord] = {}
        self.units: "OrderedDict[str, IndexedRetrievalUnit]" = OrderedDict()
        self.units_by_version_level: dict[tuple[DeploymentEnvironment, str, RetrievalUnitLevel], list[str]] = {}
        self.build_requests: dict[tuple[DeploymentEnvironment, str], RetrievalIndexBuildRequest] = {}

    def build(self, payload: RetrievalIndexBuildRequest) -> RetrievalIndexVersionStatus:
        environment = payload.environment
        document_version_id = payload.version.document_version_id
        self.documents[(environment, payload.document.document_id)] = payload.document
        self.document_versions[(environment, document_version_id)] = payload.version
        self.build_requests[(environment, document_version_id)] = payload.model_copy(deep=True)

        for level in payload.target_levels:
            rebuilt_units = self._build_units_for_level(payload=payload, level=level)
            self._replace_units_for_level(
                environment=environment,
                document_version_id=payload.version.document_version_id,
                level=level,
                rebuilt_units=rebuilt_units,
            )

        return self.get_version_status(
            payload.version.document_version_id,
            environment=environment,
        )

    def get_version_status(
        self,
        document_version_id: str,
        *,
        environment: DeploymentEnvironment | None = None,
    ) -> RetrievalIndexVersionStatus:
        resolved_environment = self._resolve_environment(
            document_version_id=document_version_id,
            environment=environment,
        )
        version = self.document_versions.get((resolved_environment, document_version_id))
        if version is None:
            raise RetrievalIndexNotFoundError(document_version_id)

        document = self.documents[(resolved_environment, version.document_id)]
        levels: list[RetrievalIndexLevelStatus] = []
        for level in RetrievalUnitLevel:
            unit_ids = list(
                self.units_by_version_level.get(
                    (resolved_environment, document_version_id, level),
                    [],
                )
            )
            levels.append(
                RetrievalIndexLevelStatus(
                    unit_level=level,
                    unit_count=len(unit_ids),
                    unit_ids=unit_ids,
                )
            )

        return RetrievalIndexVersionStatus(
            document_id=version.document_id,
            document_version_id=document_version_id,
            active_document_version_id=document.current_version_id,
            levels=levels,
        )

    def list_version_statuses(
        self,
        *,
        environment: DeploymentEnvironment | None = None,
    ) -> list[RetrievalIndexVersionStatus]:
        version_keys = list(self.document_versions)
        if environment is not None:
            version_keys = [
                version_key
                for version_key in version_keys
                if version_key[0] == environment
            ]
        return [
            self.get_version_status(document_version_id, environment=version_environment)
            for version_environment, document_version_id in version_keys
        ]

    def rebuild(
        self,
        *,
        document_version_id: str,
        target_levels: list[RetrievalUnitLevel],
        environment: DeploymentEnvironment | None = None,
    ) -> RetrievalIndexVersionStatus:
        resolved_environment = self._resolve_environment(
            document_version_id=document_version_id,
            environment=environment,
        )
        build_request = self.build_requests.get((resolved_environment, document_version_id))
        if build_request is None:
            raise RetrievalIndexNotFoundError(document_version_id)
        return self.build(
            build_request.model_copy(
                update={"target_levels": target_levels},
                deep=True,
            )
        )

    def environment_for_version(
        self,
        document_version_id: str,
        *,
        environment: DeploymentEnvironment | None = None,
    ) -> DeploymentEnvironment:
        return self._resolve_environment(
            document_version_id=document_version_id,
            environment=environment,
        )

    def sync_document(
        self,
        *,
        environment: DeploymentEnvironment,
        document: DocumentRecord,
    ) -> None:
        self.documents[(environment, document.document_id)] = document

    def recall(self, payload: RetrievalRecallRequest) -> RetrievedCandidateCollection:
        query_terms = _tokenize(payload.query)
        active_version_ids = {
            document.current_version_id
            for (document_environment, _), document in self.documents.items()
            if document_environment == payload.environment
            if document.current_version_id is not None
        }
        candidates: list[RetrievedCandidate] = []

        for level in payload.enabled_unit_levels:
            for (environment, document_version_id, indexed_level), unit_ids in self.units_by_version_level.items():
                if environment != payload.environment:
                    continue
                if indexed_level != level or document_version_id not in active_version_ids:
                    continue
                for unit_id in unit_ids:
                    unit = self.units[unit_id]
                    score = _overlap_score(query_terms, unit.content)
                    if score <= 0:
                        continue
                    candidates.append(
                        RetrievedCandidate(
                            candidate_id=unit.unit_id,
                            document_id=unit.document_id,
                            document_version_id=unit.document_version_id,
                            recall_strategy=RetrievalStrategy.KEYWORD,
                            unit_level=unit.unit_level,
                            candidate_locator=unit.locator,
                            score=score,
                            trace_id=payload.trace_id,
                        )
                    )

        candidates.sort(
            key=lambda candidate: (
                -candidate.score,
                candidate.unit_level.value,
                candidate.candidate_id,
            )
        )
        return RetrievedCandidateCollection(candidates=candidates[: payload.top_k])

    def candidate_content(self, candidate_id: str) -> str | None:
        unit = self._lookup_unit(candidate_id)
        if unit is None:
            return None
        return unit.content

    def document_for_candidate(self, candidate_id: str) -> DocumentRecord | None:
        unit = self._lookup_unit(candidate_id)
        if unit is None:
            return None
        return self.documents.get((unit.environment, unit.document_id))

    def _resolve_environment(
        self,
        *,
        document_version_id: str,
        environment: DeploymentEnvironment | None,
    ) -> DeploymentEnvironment:
        if environment is not None:
            version_key = (environment, document_version_id)
            if version_key in self.document_versions or version_key in self.build_requests:
                return environment
            raise RetrievalIndexNotFoundError(document_version_id)

        matching_environments = {
            version_environment
            for version_environment, version_id in self.document_versions
            if version_id == document_version_id
        }
        if len(matching_environments) == 1:
            return next(iter(matching_environments))
        raise RetrievalIndexNotFoundError(document_version_id)

    def _replace_units_for_level(
        self,
        *,
        environment: DeploymentEnvironment,
        document_version_id: str,
        level: RetrievalUnitLevel,
        rebuilt_units: list[IndexedRetrievalUnit],
    ) -> None:
        key = (environment, document_version_id, level)
        existing_ids = self.units_by_version_level.get(key, [])
        for unit_id in existing_ids:
            self.units.pop(unit_id, None)

        self.units_by_version_level[key] = [
            unit.unit_id for unit in rebuilt_units
        ]
        for unit in rebuilt_units:
            self.units[unit.unit_id] = unit

    def _build_units_for_level(
        self,
        *,
        payload: RetrievalIndexBuildRequest,
        level: RetrievalUnitLevel,
    ) -> list[IndexedRetrievalUnit]:
        if level == RetrievalUnitLevel.DOCUMENT:
            return [self._document_unit(payload)]
        if level == RetrievalUnitLevel.SECTION:
            return [
                IndexedRetrievalUnit(
                    unit_id=self._scoped_unit_id(
                        environment=payload.environment,
                        unit_id=f"{payload.version.document_version_id}#section:{section.section_id}",
                    ),
                    document_id=payload.document.document_id,
                    document_version_id=payload.version.document_version_id,
                    unit_level=RetrievalUnitLevel.SECTION,
                    environment=payload.environment,
                    locator=f"section://{payload.version.document_version_id}/{section.section_id}",
                    content=f"{section.heading}\n{section.content}".strip(),
                )
                for section in payload.sections
            ]
        if level == RetrievalUnitLevel.CHUNK:
            return self._chunk_units(payload)
        raise ValueError(f"Unsupported retrieval unit level '{level}'.")

    def _document_unit(self, payload: RetrievalIndexBuildRequest) -> IndexedRetrievalUnit:
        document_text = "\n\n".join(
            f"{section.heading}\n{section.content}".strip()
            for section in payload.sections
        )
        return IndexedRetrievalUnit(
            unit_id=self._scoped_unit_id(
                environment=payload.environment,
                unit_id=f"{payload.version.document_version_id}#document",
            ),
            document_id=payload.document.document_id,
            document_version_id=payload.version.document_version_id,
            unit_level=RetrievalUnitLevel.DOCUMENT,
            environment=payload.environment,
            locator=f"document://{payload.version.document_version_id}",
            content=document_text,
        )

    def _chunk_units(self, payload: RetrievalIndexBuildRequest) -> list[IndexedRetrievalUnit]:
        chunk_units: list[IndexedRetrievalUnit] = []
        for section in payload.sections:
            fragments = [
                fragment.strip()
                for fragment in CHUNK_BOUNDARY_PATTERN.split(section.content)
                if fragment.strip()
            ]
            if not fragments:
                fragments = [section.content.strip()]
            for index, fragment in enumerate(fragments, start=1):
                chunk_units.append(
                    IndexedRetrievalUnit(
                        unit_id=self._scoped_unit_id(
                            environment=payload.environment,
                            unit_id=f"{payload.version.document_version_id}#chunk:{section.section_id}:{index}",
                        ),
                        document_id=payload.document.document_id,
                        document_version_id=payload.version.document_version_id,
                        unit_level=RetrievalUnitLevel.CHUNK,
                        environment=payload.environment,
                        locator=f"chunk://{payload.version.document_version_id}/{section.section_id}/{index}",
                        content=fragment,
                    )
                )
        return chunk_units

    @staticmethod
    def _scoped_unit_id(
        *,
        environment: DeploymentEnvironment,
        unit_id: str,
    ) -> str:
        return f"{environment.value}:{unit_id}"

    def _lookup_unit(self, candidate_id: str) -> IndexedRetrievalUnit | None:
        direct_match = self.units.get(candidate_id)
        if direct_match is not None:
            return direct_match
        suffix_matches = [
            unit
            for scoped_candidate_id, unit in self.units.items()
            if scoped_candidate_id.endswith(f":{candidate_id}")
        ]
        if len(suffix_matches) == 1:
            return suffix_matches[0]
        return None


def _tokenize(text: str) -> set[str]:
    return {match.group(0) for match in TOKEN_PATTERN.finditer(text.lower())}


def _overlap_score(query_terms: set[str], content: str) -> float:
    if not query_terms:
        return 0.0
    content_terms = _tokenize(content)
    return len(query_terms & content_terms) / len(query_terms)
