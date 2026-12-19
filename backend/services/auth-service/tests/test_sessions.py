import uuid
from datetime import timedelta
from http.cookies import SimpleCookie

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone

from apps.accounts import services as account_services
from apps.auth_sessions.models import RefreshSession, SessionStatus
from apps.auth_sessions.services import expire_sessions
from apps.outbox.models import OutboxEvent
from apps.security.keys import bootstrap_signing_key
from common.jwt_auth import get_validator
from tests.contracts import assert_valid_event

pytestmark = pytest.mark.django_db

User = get_user_model()
PASSWORD = "correct horse battery staple"
CSRF = {"HTTP_X_REQUESTED_WITH": "learndoot-web"}
BASE = "/api/v1/auth/"


@pytest.fixture(autouse=True)
def signing_key(key_dir):
    return bootstrap_signing_key()


@pytest.fixture
def user():
    return User.objects.create_user(
        "asha@example.com", PASSWORD, full_name="Asha", email_verified_at=timezone.now()
    )


@pytest.fixture
def web():
    return Client(**CSRF)


def login(client, email="asha@example.com", password=PASSWORD, **extra):
    return client.post(
        f"{BASE}login/",
        {"email": email, "password": password},
        content_type="application/json",
        **extra,
    )


def refresh(client, **extra):
    return client.post(f"{BASE}token/refresh/", **extra)


def cookie_of(response) -> str:
    return response.cookies["ld_rt"].value


def revoked_events():
    return [
        e.payload
        for e in OutboxEvent.objects.filter(event_type="auth.sessions_revoked").order_by(
            "created_at"
        )
    ]


# --- login -------------------------------------------------------------------


def test_login_success(web, user):
    response = login(web, "ASHA@example.com")

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 600
    assert body["user"] == {
        "id": str(user.pk),
        "email": user.email,
        "full_name": "Asha",
        "email_verified": True,
    }
    assert response["Cache-Control"] == "no-store"

    morsel = response.cookies["ld_rt"]
    assert morsel["httponly"] and morsel["secure"]
    assert morsel["samesite"] == "Strict"
    assert morsel["path"] == "/api/v1/auth/"
    assert 0 < int(morsel["max-age"]) <= 14 * 86400

    session = RefreshSession.objects.get()
    assert session.token_hash != morsel.value
    assert session.status == SessionStatus.ACTIVE
    claims = get_validator().validate(body["access_token"])
    assert claims["sid"] == str(session.family_id)
    assert claims["amr"] == ["pwd"]

    user.refresh_from_db()
    assert user.last_login is not None


def test_login_requires_csrf_header(user):
    response = login(Client())
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"


def test_login_rejects_foreign_origin(web, user, settings):
    settings.AUTH_ALLOWED_ORIGINS = ["https://app.learndoot.example"]
    assert login(web, HTTP_ORIGIN="https://evil.example").status_code == 403
    assert login(web, HTTP_ORIGIN="https://app.learndoot.example").status_code == 200


def test_unknown_email_and_wrong_password_look_identical(web, user, monkeypatch):
    calls = []
    real = account_services.make_password
    monkeypatch.setattr(account_services, "make_password", lambda p: calls.append(p) or real(p))

    unknown = login(web, "nobody@example.com")
    wrong = login(web, password="wrong password here")

    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json()["error"]["code"] == wrong.json()["error"]["code"] == "invalid_credentials"
    assert unknown.json()["error"]["message"] == wrong.json()["error"]["message"]
    assert calls == [PASSWORD]  # dummy hash on the unknown-email path
    assert "ld_rt" not in unknown.cookies


def test_lockout_after_threshold(web, user, settings):
    settings.LOGIN_LOCKOUT_THRESHOLD = 3
    settings.LOGIN_LOCKOUT_BASE_SECONDS = 900
    for _ in range(3):
        assert login(web, password="wrong password here").status_code == 401

    response = login(web)  # correct password, but locked
    assert response.status_code == 423
    error = response.json()["error"]
    assert error["code"] == "account_locked"
    assert 890 < error["details"]["retry_after_seconds"] <= 901

    User.objects.update(locked_until=timezone.now() - timedelta(seconds=1))
    assert login(web).status_code == 200
    user.refresh_from_db()
    assert user.failed_login_count == 0
    assert user.locked_until is None


