import pytest
from django.test import Client

pytestmark = pytest.mark.urls("tests.error_urls")

RID = "req-test-0001"


def _error(response):
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details", "request_id"}
    assert body["error"]["request_id"] == RID
    return body["error"]


def test_validation_error(client):
    response = client.post(
        "/validation", {"email": "nope"}, content_type="application/json", HTTP_X_REQUEST_ID=RID
    )
    assert response.status_code == 400
    error = _error(response)
    assert error["code"] == "validation_error"
    assert "email" in error["details"]


def test_permission_denied(client):
    # No authentication classes are configured until JWT auth lands (slice 2).
    response = client.get("/protected", HTTP_X_REQUEST_ID=RID)
    assert response.status_code == 403
    assert _error(response)["code"] == "permission_denied"


def test_service_error(client):
    response = client.get("/domain", HTTP_X_REQUEST_ID=RID)
    assert response.status_code == 423
    error = _error(response)
    assert error == {
        "code": "account_locked",
        "message": "Account is locked.",
        "details": {"a": 1},
        "request_id": RID,
    }


def test_api_not_found(client):
    response = client.get("/not-found", HTTP_X_REQUEST_ID=RID)
    assert response.status_code == 404
    assert _error(response)["code"] == "not_found"


def test_throttled_includes_retry_after(client):
    response = client.get("/throttled", HTTP_X_REQUEST_ID=RID)
    assert response.status_code == 429
    error = _error(response)
    assert error["code"] == "throttled"
    assert error["details"] == {"retry_after_seconds": 42}


def test_unknown_route_returns_json_404(client, settings):
    settings.DEBUG = False
    response = client.get("/missing", HTTP_X_REQUEST_ID=RID)
    assert response.status_code == 404
    assert _error(response)["code"] == "not_found"


def test_unhandled_exception_returns_json_500(settings):
    settings.DEBUG = False
    client = Client(raise_request_exception=False)
    response = client.get("/crash", HTTP_X_REQUEST_ID=RID)
    assert response.status_code == 500
    assert _error(response)["code"] == "internal_error"
