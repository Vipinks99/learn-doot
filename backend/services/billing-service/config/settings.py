"""Django settings for billing-service."""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, []),
    LOG_LEVEL=(str, "INFO"),
)

SERVICE_NAME = "billing-service"
SERVICE_VERSION = env("SERVICE_VERSION", default="0.0.0")

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")

INSTALLED_APPS = [
    "rest_framework",
    "drf_spectacular",
    "common",
    "apps.pricing",
    "apps.orders",
    "apps.payments",
    "apps.gateways",
    "apps.webhooks",
    "apps.subscriptions",
    "apps.invoices",
    "apps.refunds",
    "apps.saas_billing",
]

MIDDLEWARE = [
    "common.middleware.CorrelationIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# postgres://user:password@host:port/billing_db
# A service may own several datastores, one per purpose (e.g. transactional,
# read model, analytics). All are private to this service.
#   DATABASE_URL                 -> "default" (primary transactional store)
#   DATABASE_ALIASES=readmodel   -> extra aliases, each read from DATABASE_URL_<ALIAS>
#   DATABASE_APP_ROUTES=search=readmodel,other=alias -> app label to alias (see common.db_router)
DATABASES = {"default": env.db("DATABASE_URL")}
for _alias in env.list("DATABASE_ALIASES", default=[]):
    DATABASES[_alias] = env.db(f"DATABASE_URL_{_alias.upper()}")
for _db in DATABASES.values():
    _db["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
    _db["CONN_HEALTH_CHECKS"] = True

DATABASE_APP_ROUTES = env.dict("DATABASE_APP_ROUTES", default={})
DATABASE_ROUTERS = ["common.db_router.AppLabelRouter"]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["common.jwt_auth.JWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

# Access-token validation (common.jwt_auth; Auth LLD §4.1).
JWT_ISSUER = env("JWT_ISSUER", default="learndoot-auth")
JWT_AUDIENCE = env("JWT_AUDIENCE", default="learndoot-api")
JWT_LEEWAY_SECONDS = env.int("JWT_LEEWAY_SECONDS", default=30)
AUTH_JWKS_URL = env(
    "AUTH_JWKS_URL", default="http://auth-service:8000/api/v1/auth/.well-known/jwks.json"
)
JWKS_CACHE_SECONDS = env.int("JWKS_CACHE_SECONDS", default=600)
JWT_KEY_RESOLVER = env("JWT_KEY_RESOLVER", default="")

SPECTACULAR_SETTINGS = {
    "TITLE": "Learnदूत Billing Service API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"],
    "SERVE_AUTHENTICATION": [],
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"context": {"()": "common.logging.RequestContextFilter"}},
    "formatters": {"json": {"()": "common.logging.JsonFormatter"}},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["context"],
        }
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL")},
}
