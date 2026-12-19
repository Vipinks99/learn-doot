import os
import stat
from datetime import timedelta
from io import StringIO

import pytest
from cryptography.hazmat.primitives import serialization
from django.core.exceptions import ImproperlyConfigured
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.security.keys import (
    KeyRotationError,
    bootstrap_signing_key,
    generate_next_key,
    jwk_thumbprint,
    load_private_key,
    promote_next_key,
    retire_expired_keys,
)
from apps.security.models import SigningKey, SigningKeyStatus

pytestmark = pytest.mark.django_db


def test_rfc7638_thumbprint_vector():
    # RFC 8037 Appendix A.3 test vector.
    jwk = {"crv": "Ed25519", "kty": "OKP", "x": "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo"}
    assert jwk_thumbprint(jwk) == "kPrK_qmxVWaYVA9wwBF6Iuo3vVzz7TxHCTwXBygrS4k"


def test_generate_writes_private_key_file_only(key_dir):
    key = generate_next_key()
    path = key_dir / f"{key.kid}.pem"
    assert key.status == SigningKeyStatus.NEXT
    assert key.private_key_ref == f"file:{path}"
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert set(key.public_jwk) == {"kty", "crv", "x", "kid", "alg", "use"}
    assert "d" not in key.public_jwk
    assert jwk_thumbprint(key.public_jwk) == key.kid


def test_only_one_next_key(key_dir):
    generate_next_key()
    with pytest.raises(KeyRotationError):
        generate_next_key()


def test_db_allows_single_active_key(key_dir):
    first = bootstrap_signing_key()
    with pytest.raises(IntegrityError), transaction.atomic():
        SigningKey.objects.create(
            kid="other", public_jwk={}, private_key_ref="env:X", status=SigningKeyStatus.ACTIVE
        )
    assert first.status == SigningKeyStatus.ACTIVE


def test_db_rejects_unknown_ref_scheme():
    with pytest.raises(IntegrityError), transaction.atomic():
        SigningKey.objects.create(
            kid="k", public_jwk={}, private_key_ref="raw:secret", status=SigningKeyStatus.NEXT
        )


def test_bootstrap_is_idempotent(key_dir):
    key = bootstrap_signing_key()
    assert key.status == SigningKeyStatus.ACTIVE
    assert bootstrap_signing_key() is None
    assert SigningKey.objects.count() == 1


def test_promote_waits_for_jwks_caches(key_dir, settings):
    settings.SIGNING_KEY_PROMOTE_AFTER_SECONDS = 900
    generate_next_key()
    with pytest.raises(KeyRotationError):
        promote_next_key()
    later = timezone.now() + timedelta(seconds=901)
    assert promote_next_key(now=later).status == SigningKeyStatus.ACTIVE


def test_full_rotation_cycle(key_dir, settings):
    settings.SIGNING_KEY_RETIRE_AFTER_SECONDS = 1800
    old = bootstrap_signing_key()
    new = generate_next_key()
    now = timezone.now()
    promote_next_key(force=True, now=now)

    old.refresh_from_db()
    new.refresh_from_db()
    assert new.status == SigningKeyStatus.ACTIVE
    assert old.status == SigningKeyStatus.RETIRING
    assert old.retire_after == now + timedelta(seconds=1800)

    assert retire_expired_keys(now=now + timedelta(seconds=1799)) == []
    assert retire_expired_keys(now=now + timedelta(seconds=1800)) == [old.kid]
    old.refresh_from_db()
    assert old.status == SigningKeyStatus.RETIRED


def test_promote_refuses_unreadable_private_key(key_dir):
    SigningKey.objects.create(
        kid="k", public_jwk={}, private_key_ref="env:MISSING_KEY", status=SigningKeyStatus.NEXT
    )
    with pytest.raises(ImproperlyConfigured):
        promote_next_key(force=True)
    assert not SigningKey.objects.filter(status=SigningKeyStatus.ACTIVE).exists()


def test_load_private_key_from_env(key_dir, monkeypatch):
    key = generate_next_key()
    pem = (key_dir / f"{key.kid}.pem").read_text()
    monkeypatch.setenv("JWT_PRIVATE_KEY_TEST", pem)
    loaded = load_private_key("env:JWT_PRIVATE_KEY_TEST")
    raw = loaded.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    assert len(raw) == 32


@pytest.mark.parametrize("ref", ["env:NOT_SET_ANYWHERE", "file:/nonexistent.pem", "vault:x"])
def test_load_private_key_errors(ref):
    with pytest.raises(ImproperlyConfigured):
        load_private_key(ref)


def test_command_lifecycle(key_dir):
    out = StringIO()
    call_command("rotate_signing_key", "bootstrap", stdout=out)
    call_command("rotate_signing_key", "generate", stdout=out)
    with pytest.raises(CommandError):
        call_command("rotate_signing_key", "promote", stdout=out)
    call_command("rotate_signing_key", "promote", "--force", stdout=out)
    call_command("rotate_signing_key", "list", stdout=out)
    statuses = sorted(SigningKey.objects.values_list("status", flat=True))
    assert statuses == [SigningKeyStatus.ACTIVE, SigningKeyStatus.RETIRING]
