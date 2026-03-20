"""Unit tests for app_db.models.

Tests the User, ChangeRequest, and DocumentationPage ORM models, plus the
validate_password() helper. These tests do not require a database connection.
"""

import pytest

from app_db.models import ChangeRequest, User, validate_password

# ── validate_password ────────────────────────────────────────────────────────


class TestValidatePassword:
    def test_valid_password_returns_none(self):
        assert validate_password("SecurePass1") is None

    def test_too_short_returns_error(self):
        err = validate_password("Ab1")
        assert err is not None
        assert "8" in err

    def test_no_uppercase_returns_error(self):
        err = validate_password("securepass1")
        assert err is not None
        assert "uppercase" in err.lower()

    def test_no_lowercase_returns_error(self):
        err = validate_password("SECUREPASS1")
        assert err is not None
        assert "lowercase" in err.lower()

    def test_no_digit_returns_error(self):
        err = validate_password("SecurePassWord")
        assert err is not None
        assert "digit" in err.lower()

    def test_exactly_eight_chars_is_valid(self):
        assert validate_password("Secure1x") is None

    def test_empty_password_fails(self):
        err = validate_password("")
        assert err is not None


# ── User model ───────────────────────────────────────────────────────────────


class TestUserModel:
    def test_set_and_check_password(self, app_context):
        user = User()
        user.username = "alice"
        user.email = "alice@example.com"
        user.set_password("Password1")
        assert user.check_password("Password1") is True
        assert user.check_password("wrongpassword") is False

    def test_set_password_rejects_blank(self, app_context):
        user = User()
        with pytest.raises(ValueError):
            user.set_password("")

    def test_set_password_rejects_whitespace_only(self, app_context):
        user = User()
        with pytest.raises(ValueError):
            user.set_password("   ")

    def test_set_role_normalizes_valid_role(self, app_context):
        user = User()
        user.username = "bob"
        user.email = "bob@example.com"
        user.set_role("editor")
        assert user.role == "editor"

    def test_set_role_falls_back_for_unknown(self, app_context):
        user = User()
        user.set_role("superadmin")
        assert user.role == "viewer"

    def test_repr_includes_username(self, app_context):
        user = User()
        user.id = 99
        user.username = "testuser"
        user.role = "viewer"
        assert "testuser" in repr(user)


# ── ChangeRequest model ───────────────────────────────────────────────────────


class TestChangeRequestModel:
    def test_display_id_format(self):
        cr = ChangeRequest()
        cr.id = 1
        assert cr.display_id == "CR-001"

    def test_display_id_pads_to_three_digits(self):
        cr = ChangeRequest()
        cr.id = 42
        assert cr.display_id == "CR-042"

    def test_display_id_handles_large_ids(self):
        cr = ChangeRequest()
        cr.id = 1234
        assert cr.display_id == "CR-1234"
