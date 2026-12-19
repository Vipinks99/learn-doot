# GENERATED from backend/shared/auth-client/test_jwt_auth.py. Do not edit; run sync_shared.py.
import json
import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.test import RequestFactory
from rest_framework import exceptions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from common.jwt_auth import (
    AccessTokenValidator,
    JWKSKeyResolver,
    JWTAuthentication,
    TokenError,
    TokenUser,
)

ISS = "test-issuer"
AUD = "test-audience"


def make_keypair(kid: str = "kid-1"):
    private = Ed25519PrivateKey.generate()
    jwk = jwt.algorithms.OKPAlgorithm.to_jwk(private.public_key(), as_dict=True)
    jwk.update(kid=kid, alg="EdDSA", use="sig")
    return private, jwk


PRIVATE, JWK = make_keypair()


class StaticResolver:
    """Test resolver: serves the module-level test key."""

    def __call__(self, kid):
        if kid != JWK["kid"]:
            raise TokenError("unknown_kid")
        return jwt.PyJWK(JWK).key


def make_token(*, private=PRIVATE, kid="kid-1", alg="EdDSA", drop=(), **overrides):
    now = int(time.time())
    claims = {
        "iss": ISS,
        "sub": str(uuid.uuid4()),
        "aud": [AUD],
        "iat": now,
        "nbf": now,
        "exp": now + 600,
        "jti": str(uuid.uuid4()),
        "typ": "access",
        "sid": str(uuid.uuid4()),
        "ver": 0,
    }
    claims.update(overrides)
    for name in drop:
        claims.pop(name)
    return jwt.encode(claims, private, algorithm=alg, headers={"kid": kid})


@pytest.fixture
def validator():
    return AccessTokenValidator(StaticResolver(), issuer=ISS, audience=AUD, leeway=30)


@pytest.fixture
def jwt_settings(settings):
    settings.JWT_ISSUER = ISS
    settings.JWT_AUDIENCE = AUD
    settings.JWT_LEEWAY_SECONDS = 30
    settings.JWT_KEY_RESOLVER = f"{__name__}.StaticResolver"
    return settings


# --- AccessTokenValidator ----------------------------------------------------


def test_valid_token(validator):
    token = make_token(sub="user-1")
    assert validator.validate(token)["sub"] == "user-1"


def test_expired_within_leeway_accepted(validator):
    now = int(time.time())
    validator.validate(make_token(iat=now - 700, nbf=now - 700, exp=now - 10))


@pytest.mark.parametrize(
    "token_kwargs",
    [
        pytest.param({"exp": int(time.time()) - 120}, id="expired"),
        pytest.param({"nbf": int(time.time()) + 120}, id="not-yet-valid"),
        pytest.param({"aud": ["other-service"]}, id="wrong-audience"),
        pytest.param({"iss": "evil"}, id="wrong-issuer"),
        pytest.param({"typ": "refresh"}, id="wrong-type"),
        pytest.param({"drop": ("jti",)}, id="missing-jti"),
        pytest.param({"drop": ("typ",)}, id="missing-typ"),
        pytest.param({"kid": "unknown"}, id="unknown-kid"),
        pytest.param({"private": make_keypair()[0]}, id="foreign-key"),
    ],
)
def test_invalid_tokens_rejected(validator, token_kwargs):
    with pytest.raises(TokenError):
        validator.validate(make_token(**token_kwargs))


def test_alg_none_rejected(validator):
    token = jwt.encode({"sub": "x"}, None, algorithm="none", headers={"kid": "kid-1"})
    with pytest.raises(TokenError):
        validator.validate(token)


def test_hmac_confusion_rejected(validator):
    token = jwt.encode({"sub": "x"}, json.dumps(JWK), algorithm="HS256", headers={"kid": "kid-1"})
    with pytest.raises(TokenError):
        validator.validate(token)


def test_missing_kid_rejected(validator):
    token = jwt.encode({"sub": "x"}, PRIVATE, algorithm="EdDSA")
    with pytest.raises(TokenError):
        validator.validate(token)


def test_tampered_signature_rejected(validator):
    head, payload, sig = make_token().split(".")
    tampered = sig[:-2] + ("AA" if not sig.endswith("AA") else "BB")
    with pytest.raises(TokenError):
        validator.validate(".".join([head, payload, tampered]))


