"""Refresh cookie and CSRF helpers for cookie-authenticated endpoints (LLD §4.2, AU-10)."""

from django.conf import settings
from django.utils import timezone
from rest_framework import exceptions
from rest_framework.permissions import BasePermission


def set_refresh_cookie(response, raw_token: str, expires_at) -> None:
    max_age = max(int((expires_at - timezone.now()).total_seconds()), 0)
    response.set_cookie(
        settings.AUTH_COOKIE_NAME,
        raw_token,
        max_age=max_age,
        path=settings.AUTH_COOKIE_PATH,
        domain=settings.AUTH_COOKIE_DOMAIN,
        secure=settings.AUTH_COOKIE_SECURE,
        httponly=True,
        samesite="Strict",
    )


def clear_refresh_cookie(response) -> None:
    response.delete_cookie(
        settings.AUTH_COOKIE_NAME,
        path=settings.AUTH_COOKIE_PATH,
        domain=settings.AUTH_COOKIE_DOMAIN,
        samesite="Strict",
    )


def refresh_cookie(request) -> str | None:
    return request.COOKIES.get(settings.AUTH_COOKIE_NAME) or None


class CSRFHeaderRequired(BasePermission):
    """Require the SPA's custom header and an allow-listed Origin when one is sent.

    Cross-site forms cannot set custom headers, so together with SameSite=Strict this
    blocks CSRF on endpoints that act on the refresh cookie.
    """

    def has_permission(self, request, view) -> bool:
        if request.headers.get("X-Requested-With") != settings.AUTH_CSRF_HEADER_VALUE:
            raise exceptions.PermissionDenied("Missing CSRF header.", code="csrf_failed")
        origin = request.headers.get("Origin")
        if origin and origin.rstrip("/") not in settings.AUTH_ALLOWED_ORIGINS:
            raise exceptions.PermissionDenied("Origin not allowed.", code="csrf_failed")
        return True
