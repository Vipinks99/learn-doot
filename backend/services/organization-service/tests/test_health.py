import pytest


def test_liveness(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "organization-service"}


@pytest.mark.django_db
def test_readiness(client):
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json()["checks"]["database:default"] == "ok"


def test_correlation_id_is_propagated(client):
    response = client.get("/healthz", HTTP_X_REQUEST_ID="req-12345678")
    assert response["X-Request-ID"] == "req-12345678"


def test_invalid_correlation_id_is_replaced(client):
    response = client.get("/healthz", HTTP_X_REQUEST_ID="bad id\n")
    assert response["X-Request-ID"] != "bad id\n"
    assert len(response["X-Request-ID"]) == 32


def test_router_defaults_and_overrides(settings):
    from common.db_router import AppLabelRouter

    router = AppLabelRouter()
    settings.DATABASE_APP_ROUTES = {}
    assert router.allow_migrate("default", "any_app")
    settings.DATABASE_APP_ROUTES = {"any_app": "readmodel"}
    assert router.allow_migrate("readmodel", "any_app")
    assert not router.allow_migrate("default", "any_app")


def test_openapi_schema(client):
    response = client.get("/api/v1/organizations/openapi/")
    assert response.status_code == 200
