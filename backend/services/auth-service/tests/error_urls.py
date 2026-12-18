from django.urls import path
from rest_framework import exceptions, serializers
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import BaseThrottle

from common.exceptions import ServiceError


class _Payload(serializers.Serializer):
    email = serializers.EmailField()


class _AlwaysThrottle(BaseThrottle):
    def allow_request(self, request, view):
        return False

    def wait(self):
        return 42


@api_view(["POST"])
@permission_classes([AllowAny])
def validation(request):
    _Payload(data=request.data).is_valid(raise_exception=True)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def protected(request):
    raise AssertionError("unreachable")


@api_view(["GET"])
@permission_classes([AllowAny])
def domain(request):
    raise ServiceError("account_locked", "Account is locked.", status_code=423, details={"a": 1})


@api_view(["GET"])
@permission_classes([AllowAny])
def not_found(request):
    raise exceptions.NotFound()


@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([_AlwaysThrottle])
def throttled(request):
    raise AssertionError("unreachable")


@api_view(["GET"])
@permission_classes([AllowAny])
def crash(request):
    raise RuntimeError("boom")


urlpatterns = [
    path("validation", validation),
    path("protected", protected),
    path("domain", domain),
    path("not-found", not_found),
    path("throttled", throttled),
    path("crash", crash),
]

handler404 = "common.exceptions.handler404"
handler500 = "common.exceptions.handler500"
