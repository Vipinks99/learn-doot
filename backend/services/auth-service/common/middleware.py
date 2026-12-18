import re
import uuid

from .context import correlation_id

HEADER = "X-Request-ID"
_META_KEY = "HTTP_X_REQUEST_ID"
_VALID = re.compile(r"^[A-Za-z0-9._-]{8,128}$")


class CorrelationIdMiddleware:
    """Adopt the gateway's request ID (or mint one) and echo it on the response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.META.get(_META_KEY, "")
        value = incoming if _VALID.match(incoming) else uuid.uuid4().hex
        request.correlation_id = value
        token = correlation_id.set(value)
        try:
            response = self.get_response(request)
        finally:
            correlation_id.reset(token)
        response[HEADER] = value
        return response
