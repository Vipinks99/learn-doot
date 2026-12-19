from django.urls import path

from .views import (
    LoginView,
    LogoutAllView,
    LogoutView,
    RefreshView,
    SessionDetailView,
    SessionListView,
)

urlpatterns = [
    path("login/", LoginView.as_view(), name="login"),
    path("token/refresh/", RefreshView.as_view(), name="token-refresh"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("logout-all/", LogoutAllView.as_view(), name="logout-all"),
    path("sessions/", SessionListView.as_view(), name="sessions"),
    path("sessions/<uuid:family_id>/", SessionDetailView.as_view(), name="session-detail"),
]
