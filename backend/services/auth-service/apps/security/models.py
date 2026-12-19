from django.db import models


class SigningKeyStatus(models.TextChoices):
    NEXT = "next", "Next (published, not signing)"
    ACTIVE = "active", "Active (signing)"
    RETIRING = "retiring", "Retiring (published, not signing)"
    RETIRED = "retired", "Retired (unpublished)"


PUBLISHED_STATUSES = (SigningKeyStatus.NEXT, SigningKeyStatus.ACTIVE, SigningKeyStatus.RETIRING)


class SigningKey(models.Model):
    """JWT signing key metadata. Private key material never lives in the database.

    ``private_key_ref`` points at the secret: ``env:VAR_NAME`` or ``file:/path/key.pem``.
    """

    kid = models.CharField(max_length=64, primary_key=True)
    algorithm = models.CharField(max_length=16, default="EdDSA")
    public_jwk = models.JSONField()
    private_key_ref = models.CharField(max_length=255)
    status = models.CharField(max_length=10, choices=SigningKeyStatus.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    retire_after = models.DateTimeField(null=True, blank=True)
    retired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=SigningKeyStatus.values),
                name="security_signingkey_status_valid",
            ),
            models.UniqueConstraint(
                fields=["status"],
                condition=models.Q(status="active"),
                name="security_signingkey_single_active",
            ),
            models.UniqueConstraint(
                fields=["status"],
                condition=models.Q(status="next"),
                name="security_signingkey_single_next",
            ),
            models.CheckConstraint(
                condition=models.Q(private_key_ref__startswith="env:")
                | models.Q(private_key_ref__startswith="file:"),
                name="security_signingkey_ref_scheme",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kid} ({self.status})"
