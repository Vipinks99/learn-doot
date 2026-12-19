import uuid

import jwt
import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone

from apps.security.keys import bootstrap_signing_key, generate_next_key, promote_next_key
from apps.security.models import SigningKeyStatus
from apps.security.tokens import issue_access_token
from common.jwt_auth import TokenError, get_validator

pytestmark = pytest.mark.django_db

User = get_user_model()


@pytest.fixture
def user():
    return User.objects.create_user("asha@example.com", email_verified_at=timezone.now())


@pytest.fixture
def active_key(key_dir):
    return bootstrap_signing_key()


def test_issue_requires_active_key(user):
    with pytest.raises(ImproperlyConfigured):
        issue_access_token(user, session_id=uuid.uuid4(), auth_method="password")


def test_issue_rejects_unknown_auth_method(user, active_key):
    with pytest.raises(ValueError):
        issue_access_token(user, session_id=uuid.uuid4(), auth_method="sms")


def test_token_claims_and_header(user, active_key, settings):
    sid = uuid.uuid4()
    issued = issue_access_token(user, session_id=sid, auth_method="password")

    header = jwt.get_unverified_header(issued.token)
    assert header == {"alg": "EdDSA", "kid": active_key.kid, "typ": "JWT"}

    claims = get_validator().validate(issued.token)
    assert claims["sub"] == str(user.pk)
    assert claims["iss"] == settings.JWT_ISSUER
    assert claims["aud"] == [settings.JWT_AUDIENCE]
    assert claims["sid"] == str(sid)
    assert claims["typ"] == "access"
    assert claims["amr"] == ["pwd"]
    assert claims["email_verified"] is True
    assert claims["ver"] == user.token_version
    assert claims["exp"] - claims["iat"] == settings.ACCESS_TOKEN_TTL_SECONDS == issued.expires_in
    assert claims["jti"] == issued.jti
    assert int(issued.expires_at.timestamp()) == claims["exp"]


def test_token_carries_no_personal_data_or_roles(user, active_key):
    issued = issue_access_token(user, session_id=uuid.uuid4(), auth_method="google")
    claims = jwt.decode(issued.token, options={"verify_signature": False})
    assert claims["amr"] == ["fed"]
    assert not {"email", "name", "full_name", "roles", "organization_id"} & set(claims)


def test_tokens_from_retiring_key_still_validate(user, active_key):
    old_token = issue_access_token(user, session_id=uuid.uuid4(), auth_method="password").token
    generate_next_key()
    promote_next_key(force=True)
    assert get_validator().validate(old_token)["sub"] == str(user.pk)


def test_tokens_from_retired_key_rejected(user, active_key):
    old_token = issue_access_token(user, session_id=uuid.uuid4(), auth_method="password").token
    active_key.status = SigningKeyStatus.RETIRED
    active_key.save()
    with pytest.raises(TokenError):
        get_validator().validate(old_token)


def test_bearer_token_authenticates_against_auth_service(client, user, active_key):
    from rest_framework.decorators import api_view
    from rest_framework.response import Response
    from rest_framework.test import APIRequestFactory

    @api_view(["GET"])
    def whoami(request):
        return Response({"id": request.user.id})

    token = issue_access_token(user, session_id=uuid.uuid4(), auth_method="password").token
    request = APIRequestFactory().get("/", HTTP_AUTHORIZATION=f"Bearer {token}")
    response = whoami(request)
    assert response.status_code == 200
    assert response.data == {"id": str(user.pk)}
