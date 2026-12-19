from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.serializers import LoginSerializer
from apps.accounts.services import authenticate_password
from apps.security.tokens import issue_access_token
from common.exceptions import ServiceError, error_body
from common.http import client_ip, user_agent

from . import services
from .http import CSRFHeaderRequired, clear_refresh_cookie, refresh_cookie, set_refresh_cookie
from .models import AuthMethod
from .serializers import SessionSerializer, user_payload

User = get_user_model()


def _token_response(user, issued: services.IssuedRefresh) -> Response:
    access = issue_access_token(
        user, session_id=issued.session.family_id, auth_method=issued.session.auth_method
    )
    response = Response(
        {
            "access_token": access.token,
            "token_type": "Bearer",
            "expires_in": access.expires_in,
            "user": user_payload(user),
        }
    )
    set_refresh_cookie(response, issued.raw_token, issued.session.expires_at)
    response["Cache-Control"] = "no-store"
    return response


def _session_error(exc: ServiceError) -> Response:
    response = Response(
        error_body(exc.error_code, str(exc.detail), exc.details), status=exc.status_code
    )
    clear_refresh_cookie(response)
    return response


class CookieAPIView(APIView):
    """Public endpoints that read or set the refresh cookie: CSRF header required."""

    authentication_classes: list = []
    permission_classes = [AllowAny, CSRFHeaderRequired]


class LoginView(CookieAPIView):
    def post(self, request):
        data = LoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = authenticate_password(**data.validated_data)
        issued = services.start_session(
            user,
            auth_method=AuthMethod.PASSWORD,
            ip=client_ip(request),
            user_agent=user_agent(request),
        )
        return _token_response(user, issued)


class RefreshView(CookieAPIView):
    def post(self, request):
        raw = refresh_cookie(request)
        try:
            if raw is None:
                raise services.session_invalid()
            issued = services.rotate(raw, ip=client_ip(request), user_agent=user_agent(request))
        except ServiceError as exc:
            return _session_error(exc)
        return _token_response(issued.session.user, issued)


class LogoutView(CookieAPIView):
    def post(self, request):
        raw = refresh_cookie(request)
        if raw:
            services.revoke_by_token(raw)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        clear_refresh_cookie(response)
        return response


class LogoutAllView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        services.revoke_all(User.objects.get(pk=request.user.id))
        response = Response(status=status.HTTP_204_NO_CONTENT)
        clear_refresh_cookie(response)
        return response


class SessionListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        sessions = services.active_sessions(User.objects.get(pk=request.user.id))
        data = SessionSerializer(
            sessions, many=True, context={"current_family_id": request.user.session_id}
        ).data
        return Response({"results": data})


class SessionDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, family_id):
        user = User.objects.get(pk=request.user.id)
        if not services.revoke_family(user, family_id):
            raise ServiceError("not_found", "Session not found.", status_code=404)
        return Response(status=status.HTTP_204_NO_CONTENT)