@pytest.mark.parametrize("token", ["", "not-a-jwt", "a.b.c"])
def test_malformed_rejected(validator, token):
    with pytest.raises(TokenError):
        validator.validate(token)


# --- JWKSKeyResolver -------------------------------------------------------


class FakeJWKS:
    def __init__(self, keys):
        self.keys = keys
        self.calls = 0
        self.fail = False

    def __call__(self):
        self.calls += 1
        if self.fail:
            raise OSError("down")
        return {"keys": self.keys}


def test_resolver_caches_keys():
    fetch = FakeJWKS([JWK])
    resolver = JWKSKeyResolver("unused", fetch=fetch)
    assert resolver("kid-1") is not None
    assert resolver("kid-1") is not None
    assert fetch.calls == 1


def test_resolver_unknown_kid_refresh_is_rate_limited():
    fetch = FakeJWKS([JWK])
    resolver = JWKSKeyResolver("unused", fetch=fetch, min_refresh_interval=30)
    resolver("kid-1")
    for _ in range(5):
        with pytest.raises(TokenError):
            resolver("forged")
    assert fetch.calls == 1


def test_resolver_picks_up_new_key_after_interval():
    fetch = FakeJWKS([JWK])
    resolver = JWKSKeyResolver("unused", fetch=fetch, min_refresh_interval=0)
    resolver("kid-1")
    _, new_jwk = make_keypair("kid-2")
    fetch.keys = [JWK, new_jwk]
    assert resolver("kid-2") is not None
    assert fetch.calls == 2


def test_resolver_refreshes_when_stale():
    fetch = FakeJWKS([JWK])
    resolver = JWKSKeyResolver("unused", fetch=fetch, lifespan=0)
    resolver("kid-1")
    time.sleep(0.01)
    resolver("kid-1")
    assert fetch.calls == 2


def test_resolver_serves_cache_when_fetch_fails():
    fetch = FakeJWKS([JWK])
    resolver = JWKSKeyResolver("unused", fetch=fetch, lifespan=0)
    resolver("kid-1")
    fetch.fail = True
    assert resolver("kid-1") is not None


def test_resolver_without_cache_fails_closed():
    fetch = FakeJWKS([JWK])
    fetch.fail = True
    with pytest.raises(TokenError):
        JWKSKeyResolver("unused", fetch=fetch)("kid-1")


def test_resolver_ignores_non_signing_keys():
    enc_jwk = {**JWK, "use": "enc"}
    resolver = JWKSKeyResolver("unused", fetch=FakeJWKS([enc_jwk]))
    with pytest.raises(TokenError):
        resolver("kid-1")


def test_resolver_rejects_non_http_url():
    with pytest.raises(ValueError):
        JWKSKeyResolver("file:///etc/passwd")


# --- JWTAuthentication -------------------------------------------------------

rf = RequestFactory()


def test_no_header_is_anonymous(jwt_settings):
    assert JWTAuthentication().authenticate(rf.get("/")) is None


def test_other_scheme_is_ignored(jwt_settings):
    request = rf.get("/", HTTP_AUTHORIZATION="Basic Zm9vOmJhcg==")
    assert JWTAuthentication().authenticate(request) is None


def test_valid_bearer_authenticates(jwt_settings):
    request = rf.get("/", HTTP_AUTHORIZATION=f"Bearer {make_token(sub='user-42')}")
    user, claims = JWTAuthentication().authenticate(request)
    assert isinstance(user, TokenUser)
    assert user.id == "user-42"
    assert user.is_authenticated
    assert user.session_id == claims["sid"]


@pytest.mark.parametrize("header", ["Bearer", "Bearer a b", "Bearer not-a-jwt"])
def test_bad_bearer_fails(jwt_settings, header):
    with pytest.raises(exceptions.AuthenticationFailed) as excinfo:
        JWTAuthentication().authenticate(rf.get("/", HTTP_AUTHORIZATION=header))
    assert excinfo.value.get_codes() == "token_invalid"


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def _protected(request):
    return Response({"user": request.user.id})


def test_protected_view_requires_token(jwt_settings):
    response = _protected(rf.get("/"))
    assert response.status_code == 401
    assert response["WWW-Authenticate"] == 'Bearer realm="api"'


def test_protected_view_with_token(jwt_settings):
    response = _protected(rf.get("/", HTTP_AUTHORIZATION=f"Bearer {make_token(sub='u-1')}"))
    assert response.status_code == 200
    assert response.data == {"user": "u-1"}
