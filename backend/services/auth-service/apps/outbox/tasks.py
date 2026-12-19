from celery import shared_task

from .publisher import KombuPublisher, publish_pending


@shared_task(name="outbox.publish_pending", ignore_result=True)
def publish_pending_task() -> int:
    with KombuPublisher() as publisher:
        return publish_pending(publisher)
