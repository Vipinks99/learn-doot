"""Outbox relay: publish pending events to RabbitMQ (at-least-once)."""

import json
import logging
from datetime import timedelta
from typing import Protocol

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from kombu import Connection, Exchange, Producer

from .models import OutboxEvent

logger = logging.getLogger(__name__)

MAX_BACKOFF_SECONDS = 300


class EventPublisher(Protocol):
    def publish(self, event: OutboxEvent) -> None: ...


class KombuPublisher:
    """Publishes to a durable topic exchange; routing key = event type.

    With the pyamqp transport, ``confirm_publish`` makes publish() block until the
    broker acknowledges, so an event is only marked published after a broker ack.
    """

    def __init__(self, url: str | None = None, exchange_name: str | None = None):
        self._connection = Connection(
            url or settings.RABBITMQ_URL,
            transport_options={"confirm_publish": True},
            connect_timeout=5,
        )
        self._exchange = Exchange(
            exchange_name or settings.OUTBOX_EXCHANGE, type="topic", durable=True
        )
        self._producer: Producer | None = None

    def __enter__(self):
        self._producer = Producer(self._connection.channel(), exchange=self._exchange)
        self._exchange(self._producer.channel).declare()
        return self

    def __exit__(self, *exc):
        self._connection.release()

    def publish(self, event: OutboxEvent) -> None:
        envelope = event.payload
        self._producer.publish(
            json.dumps(envelope),
            routing_key=event.event_type,
            content_type="application/json",
            content_encoding="utf-8",
            delivery_mode=2,
            message_id=str(event.id),
            correlation_id=envelope.get("correlation_id"),
            headers={"event_type": event.event_type, "event_version": event.event_version},
        )


def _backoff(attempts: int) -> timedelta:
    return timedelta(seconds=min(2**attempts, MAX_BACKOFF_SECONDS))


def publish_pending(publisher: EventPublisher, *, batch_size: int = 100) -> int:
    """Publish due events in creation order. Returns the number published.

    Rows are locked with SKIP LOCKED so several relays can run concurrently. A failed
    publish is retried with exponential backoff; consumers deduplicate by event_id.
    """
    published = 0
    with transaction.atomic():
        now = timezone.now()
        batch = list(
            OutboxEvent.objects.select_for_update(skip_locked=True)
            .filter(published_at__isnull=True, next_attempt_at__lte=now)
            .order_by("created_at")[:batch_size]
        )
        for event in batch:
            try:
                publisher.publish(event)
            except Exception as exc:
                event.attempts += 1
                event.last_error = f"{type(exc).__name__}: {exc}"[:2000]
                event.next_attempt_at = now + _backoff(event.attempts)
                event.save(update_fields=["attempts", "last_error", "next_attempt_at"])
                logger.warning(
                    "outbox_publish_failed",
                    extra={"event_id": str(event.id), "attempts": event.attempts},
                )
                break  # broker likely down; keep ordering, retry the rest next run
            event.published_at = timezone.now()
            event.attempts += 1
            event.save(update_fields=["published_at", "attempts"])
            published += 1
    return published
