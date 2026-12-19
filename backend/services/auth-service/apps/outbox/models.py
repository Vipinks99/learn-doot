import uuid

from django.db import models


class OutboxEvent(models.Model):
    """Domain event committed with the business change, published asynchronously."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)  # = event_id
    event_type = models.CharField(max_length=100)
    event_version = models.PositiveSmallIntegerField(default=1)
    aggregate_id = models.CharField(max_length=64)
    payload = models.JSONField()  # full envelope
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(auto_now_add=True)
    last_error = models.TextField(blank=True, default="")

    class Meta:
        indexes = [
            models.Index(
                fields=["next_attempt_at", "created_at"],
                name="outbox_pending_idx",
                condition=models.Q(published_at__isnull=True),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.event_type} {self.id}"
