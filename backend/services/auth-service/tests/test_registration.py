import re

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.accounts import services
from apps.outbox.models import OutboxEvent
from apps.verification.models import EmailVerificationToken
from tests.contracts import assert_valid_event

pytestmark = pytest.mark.django_db

User = get_user_model()

REGISTER = "/api/v1/auth/register/"
VERIFY = "/api/v1/auth/verify-email/"
RESEND = "/api/v1/auth/verify-email/resend/"
PASSWORD = "correct horse battery staple"
ACCEPTED = {"detail": "verification_email_sent"}


def events(event_type=None):
    qs = OutboxEvent.objects.order_by("created_at")
    if event_type:
        qs = qs.filter(event_type=event_type)
    return [e.payload for e in qs]


def token_from_events(email):
    (event,) = [
        e for e in events("auth.email_verification_requested") if e["data"]["email"] == email
    ][-1:]
    return re.search(r"#token=([\w-]+)$", event["data"]["token_url"]).group(1)


def register(client, email="asha@example.com", password=PASSWORD, **extra):
    return client.post(
        REGISTER,
        {"email": email, "password": password, **extra},
        content_type="application/json",
    )


# --- register ----------------------------------------------------------------


def test_register_creates_unverified_user_and_events(client, settings):
    settings.FRONTEND_ORIGIN = "https://app.learndoot.example"
    response = register(client, "Asha@Example.COM", full_name="Asha Rao")

    assert response.status_code == 202
    assert response.json() == ACCEPTED
    assert "Set-Cookie" not in response.headers
    user = User.objects.get()
    assert user.email == "Asha@example.com"
    assert user.full_name == "Asha Rao"
    assert user.email_verified is False
    assert user.password.startswith("argon2$")

    registered, requested = events()
    for envelope in (registered, requested):
        assert_valid_event(envelope)
    assert registered["event_type"] == "auth.user_registered"
    assert registered["data"] == {"user_id": str(user.pk), "auth_method": "password"}
    assert requested["event_type"] == "auth.email_verification_requested"
    assert requested["data"]["email"] == user.email
    assert requested["data"]["token_url"].startswith(
        "https://app.learndoot.example/verify-email#token="
    )


def test_token_stored_hashed_only():
    services.register_user(email="hash@example.com", password=PASSWORD)
    raw = token_from_events("hash@example.com")
    token = EmailVerificationToken.objects.get()
    assert raw not in token.token_hash
    assert len(token.token_hash) == 64


def test_existing_email_is_indistinguishable(client, monkeypatch):
    register(client, "dup@example.com")
    calls = []
    monkeypatch.setattr(services, "make_password", lambda p: calls.append(p))

    response = register(client, "DUP@example.com")

    assert response.status_code == 202
    assert response.json() == ACCEPTED
    assert User.objects.count() == 1
    assert calls == [PASSWORD]  # equal hashing cost on the existing-account path
    (attempt,) = events("auth.registration_attempt_existing_email")
    assert_valid_event(attempt)
    assert attempt["data"] == {"user_id": str(User.objects.get().pk)}
    assert len(events("auth.email_verification_requested")) == 1


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"email": "not-an-email", "password": PASSWORD}, "email"),
        ({"email": "a@example.com"}, "password"),
        ({"email": "a@example.com", "password": "short"}, "password"),
        ({"email": "a@example.com", "password": "password1234"}, "password"),
        ({"email": "a@example.com", "password": PASSWORD, "full_name": "x" * 151}, "full_name"),
    ],
)
def test_register_validation(client, payload, field):
    response = client.post(REGISTER, payload, content_type="application/json")
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert field in error["details"]
    assert User.objects.count() == 0
    assert OutboxEvent.objects.count() == 0


def test_weak_password_rejected_even_for_existing_email(client):
    register(client, "taken@example.com")
    response = register(client, "taken@example.com", password="short")
    assert response.status_code == 400


def test_password_similar_to_email_rejected(client):
    response = register(client, "rajeshkumar@example.com", password="rajeshkumar@example.com")
    assert response.status_code == 400


def test_public_endpoint_ignores_bad_bearer(client):
    response = client.post(
        REGISTER,
        {"email": "b@example.com", "password": PASSWORD},
        content_type="application/json",
        HTTP_AUTHORIZATION="Bearer garbage",
    )
    assert response.status_code == 202


# --- verify ------------------------------------------------------------------


def verify(client, token):
    return client.post(VERIFY, {"token": token}, content_type="application/json")


def test_verify_marks_user_verified_and_emits(client):
    register(client)
    response = verify(client, token_from_events("asha@example.com"))

    assert response.status_code == 200
    assert response.json() == {"status": "verified"}
    user = User.objects.get()
    assert user.email_verified
    (verified,) = events("auth.user_email_verified")
    assert_valid_event(verified)
    assert verified["data"] == {"user_id": str(user.pk)}


def test_verify_is_idempotent(client):
    register(client)
    token = token_from_events("asha@example.com")
    verify(client, token)
    response = verify(client, token)
    assert response.status_code == 200
    assert response.json() == {"status": "already_verified"}
    assert len(events("auth.user_email_verified")) == 1


def test_verify_unknown_token(client):
    response = verify(client, "nope")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "token_invalid"


def test_verify_expired_token(client):
    register(client)
    token = token_from_events("asha@example.com")
    EmailVerificationToken.objects.update(expires_at=timezone.now())
    response = verify(client, token)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "token_expired"
    assert not User.objects.get().email_verified


def test_verify_rejects_token_after_email_change(client):
    register(client)
    token = token_from_events("asha@example.com")
    User.objects.update(email="new@example.com")
    response = verify(client, token)
    assert response.json()["error"]["code"] == "token_invalid"


# --- resend ------------------------------------------------------------------


def resend(client, email):
    return client.post(RESEND, {"email": email}, content_type="application/json")


def test_resend_issues_new_token_and_invalidates_old(client):
    register(client)
    old = token_from_events("asha@example.com")
    response = resend(client, "ASHA@example.com")
    new = token_from_events("asha@example.com")

    assert response.status_code == 202
    assert response.json() == ACCEPTED
    assert new != old
    assert verify(client, old).json()["error"]["code"] == "token_invalid"
    assert verify(client, new).json() == {"status": "verified"}


@pytest.mark.parametrize("case", ["unknown", "verified", "suspended"])
def test_resend_is_silent_when_not_applicable(client, case):
    if case != "unknown":
        register(client)
        if case == "verified":
            verify(client, token_from_events("asha@example.com"))
        else:
            User.objects.update(status="suspended")
    before = len(events("auth.email_verification_requested"))

    response = resend(client, "asha@example.com")

    assert response.status_code == 202
    assert response.json() == ACCEPTED
    assert len(events("auth.email_verification_requested")) == before


def test_purge_tokens(client):
    from datetime import timedelta

    from apps.verification.tasks import purge_tokens

    register(client)
    register(client, "other@example.com")
    old = timezone.now() - timedelta(days=8)
    EmailVerificationToken.objects.filter(email="asha@example.com").update(
        created_at=old - timedelta(days=1), expires_at=old
    )
    assert purge_tokens() == 1
    assert EmailVerificationToken.objects.get().email == "other@example.com"