def test_lockout_doubles_and_caps(settings):
    settings.LOGIN_LOCKOUT_THRESHOLD = 10
    settings.LOGIN_LOCKOUT_BASE_SECONDS = 900
    settings.LOGIN_LOCKOUT_MAX_SECONDS = 86400
    lock = account_services._lockout_duration
    assert lock(9) is None
    assert lock(10) == timedelta(seconds=900)
    assert lock(15) is None
    assert lock(20) == timedelta(seconds=1800)
    assert lock(200) == timedelta(seconds=86400)


def test_unverified_user_gets_specific_error_only_with_correct_password(web, user):
    User.objects.update(email_verified_at=None)
    assert (
        login(web, password="wrong password here").json()["error"]["code"] == "invalid_credentials"
    )
    response = login(web)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "email_not_verified"
    assert RefreshSession.objects.count() == 0


@pytest.mark.parametrize("status", ["suspended", "deactivated"])
def test_inactive_user_cannot_login(web, user, status):
    User.objects.update(status=status)
    response = login(web)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "account_inactive"


# --- refresh -----------------------------------------------------------------


def test_refresh_rotates(web, user):
    first = cookie_of(login(web))
    response = refresh(web)

    assert response.status_code == 200
    second = cookie_of(response)
    assert second != first
    old, new = RefreshSession.objects.order_by("issued_at")
    assert old.status == SessionStatus.ROTATED
    assert new.status == SessionStatus.ACTIVE
    assert new.parent_id == old.id
    assert new.family_id == old.family_id
    assert get_validator().validate(response.json()["access_token"])["sid"] == str(new.family_id)


def test_refresh_requires_csrf_header(user):
    client = Client()
    client.cookies = SimpleCookie({"ld_rt": "anything"})
    assert refresh(client).json()["error"]["code"] == "csrf_failed"


@pytest.mark.parametrize("cookie", [None, "unknown-token"])
def test_refresh_without_valid_cookie(web, cookie):
    if cookie:
        web.cookies = SimpleCookie({"ld_rt": cookie})
    response = refresh(web)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_invalid"
    assert response.cookies["ld_rt"].value == ""  # cleared


def test_reuse_after_grace_revokes_family(web, user, settings):
    stolen = cookie_of(login(web))
    refresh(web)  # legitimate rotation
    legit = web.cookies["ld_rt"].value
    RefreshSession.objects.filter(status=SessionStatus.ROTATED).update(
        rotated_at=timezone.now() - timedelta(seconds=settings.REFRESH_REUSE_GRACE_SECONDS + 1)
    )

    attacker = Client(**CSRF)
    attacker.cookies = SimpleCookie({"ld_rt": stolen})
    response = refresh(attacker)

    assert response.status_code == 401
    assert not RefreshSession.objects.filter(status=SessionStatus.ACTIVE).exists()
    (event,) = revoked_events()
    assert_valid_event(event)
    assert event["data"]["reason"] == "reuse_detected"
    assert event["data"]["scope"] == "family"

    victim = Client(**CSRF)
    victim.cookies = SimpleCookie({"ld_rt": legit})
    assert refresh(victim).status_code == 401  # the whole family is gone


def test_reuse_within_grace_rotates_live_child(web, user):
    original = cookie_of(login(web))
    refresh(web)  # tab A rotates
    tab_b = Client(**CSRF)
    tab_b.cookies = SimpleCookie({"ld_rt": original})

    response = refresh(tab_b)  # tab B raced with the old cookie

    assert response.status_code == 200
    statuses = list(RefreshSession.objects.order_by("issued_at").values_list("status", flat=True))
    assert statuses == [SessionStatus.ROTATED, SessionStatus.ROTATED, SessionStatus.ACTIVE]
    assert revoked_events() == []


def test_expired_session(web, user):
    login(web)
    past = timezone.now() - timedelta(days=2)
    RefreshSession.objects.update(issued_at=past, expires_at=timezone.now() - timedelta(seconds=1))
    response = refresh(web)
    assert response.status_code == 401
    assert RefreshSession.objects.get().status == SessionStatus.EXPIRED


def test_absolute_lifetime_caps_rotation(web, user, settings):
    settings.REFRESH_IDLE_TTL_SECONDS = 14 * 86400
    settings.REFRESH_ABSOLUTE_TTL_SECONDS = 60 * 86400
    login(web)
    started = timezone.now() - timedelta(days=55)
    RefreshSession.objects.update(family_started_at=started, issued_at=started)
    refresh(web)
    child = RefreshSession.objects.get(status=SessionStatus.ACTIVE)
    assert child.expires_at == started + timedelta(days=60)


