"""Access-token issuance (Auth LLD §4.1)."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

import jwt
from django.conf import settings
from django.utils import timezone

from .keys import get_active_key, load_private_key

AMR_BY_AUTH_METHOD = {"password": ["pwd"], "google": ["fed"]}


@dataclass(frozen=True)
class IssuedAccessToken:
    token: str
    jti: str
    expires_at: datetime
    expires_in: int


def issue_access_token(user, *, session_id, auth_method: str, now=None) -> IssuedAccessToken:
    """Mint a short-lived access token. Carries no email, name or roles by design."""
    if auth_method not in AMR_BY_AUTH_METHOD:
        raise ValueError(f"unknown auth_method: {auth_method}")
    key = get_active_key()
    now = now or timezone.now()
    ttl = settings.ACCESS_TOKEN_TTL_SECONDS
    issued_at = int(now.timestamp())
    jti = str(uuid.uuid4())
    claims = {
        "iss": settings.JWT_ISSUER,
        "sub": str(user.pk),
        "aud": [settings.JWT_AUDIENCE],
        "iat": issued_at,
        "nbf": issued_at,
        "exp": issued_at + ttl,
        "jti": jti,
        "sid": str(session_id),
        "typ": "access",
        "amr": AMR_BY_AUTH_METHOD[auth_method],
        "email_verified": user.email_verified,
        "ver": user.token_version,
    }
    token = jwt.encode(
        claims,
        load_private_key(key.private_key_ref),
        algorithm="EdDSA",
        headers={"kid": key.kid},
    )
    return IssuedAccessToken(
        token=token,
        jti=jti,
        expires_at=now.replace(microsecond=0) + timedelta(seconds=ttl),
        expires_in=ttl,
    )
