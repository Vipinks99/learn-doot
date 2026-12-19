"""Record domain events in the transactional outbox (envelope v1)."""

import uuid

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from common.context import correlation_id

from .models import OutboxEvent


class OutboxUsageError(RuntimeError):
    pass


def build_envelope(
    event_type: str,
    data: dict,
    *,
    version: int = 1,
    tenant_id: str | None = None,
    actor_user_id: str | None = None,
    causation_id: str | None = None,
) -> dict:
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "event_version": version,
        "occurred_at": timezone.now().isoformat().replace("+00:00", "Z"),
        "producer": settings.SERVICE_NAME,
        "correlation_id": correlation_id.get() or uuid.uuid4().hex,
        "causation_id": causation_id,
        "tenant_id": tenant_id,
        "actor_user_id": actor_user_id,
        "data": data,
    }


def record_event(event_type: str, data: dict, *, aggregate_id, **envelope_kwargs) -> OutboxEvent:
    """Store an event in the same DB transaction as the business change.

    Must run inside ``transaction.atomic()``; otherwise the event and the change it
    describes could diverge.
    """
    if not transaction.get_connection().in_atomic_block:
        raise OutboxUsageError("record_event() must be called inside transaction.atomic()")
    envelope = build_envelope(event_type, data, **envelope_kwargs)
    return OutboxEvent.objects.create(
        id=uuid.UUID(envelope["event_id"]),
        event_type=event_type,
        event_version=envelope["event_version"],
        aggregate_id=str(aggregate_id),
        payload=envelope,
    )