def test_suspended_user_cannot_refresh(web, user):
    login(web)
    User.objects.update(status="suspended")
    assert refresh(web).status_code == 401
    assert RefreshSession.objects.get().status == SessionStatus.REVOKED
    assert revoked_events()[0]["data"]["reason"] == "account_suspended"


# --- logout --------------------------------------------------------------------


def test_logout_revokes_family_and_clears_cookie(web, user):
    login(web)
    response = web.post(f"{BASE}logout/")
    assert response.status_code == 204
    assert response.cookies["ld_rt"].value == ""
    assert RefreshSession.objects.get().status == SessionStatus.REVOKED
    (event,) = revoked_events()
    assert_valid_event(event)
    assert event["data"]["reason"] == "logout"


def test_logout_is_idempotent(web):
    assert web.post(f"{BASE}logout/").status_code == 204
    assert revoked_events() == []


def test_logout_requires_csrf_header():
    assert Client().post(f"{BASE}logout/").status_code == 403


def bearer(token):
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def test_logout_all(user):
    phone, laptop = Client(**CSRF), Client(**CSRF)
    token = login(phone).json()["access_token"]
    login(laptop)

    response = phone.post(f"{BASE}logout-all/", **bearer(token))

    assert response.status_code == 204
    assert not RefreshSession.objects.filter(status=SessionStatus.ACTIVE).exists()
    user.refresh_from_db()
    assert user.token_version == 1
    (event,) = revoked_events()
    assert_valid_event(event)
    assert event["data"]["scope"] == "all"
    assert len(event["data"]["family_ids"]) == 2


def test_logout_all_requires_access_token(web):
    response = web.post(f"{BASE}logout-all/")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


# --- sessions ------------------------------------------------------------------


def test_list_sessions_marks_current_and_masks_ip(user):
    phone, laptop = Client(**CSRF), Client(**CSRF)
    token = login(phone, REMOTE_ADDR="203.0.113.77", HTTP_USER_AGENT="Phone").json()["access_token"]
    login(laptop, HTTP_USER_AGENT="Laptop")
    other = User.objects.create_user(
        "other@example.com", PASSWORD, email_verified_at=timezone.now()
    )
    login(Client(**CSRF), email=other.email)

    response = phone.get(f"{BASE}sessions/", **bearer(token))

    assert response.status_code == 200
    results = response.json()["results"]
    assert {r["user_agent"] for r in results} == {"Phone", "Laptop"}
    current = [r for r in results if r["current"]]
    assert len(current) == 1
    assert current[0]["user_agent"] == "Phone"
    assert current[0]["ip_network"] == "203.0.113.0/24"
    assert current[0]["auth_method"] == "password"


def test_revoke_own_session(user):
    phone, laptop = Client(**CSRF), Client(**CSRF)
    token = login(phone).json()["access_token"]
    login(laptop)
    laptop_family = RefreshSession.objects.order_by("issued_at").last().family_id

    response = phone.delete(f"{BASE}sessions/{laptop_family}/", **bearer(token))

    assert response.status_code == 204
    assert RefreshSession.objects.get(family_id=laptop_family).status == SessionStatus.REVOKED
    assert refresh(laptop).status_code == 401


def test_cannot_revoke_someone_elses_session(user):
    token = login(Client(**CSRF)).json()["access_token"]
    other = User.objects.create_user(
        "other@example.com", PASSWORD, email_verified_at=timezone.now()
    )
    login(Client(**CSRF), email=other.email)
    other_family = RefreshSession.objects.get(user=other).family_id

    for family in (other_family, uuid.uuid4()):
        response = Client().delete(f"{BASE}sessions/{family}/", **bearer(token))
        assert response.status_code == 404
    assert RefreshSession.objects.get(user=other).status == SessionStatus.ACTIVE


def test_expire_sessions_task(web, user):
    login(web)
    past = timezone.now() - timedelta(days=2)
    RefreshSession.objects.update(issued_at=past, expires_at=timezone.now() - timedelta(seconds=1))
    assert expire_sessions() == 1
    assert RefreshSession.objects.get().status == SessionStatus.EXPIRED
