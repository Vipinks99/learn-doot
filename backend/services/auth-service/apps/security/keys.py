"""Signing-key lifecycle (Auth LLD §3.7, §4.4).

Rotation: ``next`` (published) → ``active`` (signs) → ``retiring`` (published) → ``retired``.
"""

import base64
import hashlib
import json
import os
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.utils import timezone

from common.jwt_auth import TokenError

from .models import PUBLISHED_STATUSES, SigningKey, SigningKeyStatus


class KeyRotationError(Exception):
    """A rotation step's precondition is not met."""


def jwk_thumbprint(public_jwk: dict) -> str:
    """RFC 7638 thumbprint for an OKP key, used as the ``kid``."""
    canonical = json.dumps(
        {"crv": public_jwk["crv"], "kty": public_jwk["kty"], "x": public_jwk["x"]},
        separators=(",", ":"),
        sort_keys=True,
    )
    digest = hashlib.sha256(canonical.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def public_jwk_for(private_key: Ed25519PrivateKey) -> dict:
    jwk = jwt.algorithms.OKPAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
    kid = jwk_thumbprint(jwk)
    return {"kty": "OKP", "crv": "Ed25519", "x": jwk["x"], "kid": kid, "alg": "EdDSA", "use": "sig"}


def _write_private_key(private_key: Ed25519PrivateKey, path: Path) -> None:
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(pem)


@lru_cache(maxsize=8)
def load_private_key(ref: str) -> Ed25519PrivateKey:
    scheme, _, target = ref.partition(":")
    if scheme == "env":
        pem = os.environ.get(target)
        if not pem:
            raise ImproperlyConfigured(f"Signing key env var {target} is not set")
        data = pem.encode()
    elif scheme == "file":
        try:
            data = Path(target).read_bytes()
        except OSError as exc:
            raise ImproperlyConfigured(f"Signing key file {target} is unreadable") from exc
    else:
        raise ImproperlyConfigured(f"Unsupported signing key reference scheme: {scheme!r}")
    key = serialization.load_pem_private_key(data, password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ImproperlyConfigured("Signing key must be Ed25519")
    return key


def generate_next_key(*, key_dir: Path | None = None, ref: str | None = None) -> SigningKey:
    """Create a ``next`` key. The private PEM is written to ``key_dir`` (mode 0600).

    ``ref`` overrides where the running service will read it from, e.g. ``env:VAR`` after
    the operator moves the PEM into the secret manager.
    """
    if SigningKey.objects.filter(status=SigningKeyStatus.NEXT).exists():
        raise KeyRotationError("A 'next' key already exists; promote it first.")
    key_dir = Path(key_dir or settings.JWT_KEY_DIR)
    private_key = Ed25519PrivateKey.generate()
    jwk = public_jwk_for(private_key)
    path = key_dir / f"{jwk['kid']}.pem"
    _write_private_key(private_key, path)
    return SigningKey.objects.create(
        kid=jwk["kid"],
        public_jwk=jwk,
        private_key_ref=ref or f"file:{path}",
        status=SigningKeyStatus.NEXT,
    )


@transaction.atomic
def promote_next_key(*, force: bool = False, now=None) -> SigningKey:
    """``next`` → ``active``; current ``active`` → ``retiring``.

    Refuses until the ``next`` key has been published long enough for consumers'
    JWKS caches to pick it up, unless ``force`` (first deploy or incident).
    """
    now = now or timezone.now()
    candidate = SigningKey.objects.select_for_update().filter(status=SigningKeyStatus.NEXT).first()
    if candidate is None:
        raise KeyRotationError("No 'next' key to promote.")
    ready_at = candidate.created_at + timedelta(seconds=settings.SIGNING_KEY_PROMOTE_AFTER_SECONDS)
    if not force and now < ready_at:
        raise KeyRotationError(f"'next' key is not ready to promote until {ready_at.isoformat()}.")
    load_private_key(candidate.private_key_ref)  # fail before switching if unreadable

    retire_after = now + timedelta(seconds=settings.SIGNING_KEY_RETIRE_AFTER_SECONDS)
    SigningKey.objects.select_for_update().filter(status=SigningKeyStatus.ACTIVE).update(
        status=SigningKeyStatus.RETIRING, retire_after=retire_after
    )
    candidate.status = SigningKeyStatus.ACTIVE
    candidate.activated_at = now
    candidate.save(update_fields=["status", "activated_at"])
    return candidate


def retire_expired_keys(*, now=None) -> list[str]:
    now = now or timezone.now()
    due = SigningKey.objects.filter(status=SigningKeyStatus.RETIRING, retire_after__lte=now)
    kids = list(due.values_list("kid", flat=True))
    due.update(status=SigningKeyStatus.RETIRED, retired_at=now)
    return kids


@transaction.atomic
def bootstrap_signing_key(*, key_dir: Path | None = None) -> SigningKey | None:
    """First deploy / local dev: create and activate a key if none is active."""
    if SigningKey.objects.filter(status=SigningKeyStatus.ACTIVE).exists():
        return None
    if not SigningKey.objects.filter(status=SigningKeyStatus.NEXT).exists():
        generate_next_key(key_dir=key_dir)
    return promote_next_key(force=True)


def get_active_key() -> SigningKey:
    key = SigningKey.objects.filter(status=SigningKeyStatus.ACTIVE).first()
    if key is None:
        raise ImproperlyConfigured("No active signing key. Run: rotate_signing_key bootstrap")
    return key


def published_jwks() -> dict:
    keys = SigningKey.objects.filter(status__in=PUBLISHED_STATUSES).order_by("created_at")
    return {"keys": [key.public_jwk for key in keys]}


class DatabaseKeyResolver:
    """Key resolver for Auth's own token validation (no HTTP round-trip to itself)."""

    def __call__(self, kid: str):
        key = SigningKey.objects.filter(kid=kid, status__in=PUBLISHED_STATUSES).first()
        if key is None:
            raise TokenError("unknown_kid")
        return jwt.PyJWK(key.public_jwk, algorithm="EdDSA").key
