from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView

from apps.security.views import jwks
from common.health import liveness, readiness

API_PREFIX = "api/v1/auth/"

urlpatterns = [
    path("healthz", liveness, name="healthz"),
    path("readyz", readiness, name="readyz"),
    path(f"{API_PREFIX}openapi/", SpectacularAPIView.as_view(), name="openapi-schema"),
    path(f"{API_PREFIX}.well-known/jwks.json", jwks, name="jwks"),
    path(API_PREFIX, include("apps.accounts.urls")),
    path(API_PREFIX, include("apps.auth_sessions.urls")),
]

handler404 = "common.exceptions.handler404"
handler500 = "common.exceptions.handler500"
