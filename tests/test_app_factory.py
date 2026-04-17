import pytest
from fastapi.testclient import TestClient

from backend.enterprise_knowledge_platform import AppSettings, DOMAIN_NAMES, create_app
from backend.enterprise_knowledge_platform.tracing import TRACE_HEADER


def test_openapi_documents_every_domain_route() -> None:
    client = TestClient(create_app())

    response = client.get("/openapi.json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    for domain in DOMAIN_NAMES:
        assert f"/api/v1/{domain}/capability" in paths


def test_each_domain_router_exposes_a_capability_endpoint() -> None:
    client = TestClient(create_app())

    for domain in DOMAIN_NAMES:
        response = client.get(
            f"/api/v1/{domain}/capability",
            headers={TRACE_HEADER: f"{domain}-trace"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["domain"] == domain
        assert body["status"] == "planned"
        assert response.headers[TRACE_HEADER] == f"{domain}-trace"


@pytest.mark.parametrize("disabled_domain", DOMAIN_NAMES)
def test_domain_router_can_be_disabled_without_breaking_startup(disabled_domain: str) -> None:
    enabled_domains = [domain for domain in DOMAIN_NAMES if domain != disabled_domain]
    settings = AppSettings.with_enabled_domains(enabled_domains)
    client = TestClient(create_app(settings))

    health = client.get("/healthz", headers={TRACE_HEADER: "regression-trace"})

    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert disabled_domain not in health.json()["enabled_domains"]
    assert health.headers[TRACE_HEADER] == "regression-trace"
    assert client.get(f"/api/v1/{disabled_domain}/capability").status_code == 404
    assert client.get(f"/api/v1/{enabled_domains[0]}/capability").status_code == 200


def test_validation_errors_use_the_shared_error_envelope() -> None:
    app = create_app()

    @app.get("/probe")
    async def probe(limit: int) -> dict[str, int]:
        return {"limit": limit}

    client = TestClient(app, raise_server_exceptions=False)
    response = client.get("/probe", params={"limit": "not-an-int"}, headers={TRACE_HEADER: "validation-trace"})

    assert response.status_code == 422
    assert response.headers[TRACE_HEADER] == "validation-trace"
    body = response.json()["error"]
    assert body["code"] == "validation_error"
    assert body["trace_id"] == "validation-trace"


def test_internal_errors_keep_the_trace_identifier() -> None:
    app = create_app()

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("boom")

    client = TestClient(app, raise_server_exceptions=False)
    response = client.get("/boom", headers={TRACE_HEADER: "internal-trace"})

    assert response.status_code == 500
    body = response.json()["error"]
    assert body["code"] == "internal_error"
    assert body["trace_id"] == "internal-trace"
