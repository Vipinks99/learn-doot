import json
from datetime import timedelta

import pytest
from django.db import transaction
from django.utils import timezone
from kombu import Connection, Exchange, Queue

from apps.outbox.events import OutboxUsageError, record_event
from apps.outbox.models import OutboxEvent
from apps.outbox.publisher import KombuPublisher, publish_pending
from common.context import correlation_id

pytestmark = pytest.mark.django_db(transaction=True)

USER_ID = "9b1c7f2e-7d14-4f9c-9a62-52f12eaf81f1"


class FakePublisher:
    def __init__(self, fail_on=()):
        self.sent = []
        self.fail_on = set(fail_on)

    def publish(self, event):
        if event.event_type in self.fail_on:
            raise ConnectionError("broker down")
        self.sent.append(event)


def _record(event_type="auth.user_email_verified", data=None):
    with transaction.atomic():
        return record_event(event_type, data or {"user_id": USER_ID}, aggregate_id=USER_ID)


def test_record_requires_transaction():
    with pytest.raises(OutboxUsageError):
        record_event("auth.user_email_verified", {"user_id": USER_ID}, aggregate_id=USER_ID)


def test_event_rolls_back_with_business_transaction():
    with pytest.raises(RuntimeError), transaction.atomic():
        record_event("auth.user_email_verified", {"user_id": USER_ID}, aggregate_id=USER_ID)
        raise RuntimeError("business failure")
    assert OutboxEvent.objects.count() == 0


def test_envelope_fields():
    token = correlation_id.set("req-abcdef12")
    try:
        event = _record()
    finally:
        correlation_id.reset(token)
    env = event.payload
    assert env["event_id"] == str(event.id)
    assert env["event_type"] == "auth.user_email_verified"
    assert env["event_version"] == 1
    assert env["producer"] == "auth-service"
    assert env["correlation_id"] == "req-abcdef12"
    assert env["tenant_id"] is None
    assert env["occurred_at"].endswith("Z")
    assert env["data"] == {"user_id": USER_ID}


def test_publish_pending_in_order_and_marks_published():
    first, second = _record(), _record()
    publisher = FakePublisher()
    assert publish_pending(publisher) == 2
    assert [e.id for e in publisher.sent] == [first.id, second.id]
    assert OutboxEvent.objects.filter(published_at__isnull=True).count() == 0
    assert publish_pending(publisher) == 0  # nothing re-sent


def test_failure_backs_off_and_stops_batch():
    failing = _record("auth.user_registered", {"user_id": USER_ID, "auth_method": "password"})
    later = _record()
    publisher = FakePublisher(fail_on={"auth.user_registered"})

    assert publish_pending(publisher) == 0
    failing.refresh_from_db()
    later.refresh_from_db()
    assert failing.attempts == 1
    assert "broker down" in failing.last_error
    assert failing.next_attempt_at > timezone.now()
    assert later.published_at is None  # ordering preserved

    assert publish_pending(publisher) == 1  # failing one not due yet; later one goes
    publisher.fail_on.clear()
    OutboxEvent.objects.filter(pk=failing.pk).update(next_attempt_at=timezone.now())
    assert publish_pending(publisher) == 1


def test_backoff_is_capped():
    event = _record()
    OutboxEvent.objects.filter(pk=event.pk).update(attempts=20)
    publish_pending(FakePublisher(fail_on={event.event_type}))
    event.refresh_from_db()
    assert event.next_attempt_at <= timezone.now() + timedelta(seconds=301)


def test_kombu_publisher_message_properties():
    event = _record()
    with Connection("memory://") as conn:
        queue = Queue("test", Exchange("auth.events", type="topic"), routing_key="auth.#")
        queue(conn.channel()).declare()
        with KombuPublisher(url="memory://", exchange_name="auth.events") as publisher:
            publish_pending(publisher)
        message = queue(conn.channel()).get(no_ack=True)
    assert message is not None
    assert json.loads(message.body) == event.payload
    assert message.properties["message_id"] == str(event.id)
    assert message.properties["delivery_mode"] == 2
    assert message.delivery_info["routing_key"] == "auth.user_email_verified"
    assert message.headers["event_version"] == 1
