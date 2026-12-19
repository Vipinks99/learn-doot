from celery import shared_task

from .services import expire_sessions


@shared_task(name="auth_sessions.expire_sessions", ignore_result=True)
def expire_sessions_task() -> int:
    """Housekeeping only: refresh always checks expires_at itself."""
    return expire_sessions()
