import uuid

from django.conf import settings
from django.db import models


class SessionStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    ROTATED = "rotated", "Rotated"
    REVOKED = "revoked", "Revoked"
    EXPIRED = "expired", "Expired"


class RevokeReason(models.TextChoices):
    LOGOUT = "logout", "Logout"
    LOGOUT_ALL = "logout_all", "Logout all"
    REUSE_DETECTED = "reuse_detected", "Refresh token reuse detected"
    PASSWORD_CHANGED = "password_changed", "Password changed"
    PASSWORD_RESET = "password_reset", "Password reset"
    ACCOUNT_SUSPENDED = "account_suspended", "Account not active"
    ADMIN = "admin", "Admin"


class AuthMethod(models.TextChoices):
    PASSWORD = "password", "Password"
    GOOGLE = "google", "Google"


class RefreshSession(models.Model):
    """One row per issued refresh token; rotations share a ``family_id`` (LLD §3.4)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="refresh_sessions"
    )
    family_id = models.UUIDField(db_index=True)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="children"
    )
    token_hash = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=20, choices=SessionStatus.choices)
    auth_method = models.CharField(max_length=20, choices=AuthMethod.choices)
    issued_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    family_started_at = models.DateTimeField()
    rotated_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoke_reason = models.CharField(max_length=30, choices=RevokeReason.choices, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["user", "status"], name="refresh_user_status_idx"),
            models.Index(
                fields=["expires_at"],
                name="refresh_active_expiry_idx",
                condition=models.Q(status="active"),
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(expires_at__gt=models.F("issued_at")),
                name="refresh_expires_after_issued",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=SessionStatus.values),
                name="refresh_status_valid",
            ),
            models.UniqueConstraint(
                fields=["family_id"],
                condition=models.Q(status="active"),
                name="refresh_single_active_per_family",
            ),
        ]

    def __str__(self) -> str:
        return f"refresh {self.id} ({self.status})"
