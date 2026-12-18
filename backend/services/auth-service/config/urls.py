from django.urls import path
from drf_spectacular.views import SpectacularAPIView

from common.health import liveness, readiness

API_PREFIX = "api/v1/auth/"

urlpatterns = [
    path("healthz", liveness, name="healthz"),
    path("readyz", readiness, name="readyz"),
    path(f"{API_PREFIX}openapi/", SpectacularAPIView.as_view(), name="openapi-schema"),
]

handler404 = "common.exceptions.handler404"
handler500 = "common.exceptions.handler500"
