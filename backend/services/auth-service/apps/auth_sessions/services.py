"""Refresh-session lifecycle: issue, rotate with reuse detection, revoke (LLD §5.5-5.6)."""

import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.accounts.models import UserStatus
from apps.outbox.events import record_event
from apps.verification.tokens import hash_token, new_token
from common.exceptions import ServiceError

from .models import RefreshSession, RevokeReason, SessionStatus

logger = logging.getLogger(__name__)


def session_invalid() -> ServiceError:
    return ServiceError(
        "session_invalid", "Your session has ended. Please sign in again.", status_code=401
    )


@dataclass(frozen=True)
class IssuedRefresh:
    session: RefreshSession
    raw_token: str


def _expiry(now, family_started_at):
    idle = now + timedelta(seconds=settings.REFRESH_IDLE_TTL_SECONDS)
    absolute = family_started_at + timedelta(seconds=settings.REFRESH_ABSOLUTE_TTL_SECONDS)
    return min(idle, absolute)


def _create(user, *, family_id, family_started_at, parent, auth_method, ip, user_agent, now):
    raw, token_hash = new_token()
    session = RefreshSession.objects.create(
        user=user,
        family_id=family_id,
        parent=parent,
        token_hash=token_hash,
        status=SessionStatus.ACTIVE,
        auth_method=auth_method,
        issued_at=now,
        expires_at=_expiry(now, family_started_at),
        family_started_at=family_started_at,
        ip_address=ip,
        user_agent=user_agent,
    )
    return IssuedRefresh(session, raw)


def start_session(user, *, auth_method: str, ip=None, user_agent: str = "") -> IssuedRefresh:
    now = timezone.now()
    with transaction.atomic():
        return _create(
            user,
            family_id=uuid.uuid4(),
            family_started_at=now,
            parent=None,
            auth_method=auth_method,
            ip=ip,
            user_agent=user_agent,
            now=now,
        )


def _revoke(user_id, family_ids, *, reason: str, scope: str, now) -> list[str]:
    """Revoke active rows of the given families; emit one event. Requires atomic."""
    rows = RefreshSession.objects.select_for_update().filter(
        user_id=user_id, family_id__in=family_ids, status=SessionStatus.ACTIVE
    )
    revoked = sorted({str(f) for f in rows.values_list("family_id", flat=True)})
    if not revoked:
        return []
    rows.update(status=SessionStatus.REVOKED, revoked_at=now, revoke_reason=reason)
    record_event(
        "auth.sessions_revoked",
        {"user_id": str(user_id), "scope": scope, "reason": reason, "family_ids": revoked},
        aggregate_id=user_id,
        actor_user_id=str(user_id),
    )
    return revoked


def rotate(raw_token: str, *, ip=None, user_agent: str = "") -> IssuedRefresh:
    """Exchange a refresh token for a new one in the same family.

    A rotated token presented again is treated as theft and revokes the family, except
    within the grace window while its child is still unused (concurrent tabs): then the
    live child is rotated instead, since only hashes are stored.
    """
    now = timezone.now()
    failure = None
    with transaction.atomic():
        current = (
            RefreshSession.objects.select_for_update()
            .select_related("user")
            .filter(token_hash=hash_token(raw_token))
            .first()
        )
        if current is None:
            raise session_invalid()

        if current.status == SessionStatus.ROTATED:
            grace_start = now - timedelta(seconds=settings.REFRESH_REUSE_GRACE_SECONDS)
            child = (
                RefreshSession.objects.select_for_update()
                .filter(parent=current, status=SessionStatus.ACTIVE)
                .first()
            )
            if child is not None and current.rotated_at > grace_start:
                child.user = current.user
                current = child
            else:
                _revoke(
                    current.user_id,
                    [current.family_id],
                    reason=RevokeReason.REUSE_DETECTED,
                    scope="family",
                    now=now,
                )
                logger.warning(
                    "refresh_token_reuse",
                    extra={"user_id": str(current.user_id), "family_id": str(current.family_id)},
                )
                failure = session_invalid()

        if failure is None and current.status != SessionStatus.ACTIVE:
            raise session_invalid()  # revoked or expired: nothing more to do

        if failure is None and current.expires_at <= now:
            current.status = SessionStatus.EXPIRED
            current.save(update_fields=["status"])
            failure = session_invalid()

        if failure is None and current.user.status != UserStatus.ACTIVE:
            _revoke(
                current.user_id,
                [current.family_id],
                reason=RevokeReason.ACCOUNT_SUSPENDED,
                scope="family",
                now=now,
            )
            failure = session_invalid()

        if failure is None:
            current.status = SessionStatus.ROTATED
            current.rotated_at = now
            current.save(update_fields=["status", "rotated_at"])
            issued = _create(
                current.user,
                family_id=current.family_id,
                family_started_at=current.family_started_at,
                parent=current,
                auth_method=current.auth_method,
                ip=ip,
                user_agent=user_agent,
                now=now,
            )
    if failure is not None:
        raise failure  # raised after commit so revocations/expiry persist
    return issued


def revoke_by_token(raw_token: str) -> None:
    """Logout: revoke the family of the presented token, whatever its state. Idempotent."""
    session = RefreshSession.objects.filter(token_hash=hash_token(raw_token)).first()
    if session is None:
        return
    with transaction.atomic():
        _revoke(
            session.user_id,
            [session.family_id],
            reason=RevokeReason.LOGOUT,
            scope="family",
            now=timezone.now(),
        )


def revoke_family(user, family_id) -> bool:
    with transaction.atomic():
        return bool(
            _revoke(
                user.pk, [family_id], reason=RevokeReason.LOGOUT, scope="family", now=timezone.now()
            )
        )


def revoke_all(user, *, reason: str = RevokeReason.LOGOUT_ALL) -> list[str]:
    """Revoke every active family and invalidate outstanding access tokens' ``ver``."""
    with transaction.atomic():
        families = RefreshSession.objects.filter(
            user=user, status=SessionStatus.ACTIVE
        ).values_list("family_id", flat=True)
        revoked = _revoke(user.pk, list(families), reason=reason, scope="all", now=timezone.now())
        type(user).objects.filter(pk=user.pk).update(token_version=F("token_version") + 1)
    return revoked


def active_sessions(user):
    return RefreshSession.objects.filter(
        user=user, status=SessionStatus.ACTIVE, expires_at__gt=timezone.now()
    ).order_by("-issued_at")


def expire_sessions() -> int:
    return RefreshSession.objects.filter(
        status=SessionStatus.ACTIVE, expires_at__lte=timezone.now()
    ).update(status=SessionStatus.EXPIRED)
