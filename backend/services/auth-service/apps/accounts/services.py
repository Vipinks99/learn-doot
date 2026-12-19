"""Registration and email-verification use cases (Auth LLD §5.1, §5.2)."""

from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.outbox.events import record_event
from apps.verification.models import EmailVerificationToken
from apps.verification.tokens import hash_token, new_token
from common.exceptions import ServiceError

from .models import UserStatus

User = get_user_model()


@dataclass(frozen=True)
class VerificationResult:
    status: str  # "verified" | "already_verified"


def _verification_link(raw_token: str) -> str:
    # Fragment, not query string: never sent to servers or leaked via Referer.
    return f"{settings.FRONTEND_ORIGIN.rstrip('/')}/verify-email#token={raw_token}"


def _issue_verification(user, *, ip: str | None) -> None:
    """Replace any outstanding token and emit the email request event. Requires atomic."""
    EmailVerificationToken.objects.filter(user=user, consumed_at__isnull=True).delete()
    raw, token_hash = new_token()
    now = timezone.now()
    token = EmailVerificationToken.objects.create(
        user=user,
        token_hash=token_hash,
        email=user.email,
        expires_at=now + timedelta(seconds=settings.EMAIL_VERIFICATION_TTL_SECONDS),
        requested_ip=ip,
    )
    record_event(
        "auth.email_verification_requested",
        {
            "user_id": str(user.pk),
            "email": user.email,
            "token_url": _verification_link(raw),
            "expires_at": token.expires_at.isoformat().replace("+00:00", "Z"),
        },
        aggregate_id=user.pk,
        actor_user_id=str(user.pk),
    )


def register_user(*, email: str, password: str, full_name: str = "", ip: str | None = None):
    """Create an unverified account, or quietly notify the owner of an existing one.

    Both paths look identical to the caller (status, body and roughly timing), so the
    endpoint cannot be used to discover registered emails.
    """
    email = User.objects.normalize_email(email)
    validate_password(password, user=User(email=email, full_name=full_name))

    existing = User.objects.filter(email__iexact=email).first()
    if existing is None:
        try:
            with transaction.atomic():
                user = User.objects.create_user(email, password, full_name=full_name)
                record_event(
                    "auth.user_registered",
                    {"user_id": str(user.pk), "auth_method": "password"},
                    aggregate_id=user.pk,
                    actor_user_id=str(user.pk),
                )
                _issue_verification(user, ip=ip)
            return
        except IntegrityError:
            existing = User.objects.filter(email__iexact=email).first()  # concurrent signup
            if existing is None:
                raise

    make_password(password)  # same hashing cost as the create path
    with transaction.atomic():
        record_event(
            "auth.registration_attempt_existing_email",
            {"user_id": str(existing.pk)},
            aggregate_id=existing.pk,
        )


def verify_email(*, raw_token: str) -> VerificationResult:
    with transaction.atomic():
        token = (
            EmailVerificationToken.objects.select_for_update()
            .select_related("user")
            .filter(token_hash=hash_token(raw_token))
            .first()
        )
        if token is None:
            raise ServiceError("token_invalid", "The verification link is invalid.")
        user = token.user

        if token.consumed_at is not None:
            if user.email_verified:
                return VerificationResult("already_verified")
            raise ServiceError("token_invalid", "The verification link is invalid.")
        if token.email.lower() != user.email.lower():
            raise ServiceError("token_invalid", "The verification link is invalid.")
        if token.expires_at <= timezone.now():
            raise ServiceError("token_expired", "The verification link has expired.")

        token.consumed_at = timezone.now()
        token.save(update_fields=["consumed_at"])
        if user.email_verified:
            return VerificationResult("already_verified")

        user.email_verified_at = token.consumed_at
        user.save(update_fields=["email_verified_at", "updated_at"])
        record_event(
            "auth.user_email_verified",
            {"user_id": str(user.pk)},
            aggregate_id=user.pk,
            actor_user_id=str(user.pk),
        )
    return VerificationResult("verified")


def resend_verification(*, email: str, ip: str | None = None) -> None:
    """Issue a fresh link for an active, unverified account. Silent otherwise."""
    email = User.objects.normalize_email(email)
    with transaction.atomic():
        user = (
            User.objects.select_for_update()
            .filter(email__iexact=email, status=UserStatus.ACTIVE, email_verified_at__isnull=True)
            .first()
        )
        if user is not None:
            _issue_verification(user, ip=ip)


# --- Login (LLD §5.3) -----------------------------------------------------------


def _lockout_duration(failed_count: int) -> timedelta | None:
    """10 failures lock 15 min; each further 10 doubles it, capped at 24 h (AU-7)."""
    threshold = settings.LOGIN_LOCKOUT_THRESHOLD
    if failed_count < threshold or failed_count % threshold:
        return None
    step = failed_count // threshold - 1
    seconds = min(settings.LOGIN_LOCKOUT_BASE_SECONDS * 2**step, settings.LOGIN_LOCKOUT_MAX_SECONDS)
    return timedelta(seconds=seconds)


def _invalid_credentials() -> ServiceError:
    return ServiceError("invalid_credentials", "Email or password is incorrect.", status_code=401)


def authenticate_password(*, email: str, password: str):
    """Return the user for valid credentials, or raise a ServiceError.

    Unknown email and wrong password are indistinguishable (code, message, hashing cost).
    The account's state is only revealed after a correct password.
    """
    user = User.objects.filter(email__iexact=User.objects.normalize_email(email)).first()
    if user is None:
        make_password(password)  # timing parity with a real check
        raise _invalid_credentials()

    now = timezone.now()
    if user.locked_until and user.locked_until > now:
        retry_after = int((user.locked_until - now).total_seconds()) + 1
        raise ServiceError(
            "account_locked",
            "Too many failed attempts. Try again later.",
            status_code=423,
            details={"retry_after_seconds": retry_after},
        )

    if not user.check_password(password):  # also upgrades an outdated hash on success
        with transaction.atomic():
            locked = User.objects.select_for_update().get(pk=user.pk)
            locked.failed_login_count += 1
            duration = _lockout_duration(locked.failed_login_count)
            if duration:
                locked.locked_until = now + duration
            locked.save(update_fields=["failed_login_count", "locked_until", "updated_at"])
        raise _invalid_credentials()

    if user.status != UserStatus.ACTIVE:
        raise ServiceError("account_inactive", "This account is not active.", status_code=403)
    if not user.email_verified:
        raise ServiceError(
            "email_not_verified", "Verify your email address to sign in.", status_code=403
        )

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login = now
    user.save(update_fields=["failed_login_count", "locked_until", "last_login", "updated_at"])
    return user
