from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .serializers import RegisterSerializer, ResendVerificationSerializer, VerifyEmailSerializer

ACCEPTED_BODY = {"detail": "verification_email_sent"}


def client_ip(request) -> str | None:
    # Gateway-forwarded client IPs are adopted once trusted-proxy handling lands (slice 7).
    return request.META.get("REMOTE_ADDR") or None


class PublicAPIView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]


class RegisterView(PublicAPIView):
    def post(self, request):
        data = RegisterSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            services.register_user(**data.validated_data, ip=client_ip(request))
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": exc.messages}) from exc
        return Response(ACCEPTED_BODY, status=status.HTTP_202_ACCEPTED)


class VerifyEmailView(PublicAPIView):
    def post(self, request):
        data = VerifyEmailSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        result = services.verify_email(raw_token=data.validated_data["token"])
        return Response({"status": result.status})


class ResendVerificationView(PublicAPIView):
    def post(self, request):
        data = ResendVerificationSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.resend_verification(**data.validated_data, ip=client_ip(request))
        return Response(ACCEPTED_BODY, status=status.HTTP_202_ACCEPTED)
