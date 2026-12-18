"""Platform error body: {"error": {"code", "message", "details", "request_id"}}."""

from django.http import JsonResponse
from rest_framework import exceptions, status
from rest_framework.views import exception_handler as drf_exception_handler

from .context import correlation_id


class ServiceError(exceptions.APIException):
    """Domain error with a stable machine-readable code."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "bad_request"
    default_detail = "The request could not be processed."

    def __init__(
        self,
        code: str | None = None,
        message: str | None = None,
        *,
        status_code: int | None = None,
        details: dict | None = None,
    ):
        super().__init__(detail=message or self.default_detail, code=code or self.default_code)
        if status_code is not None:
            self.status_code = status_code
        self.error_code = code or self.default_code
        self.details = details or {}


def error_body(code: str, message: str, details: dict | None = None) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": correlation_id.get(),
        }
    }


def api_exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        return None  # Unhandled: Django's handler500 renders the JSON 500.

    if isinstance(exc, ServiceError):
        code, message, details = exc.error_code, str(exc.detail), exc.details
    elif isinstance(exc, exceptions.ValidationError):
        detail = exc.detail if isinstance(exc.detail, dict) else {"non_field_errors": exc.detail}
        code, message, details = "validation_error", "Invalid input.", detail
    else:
        codes = exc.get_codes() if isinstance(exc, exceptions.APIException) else None
        code = codes if isinstance(codes, str) else "error"
        message = str(getattr(exc, "detail", "")) or "Request failed."
        details = {}
        if isinstance(exc, exceptions.Throttled) and exc.wait is not None:
            details = {"retry_after_seconds": int(exc.wait)}

    response.data = error_body(code, message, details)
    return response


def handler404(request, exception=None):
    return JsonResponse(error_body("not_found", "Not found."), status=404)


def handler500(request):
    # Django's "django.request" logger already records the exception.
    return JsonResponse(error_body("internal_error", "An unexpected error occurred."), status=500)
