import pytest

from apps.security.keys import bootstrap_signing_key, generate_next_key, promote_next_key
from apps.security.models import SigningKey, SigningKeyStatus

pytestmark = pytest.mark.django_db

URL = "/api/v1/auth/.well-known/jwks.json"


def test_jwks_empty(client):
    response = client.get(URL)
    assert response.status_code == 200
    assert response.json() == {"keys": []}


def test_jwks_publishes_next_active_retiring_not_retired(client, key_dir):
    retired = bootstrap_signing_key()
    retiring = generate_next_key()
    promote_next_key(force=True)  # retiring is now active, retired is retiring
    SigningKey.objects.filter(pk=retired.pk).update(status=SigningKeyStatus.RETIRED)
    active = SigningKey.objects.get(status=SigningKeyStatus.ACTIVE)
    nxt = generate_next_key()
    promote_next_key(force=True)  # nxt active, previous active retiring
    newest = generate_next_key()

    kids = {k["kid"] for k in client.get(URL).json()["keys"]}
    assert kids == {active.kid, nxt.kid, newest.kid}
    assert retired.kid not in kids
    assert retiring.kid == active.kid


def test_jwks_shape_and_caching(client, key_dir, settings):
    settings.JWKS_MAX_AGE_SECONDS = 300
    key = bootstrap_signing_key()
    response = client.get(URL)
    assert response["Cache-Control"] == "public, max-age=300"
    (jwk,) = response.json()["keys"]
    assert jwk == key.public_jwk
    assert jwk["kty"] == "OKP" and jwk["crv"] == "Ed25519" and jwk["use"] == "sig"
    assert "d" not in jwk


def test_jwks_ignores_bad_bearer(client):
    response = client.get(URL, HTTP_AUTHORIZATION="Bearer garbage")
    assert response.status_code == 200


def test_health_ignores_bad_bearer(client):
    assert client.get("/healthz", HTTP_AUTHORIZATION="Bearer garbage").status_code == 200
