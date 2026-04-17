from datetime import UTC, datetime

from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import (
    canonical_document_id,
    canonical_document_version_id,
    create_app,
)


def build_candidate(
    *,
    candidate_id: str,
    document_suffix: str,
    environment: str = "dev",
    department: str = "it",
    document_type: str = "runbook",
    access_scope: str = "department:it",
    version_label: str = "2026-Q2",
    effective_at: datetime | None = None,
    expires_at: datetime | None = None,
) -> dict[str, object]:
    source_key = f"docs/{document_suffix}"
    document_id = canonical_document_id(source_type="markdown", source_key=source_key)
    resolved_effective_at = effective_at or datetime(2026, 4, 1, 9, 0, tzinfo=UTC)
    return {
        "candidate_id": candidate_id,
        "trace_id": "trace-retrieval-001",
        "environment": environment,
        "department": department,
        "document_type": document_type,
        "access_scope": access_scope,
        "recall_strategy": "keyword",
        "unit_level": "document",
        "candidate_locator": f"locator://{document_suffix}",
        "version": {
            "document_id": document_id,
            "document_version_id": canonical_document_version_id(
                document_id=document_id,
                version_label=version_label,
            ),
            "version_label": version_label,
            "effective_at": resolved_effective_at.isoformat(),
            "expires_at": None if expires_at is None else expires_at.isoformat(),
            "owner": {"owner_id": "u-321", "display_name": "Ada Lovelace"},
            "department": department,
            "classification": "internal",
            "source_type": "markdown",
            "lifecycle_status": "active",
        },
    }


def build_prefilter_request(candidates: list[dict[str, object]]) -> dict[str, object]:
    return {
        "trace_id": "trace-retrieval-001",
        "filters": {
            "environment": "dev",
            "departments": ["it"],
            "document_types": ["runbook"],
            "allowed_version_labels": ["2026-Q2"],
            "valid_at": datetime(2026, 4, 17, 9, 0, tzinfo=UTC).isoformat(),
            "permission_scope": "department:it",
        },
        "candidates": candidates,
    }


def test_prefilter_excludes_out_of_scope_candidates_before_rerank() -> None:
    client = TestClient(create_app())
    response = client.post(
        "/api/v1/retrieval/prefilter",
        json=build_prefilter_request(
            [
                build_candidate(candidate_id="cand-eligible", document_suffix="eligible"),
                build_candidate(
                    candidate_id="cand-department",
                    document_suffix="dept",
                    department="finance",
                ),
                build_candidate(
                    candidate_id="cand-environment",
                    document_suffix="env",
                    environment="test",
                ),
                build_candidate(
                    candidate_id="cand-version",
                    document_suffix="version",
                    version_label="2026-Q1",
                ),
                build_candidate(
                    candidate_id="cand-expired",
                    document_suffix="expired",
                    expires_at=datetime(2026, 4, 10, 9, 0, tzinfo=UTC),
                ),
                build_candidate(
                    candidate_id="cand-permission",
                    document_suffix="permission",
                    access_scope="department:finance",
                ),
            ]
        ),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["trace_id"] == "trace-retrieval-001"
    assert [candidate["candidate_id"] for candidate in body["eligible_candidates"]] == ["cand-eligible"]
    assert {
        filtered["candidate"]["candidate_id"]: filtered["reason"]
        for filtered in body["filtered_candidates"]
    } == {
        "cand-department": "department_out_of_scope",
        "cand-environment": "environment_mismatch",
        "cand-version": "version_out_of_scope",
        "cand-expired": "not_currently_active",
        "cand-permission": "permission_denied",
    }


def test_prefilter_allows_public_candidates_and_future_versions_fail_time_checks() -> None:
    client = TestClient(create_app())
    response = client.post(
        "/api/v1/retrieval/prefilter",
        json=build_prefilter_request(
            [
                build_candidate(
                    candidate_id="cand-public",
                    document_suffix="public",
                    access_scope="public",
                ),
                build_candidate(
                    candidate_id="cand-future",
                    document_suffix="future",
                    effective_at=datetime(2026, 5, 1, 9, 0, tzinfo=UTC),
                ),
            ]
        ),
    )

    assert response.status_code == 200
    body = response.json()
    assert [candidate["candidate_id"] for candidate in body["eligible_candidates"]] == ["cand-public"]
    assert body["filtered_candidates"][0]["candidate"]["candidate_id"] == "cand-future"
    assert body["filtered_candidates"][0]["reason"] == "not_currently_active"
