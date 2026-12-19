# GENERATED from backend/shared/auth-client/jwt_auth.py. Do not edit; run sync_shared.py.
"""Access-token validation for Learnदूत services.

Validates Auth Service access tokens (EdDSA JWTs, Auth LLD §4.1) and exposes a DRF
authentication class. Keys come from Auth's JWKS endpoint, or from a custom resolver
configured with ``JWT_KEY_RESOLVER`` (Auth Service resolves from its own database).

Settings: JWT_ISSUER, JWT_AUDIENCE, JWT_LEEWAY_SECONDS, AUTH_JWKS_URL,
JWKS_CACHE_SECONDS, JWT_KEY_RESOLVER (dotted path, optional).
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import jwt
from django.conf import settings
from django.core.signals import setting_changed
from django.dispatch import receiver
from django.utils.module_loading import import_string
from rest_framework import authentication, exceptions

logger = logging.getLogger(__name__)

ALGORITHMS = ["EdDSA"]
REQUIRED_CLAIMS = ["iss", "sub", "aud", "exp", "iat", "nbf", "jti", "typ"]
ACCESS_TOKEN_TYPE = "access"  # noqa: S105 - claim value, not a secret

KeyResolver = Callable[[str], Any]


class TokenError(Exception):
    """Token failed validation. The message is for logs, never for clients."""


@dataclass(frozen=True)
class TokenUser:
    """Authenticated principal built from validated access-token claims."""

    id: str
    claims: dict[str, Any] = field(repr=False, compare=False)
    is_authenticated: bool = True
    is_anonymous: bool = False

    @property
    def pk(self) -> str:
        return self.id

    @property
    def session_id(self) -> str | None:
        return self.claims.get("sid")


class JWKSKeyResolver:
    """Resolve signing keys by ``kid`` from a JWKS URL with bounded caching.

    The key set is refreshed when older than ``lifespan``. An unknown ``kid`` triggers a
    refresh at most once per ``min_refresh_interval``, so forged kids cannot be used to
    hammer the Auth Service. On fetch failure, already-cached keys keep being served.
    """

    def __init__(
        self,
        url: str,
        *,
        lifespan: int = 600,
        min_refresh_interval: int = 30,
        timeout: float = 5.0,
        fetch: Callable[[], dict[str, Any]] | None = None,
    ):
        if fetch is None and not url.startswith(("http://", "https://")):
            raise ValueError("JWKS URL must be http(s)")
        self._url = url
        self._lifespan = lifespan
        self._min_refresh_interval = min_refresh_interval
        self._timeout = timeout
        self._fetch = fetch or self._http_fetch
        self._keys: dict[str, Any] = {}
        self._fetched_at: float | None = None
        self._lock = threading.Lock()

    def _http_fetch(self) -> dict[str, Any]:
        request = urllib.request.Request(self._url, headers={"Accept": "application/json"})  # noqa: S310
        with urllib.request.urlopen(request, timeout=self._timeout) as response:  # noqa: S310
            return json.load(response)

    def _refresh(self) -> None:
        data = self._fetch()
        keys = {}
        for jwk in data.get("keys", []):
            kid = jwk.get("kid")
            if not kid or jwk.get("use", "sig") != "sig" or jwk.get("kty") != "OKP":
                continue
            keys[kid] = jwt.PyJWK(jwk, algorithm="EdDSA").key
        self._keys = keys
        self._fetched_at = time.monotonic()

    def __call__(self, kid: str) -> Any:
        with self._lock:
            now = time.monotonic()
            age = None if self._fetched_at is None else now - self._fetched_at
            stale = age is None or age > self._lifespan
            unknown = kid not in self._keys and (age is None or age >= self._min_refresh_interval)
            if stale or unknown:
                try:
                    self._refresh()
                except Exception as exc:
                    if not self._keys:
                        raise TokenError("jwks_unavailable") from exc
                    logger.warning("jwks_refresh_failed", exc_info=True)
            key = self._keys.get(kid)
        if key is None:
            raise TokenError("unknown_kid")
        return key


class AccessTokenValidator:
    def __init__(self, resolver: KeyResolver, *, issuer: str, audience: str, leeway: int = 30):
        self._resolver = resolver
        self._issuer = issuer
        self._audience = audience
        self._leeway = leeway

    def validate(self, token: str) -> dict[str, Any]:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.InvalidTokenError as exc:
            raise TokenError("malformed") from exc
        if header.get("alg") not in ALGORITHMS:
            raise TokenError("unsupported_alg")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise TokenError("missing_kid")

        key = self._resolver(kid)
        try:
            claims = jwt.decode(
                token,
                key=key,
                algorithms=ALGORITHMS,
                audience=self._audience,
                issuer=self._issuer,
                leeway=self._leeway,
                options={"require": REQUIRED_CLAIMS},
            )
        except jwt.InvalidTokenError as exc:
            raise TokenError(type(exc).__name__) from exc

        if claims.get("typ") != ACCESS_TOKEN_TYPE:
            raise TokenError("wrong_token_type")
        return claims


@lru_cache(maxsize=1)
def get_validator() -> AccessTokenValidator:
    resolver_path = getattr(settings, "JWT_KEY_RESOLVER", "")
    if resolver_path:
        resolver = import_string(resolver_path)()
    else:
        resolver = JWKSKeyResolver(settings.AUTH_JWKS_URL, lifespan=settings.JWKS_CACHE_SECONDS)
    return AccessTokenValidator(
        resolver,
        issuer=settings.JWT_ISSUER,
        audience=settings.JWT_AUDIENCE,
        leeway=settings.JWT_LEEWAY_SECONDS,
    )


@receiver(setting_changed)
def _reset_validator(*, setting: str, **kwargs) -> None:
    if setting.startswith(("JWT_", "AUTH_JWKS", "JWKS_")):
        get_validator.cache_clear()


class JWTAuthentication(authentication.BaseAuthentication):
    """``Authorization: Bearer <access token>``. Missing header → anonymous."""

    keyword = b"bearer"

    def authenticate(self, request):
        parts = authentication.get_authorization_header(request).split()
        if not parts or parts[0].lower() != self.keyword:
            return None
        if len(parts) != 2:
            raise exceptions.AuthenticationFailed(
                "Invalid Authorization header.", code="token_invalid"
            )
        try:
            token = parts[1].decode("ascii")
            claims = get_validator().validate(token)
        except (UnicodeDecodeError, TokenError) as exc:
            logger.info("access_token_rejected", extra={"reason": str(exc)})
            raise exceptions.AuthenticationFailed(
                "Invalid or expired access token.", code="token_invalid"
            ) from exc
        return TokenUser(id=claims["sub"], claims=claims), claims

    def authenticate_header(self, request) -> str:
        return 'Bearer realm="api"'


try:
    from drf_spectacular.extensions import OpenApiAuthenticationExtension

    class JWTAuthenticationScheme(OpenApiAuthenticationExtension):
        target_class = "common.jwt_auth.JWTAuthentication"
        name = "bearerAuth"

        def get_security_definition(self, auto_schema):
            return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}

except ImportError:  # pragma: no cover
    pass
