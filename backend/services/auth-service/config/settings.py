"""Django settings for auth-service."""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, []),
    LOG_LEVEL=(str, "INFO"),
)

SERVICE_NAME = "auth-service"
SERVICE_VERSION = env("SERVICE_VERSION", default="0.0.0")

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "rest_framework",
    "drf_spectacular",
    "common",
    "apps.accounts",
    "apps.credentials",
    "apps.oauth",
    "apps.auth_sessions",
    "apps.verification",
    "apps.security",
    "apps.outbox",
]

MIDDLEWARE = [
    "common.middleware.CorrelationIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# postgres://user:password@host:port/auth_db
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

AUTH_USER_MODEL = "accounts.User"

# Argon2id primary; PBKDF2 kept so existing hashes still verify and get upgraded.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

# NIST 800-63B style (AU-6): length + blocklist + similarity, no composition rules.
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {
        "NAME": "apps.credentials.validators.MaximumLengthValidator",
        "OPTIONS": {"max_length": 128},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["common.jwt_auth.JWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "common.exceptions.api_exception_handler",
}

# Access-token validation (common.jwt_auth; Auth LLD §4.1).
JWT_ISSUER = env("JWT_ISSUER", default="learndoot-auth")
JWT_AUDIENCE = env("JWT_AUDIENCE", default="learndoot-api")
JWT_LEEWAY_SECONDS = env.int("JWT_LEEWAY_SECONDS", default=30)
AUTH_JWKS_URL = env(
    "AUTH_JWKS_URL", default="http://auth-service:8000/api/v1/auth/.well-known/jwks.json"
)
JWKS_CACHE_SECONDS = env.int("JWKS_CACHE_SECONDS", default=600)
JWT_KEY_RESOLVER = "apps.security.keys.DatabaseKeyResolver"

# Access-token issuance and signing-key rotation (Auth LLD §4.1, §4.4; AU-4, AU-8).
ACCESS_TOKEN_TTL_SECONDS = env.int("ACCESS_TOKEN_TTL_SECONDS", default=600)
JWT_KEY_DIR = env("JWT_KEY_DIR", default=str(BASE_DIR / "var" / "keys"))
JWKS_MAX_AGE_SECONDS = env.int("JWKS_MAX_AGE_SECONDS", default=300)
# Consumers cache JWKS for up to JWKS_CACHE_SECONDS; wait that long + 5 min before promoting.
SIGNING_KEY_PROMOTE_AFTER_SECONDS = env.int("SIGNING_KEY_PROMOTE_AFTER_SECONDS", default=900)
# Keep the previous key published for max access-token TTL + skew after rotation.
SIGNING_KEY_RETIRE_AFTER_SECONDS = env.int("SIGNING_KEY_RETIRE_AFTER_SECONDS", default=1800)

# Registration and email verification (Auth LLD §5.1-5.2; AU-7, AU-11).
FRONTEND_ORIGIN = env("FRONTEND_ORIGIN", default="http://localhost:5173")
EMAIL_VERIFICATION_TTL_SECONDS = env.int("EMAIL_VERIFICATION_TTL_SECONDS", default=86400)

# Login lockout (LLD §7.2, AU-7). Request-rate throttles arrive with slice 7.
LOGIN_LOCKOUT_THRESHOLD = env.int("LOGIN_LOCKOUT_THRESHOLD", default=10)
LOGIN_LOCKOUT_BASE_SECONDS = env.int("LOGIN_LOCKOUT_BASE_SECONDS", default=900)
LOGIN_LOCKOUT_MAX_SECONDS = env.int("LOGIN_LOCKOUT_MAX_SECONDS", default=86400)

# Refresh sessions and cookie (LLD §3.4, §4.2; AU-4, AU-10).
REFRESH_IDLE_TTL_SECONDS = env.int("REFRESH_IDLE_TTL_SECONDS", default=14 * 86400)
REFRESH_ABSOLUTE_TTL_SECONDS = env.int("REFRESH_ABSOLUTE_TTL_SECONDS", default=60 * 86400)
REFRESH_REUSE_GRACE_SECONDS = env.int("REFRESH_REUSE_GRACE_SECONDS", default=20)
AUTH_COOKIE_NAME = "ld_rt"
AUTH_COOKIE_PATH = "/api/v1/auth/"
AUTH_COOKIE_DOMAIN = env("AUTH_COOKIE_DOMAIN", default=None)
AUTH_COOKIE_SECURE = env.bool("AUTH_COOKIE_SECURE", default=True)
AUTH_CSRF_HEADER_VALUE = "learndoot-web"
AUTH_ALLOWED_ORIGINS = [
    o.rstrip("/") for o in env.list("AUTH_ALLOWED_ORIGINS", default=[FRONTEND_ORIGIN])
]

# Domain events: transactional outbox relayed to RabbitMQ (Auth LLD §3.9, §9.1).
RABBITMQ_URL = env("RABBITMQ_URL", default="amqp://guest:guest@localhost:5672//")
OUTBOX_EXCHANGE = env("OUTBOX_EXCHANGE", default="auth.events")

# Celery: service-local background jobs (Auth LLD §10).
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default=RABBITMQ_URL)
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TIMEZONE = "UTC"
CELERY_BEAT_SCHEDULE = {
    "outbox-publish-pending": {"task": "outbox.publish_pending", "schedule": 1.0},
    "verification-purge-tokens": {"task": "verification.purge_tokens", "schedule": 86400.0},
    "auth-sessions-expire": {"task": "auth_sessions.expire_sessions", "schedule": 3600.0},
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Learnदूत Auth Service API",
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
