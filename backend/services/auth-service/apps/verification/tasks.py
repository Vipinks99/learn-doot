from datetime import timedelta

from celery import shared_task
from django.db.models import Q
from django.utils import timezone

from .models import EmailVerificationToken

RETENTION = timedelta(days=7)


@shared_task(name="verification.purge_tokens", ignore_result=True)
def purge_tokens() -> int:
    cutoff = timezone.now() - RETENTION
    deleted, _ = EmailVerificationToken.objects.filter(
        Q(consumed_at__lt=cutoff) | Q(expires_at__lt=cutoff)
    ).delete()
    return deleted
