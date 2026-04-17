from datetime import UTC, datetime

from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import (
    canonical_document_id,
    canonical_document_version_id,
    create_app,
)


def build_index_request(
    *,
    source_key: str = "kb/security/password-policy",
    version_label: str = "v2",
    current_version_label: str | None = None,
    sections: list[dict[str, str]] | None = None,
    target_levels: list[str] | None = None,
) -> dict[str, object]:
    document_id = canonical_document_id(source_type="markdown", source_key=source_key)
    active_version_label = current_version_label or version_label
    document_version_id = canonical_document_version_id(
        document_id=document_id,
        version_label=version_label,
    )
    current_version_id = canonical_document_version_id(
        document_id=document_id,
        version_label=active_version_label,
    )
    return {
        "environment": "dev",
        "document": {
            "document_id": document_id,
            "title": "Password Policy",
            "source_type": "markdown",
            "source_key": source_key,
            "owner": {"owner_id": "u-321", "display_name": "Ada Lovelace"},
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
            "owner": {"owner_id": "u-321", "display_name": "Ada Lovelace"},
            "department": "security",
            "classification": "internal",
            "source_type": "markdown",
            "lifecycle_status": "active",
        },
        "sections": sections
        or [
            {
                "section_id": "reset",
                "heading": "Password Reset",
                "content": (
                    "Employees can reset passwords through the self service portal. "
                    "The portal records security confirmations."
                ),
            },
            {
                "section_id": "recovery",
                "heading": "Recovery Support",
                "content": "Security can restore access when multi factor authentication recovery is required.",
            },
        ],
        "target_levels": target_levels or ["section", "chunk", "document"],
    }


def build_recall_request(*, query: str) -> dict[str, object]:
    return {
        "trace_id": "trace-recall-001",
        "query": query,
        "environment": "dev",
        "enabled_unit_levels": ["section", "chunk", "document"],
        "top_k": 10,
    }


def level_map(payload: dict[str, object]) -> dict[str, dict[str, object]]:
    return {level["unit_level"]: level for level in payload["levels"]}


def test_retrieval_index_builds_section_chunk_and_document_units_for_one_version() -> None:
    client = TestClient(create_app())
    request_payload = build_index_request()

    build_response = client.post("/api/v1/retrieval/indexes/build", json=request_payload)

    assert build_response.status_code == 201
    body = build_response.json()
    levels = level_map(body)
    version_id = request_payload["version"]["document_version_id"]
    document_id = request_payload["document"]["document_id"]

    assert body["document_id"] == document_id
    assert body["document_version_id"] == version_id
    assert body["active_document_version_id"] == version_id
    assert levels["section"]["unit_count"] == 2
    assert levels["chunk"]["unit_count"] >= 2
    assert levels["document"]["unit_count"] == 1

    recall_response = client.post(
        "/api/v1/retrieval/recall",
        json=build_recall_request(query="password self service portal"),
    )

    assert recall_response.status_code == 200
    candidates = recall_response.json()["candidates"]
    assert {"section", "chunk", "document"}.issubset(
        {candidate["unit_level"] for candidate in candidates}
    )
    assert {candidate["document_id"] for candidate in candidates} == {document_id}
    assert {candidate["document_version_id"] for candidate in candidates} == {version_id}


def test_rebuilding_one_granularity_preserves_other_index_levels() -> None:
    client = TestClient(create_app())
    initial_request = build_index_request()
    initial_status = client.post("/api/v1/retrieval/indexes/build", json=initial_request).json()
    initial_levels = level_map(initial_status)

    rebuild_response = client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            sections=[
                {
                    "section_id": "rotation",
                    "heading": "Password Rotation",
                    "content": "Security requires password rotation every ninety days.",
                }
            ],
            target_levels=["section"],
        ),
    )

    assert rebuild_response.status_code == 201
    version_id = initial_request["version"]["document_version_id"]
    status_response = client.get(f"/api/v1/retrieval/indexes/{version_id}")

    assert status_response.status_code == 200
    rebuilt_levels = level_map(status_response.json())
    assert rebuilt_levels["section"]["unit_count"] == 1
    assert rebuilt_levels["section"]["unit_ids"] != initial_levels["section"]["unit_ids"]
    assert rebuilt_levels["chunk"]["unit_ids"] == initial_levels["chunk"]["unit_ids"]
    assert rebuilt_levels["document"]["unit_ids"] == initial_levels["document"]["unit_ids"]


def test_recall_tracks_the_document_current_version_after_rollback() -> None:
    client = TestClient(create_app())
    legacy_request = build_index_request(
        version_label="v1",
        current_version_label="v1",
        sections=[
            {
                "section_id": "legacy",
                "heading": "Legacy Password Policy",
                "content": "Password policy uses a legacy password vault. Employees contact the help desk.",
            },
            {
                "section_id": "legacy-recovery",
                "heading": "Legacy Recovery",
                "content": "Recovery requires a help desk callback.",
            },
        ],
    )
    modern_request = build_index_request(
        version_label="v2",
        current_version_label="v2",
        sections=[
            {
                "section_id": "modern",
                "heading": "Modern Password Policy",
                "content": "Password policy uses a self service password portal. Employees reset credentials online.",
            },
            {
                "section_id": "modern-recovery",
                "heading": "Modern Recovery",
                "content": "Recovery uses the portal for security verification.",
            },
        ],
    )

    client.post("/api/v1/retrieval/indexes/build", json=legacy_request)
    client.post("/api/v1/retrieval/indexes/build", json=modern_request)
    version_v1 = legacy_request["version"]["document_version_id"]
    version_v2 = modern_request["version"]["document_version_id"]

    modern_recall = client.post(
        "/api/v1/retrieval/recall",
        json=build_recall_request(query="password policy employees recovery"),
    )

    assert modern_recall.status_code == 200
    modern_candidates = modern_recall.json()["candidates"]
    assert modern_candidates
    assert {candidate["document_version_id"] for candidate in modern_candidates} == {version_v2}
    assert {"section", "chunk", "document"}.issubset(
        {candidate["unit_level"] for candidate in modern_candidates}
    )

    rollback_response = client.post(
        "/api/v1/retrieval/indexes/build",
        json=build_index_request(
            version_label="v1",
            current_version_label="v1",
            sections=legacy_request["sections"],
        ),
    )

    assert rollback_response.status_code == 201
    assert rollback_response.json()["active_document_version_id"] == version_v1

    legacy_recall = client.post(
        "/api/v1/retrieval/recall",
        json=build_recall_request(query="password policy employees recovery"),
    )

    assert legacy_recall.status_code == 200
    legacy_candidates = legacy_recall.json()["candidates"]
    assert legacy_candidates
    assert {candidate["document_version_id"] for candidate in legacy_candidates} == {version_v1}
    assert {"section", "chunk", "document"}.issubset(
        {candidate["unit_level"] for candidate in legacy_candidates}
    )
