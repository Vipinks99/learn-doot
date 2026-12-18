import pytest
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError


def test_argon2_is_primary_hasher():
    assert make_password("a-strong-passphrase").startswith("argon2$argon2id$")


@pytest.mark.parametrize(
    ("password", "code"),
    [
        ("short1!", "password_too_short"),
        ("x" * 129 + "Zq9", "password_too_long"),
        ("password123", "password_too_common"),
    ],
)
def test_password_policy_rejects(password, code):
    with pytest.raises(ValidationError) as excinfo:
        validate_password(password)
    assert code in {e.code for e in excinfo.value.error_list}


@pytest.mark.parametrize("password", ["correct horse battery", "1234567890987"])
def test_password_policy_accepts_without_composition_rules(password):
    validate_password(password)
