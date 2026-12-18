import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

from apps.accounts.models import UserStatus

User = get_user_model()

pytestmark = pytest.mark.django_db


def test_create_user_defaults():
    user = User.objects.create_user("Asha@Example.COM", "a-strong-passphrase")
    assert user.email == "Asha@example.com"
    assert user.status == UserStatus.ACTIVE
    assert user.is_active is True
    assert user.email_verified is False
    assert user.token_version == 0
    assert user.failed_login_count == 0
    assert user.is_platform_admin is False
    assert user.check_password("a-strong-passphrase")


def test_create_user_without_password_is_unusable():
    user = User.objects.create_user("oauth@example.com")
    assert user.has_usable_password() is False


def test_create_user_requires_email():
    with pytest.raises(ValueError):
        User.objects.create_user("")


def test_email_unique_case_insensitive():
    User.objects.create_user("dup@example.com")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user("DUP@example.com")


def test_invalid_status_rejected_by_db():
    user = User.objects.create_user("status@example.com")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=user.pk).update(status="banned")


@pytest.mark.parametrize("status", [UserStatus.SUSPENDED, UserStatus.DEACTIVATED])
def test_non_active_status_is_inactive(status):
    user = User.objects.create_user("inactive@example.com", status=status)
    assert user.is_active is False


def test_natural_key_lookup_is_case_insensitive():
    user = User.objects.create_user("lookup@example.com")
    assert User.objects.get_by_natural_key("LOOKUP@example.com") == user
