from datetime import UTC, datetime

from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import create_app
from backend.enterprise_knowledge_platform.retrieval_contracts import (
    RetrievalQueryRequest,
    RetrievalStrategy,
    RetrievalUnitLevel,
)
from backend.enterprise_knowledge_platform.settings import DeploymentEnvironment


def test_retrieval_pipeline_contract_endpoint_exposes_stage_order_and_contract_schemas() -> None:
    client = TestClient(create_app())

    response = client.get("/api/v1/retrieval/contracts/pipeline")

    assert response.status_code == 200
    body = response.json()
    assert body["stage_order"] == [
        "query_normalization",
        "policy_filtering",
        "recall",
        "fusion",
        "rerank",
    ]
    assert body["supported_recall_strategies"] == [
        "keyword",
        "semantic",
        "metadata",
        "structured",
    ]
    assert body["supported_recall_levels"] == ["section", "chunk", "document"]
    assert len(body["stage_contracts"]) == 5
    assert body["request_schema"]["title"] == "RetrievalQueryRequest"
    assert body["result_schema"]["title"] == "RetrievalPipelineResult"


def test_retrieval_request_schema_requires_explicit_prefilters_before_recall() -> None:
    client = TestClient(create_app())
    schema = client.get("/api/v1/retrieval/contracts/pipeline").json()["request_schema"]
    filters_ref = schema["properties"]["policy_filters"]["$ref"].split("/")[-1]
    controls_ref = schema["properties"]["stage_controls"]["$ref"].split("/")[-1]
    filter_properties = schema["$defs"][filters_ref]["properties"]
    control_properties = schema["$defs"][controls_ref]["properties"]

    assert set(filter_properties) == {
        "environment",
        "departments",
        "document_types",
        "allowed_version_labels",
        "valid_at",
        "permission_scope",
    }
    assert set(control_properties) == {
        "rerank_enabled",
        "enabled_recall_strategies",
        "enabled_recall_levels",
    }


def test_stage_contracts_keep_trace_fields_and_safe_fallbacks_explicit() -> None:
    client = TestClient(create_app())
    stage_contracts = client.get("/api/v1/retrieval/contracts/pipeline").json()["stage_contracts"]

    assert all(stage["required_trace_fields"] for stage in stage_contracts)
    rerank_contract = next(stage for stage in stage_contracts if stage["stage"] == "rerank")
    recall_contract = next(stage for stage in stage_contracts if stage["stage"] == "recall")
    assert "fused candidate order" in rerank_contract["fallback_behavior"]
    assert "remaining enabled paths continue" in recall_contract["fallback_behavior"]
    assert {"candidate_sources", "ranking_features", "rerank_reason"}.issubset(
        set(rerank_contract["required_trace_fields"])
    )


def test_rerank_schema_exposes_provider_and_candidate_source_metadata() -> None:
    client = TestClient(create_app())
    result_schema = client.get("/api/v1/retrieval/contracts/pipeline").json()["result_schema"]
    openapi = client.get("/openapi.json").json()
    reranked_candidate_schema = result_schema["$defs"]["RerankedCandidate"]["properties"]
    reranked_collection_ref = openapi["paths"]["/api/v1/retrieval/rerank"]["post"]["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
    reranked_collection_schema = openapi["components"]["schemas"][reranked_collection_ref]["properties"]

    assert {"candidate_sources", "ranking_features", "rerank_provider"}.issubset(
        set(reranked_candidate_schema)
    )
    assert {"provider", "fallback_applied", "candidates"} == set(reranked_collection_schema)


def test_retrieval_request_allows_disabling_rerank_or_restricting_to_one_recall_path() -> None:
    request = RetrievalQueryRequest(
        trace_id="trace-001",
        query="How does the VPN workflow work?",
        stage_controls={
            "rerank_enabled": False,
            "enabled_recall_strategies": [RetrievalStrategy.KEYWORD],
            "enabled_recall_levels": [RetrievalUnitLevel.DOCUMENT],
        },
        policy_filters={
            "environment": DeploymentEnvironment.DEVELOPMENT,
            "departments": ["it"],
            "document_types": ["runbook"],
            "allowed_version_labels": ["2026-Q2"],
            "valid_at": datetime(2026, 4, 17, 9, 0, tzinfo=UTC),
            "permission_scope": "department:it",
        },
    )

    assert request.stage_controls.rerank_enabled is False
    assert request.stage_controls.enabled_recall_strategies == [RetrievalStrategy.KEYWORD]
    assert request.stage_controls.enabled_recall_levels == [RetrievalUnitLevel.DOCUMENT]
