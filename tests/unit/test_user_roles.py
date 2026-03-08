"""Unit tests for app_db.user_roles."""

import pytest

from app_db.user_roles import normalize_role


def test_normalize_role_valid_lowercase():
    assert normalize_role("admin") == "admin"
    assert normalize_role("viewer") == "viewer"
    assert normalize_role("editor") == "editor"
    assert normalize_role("approval1") == "approval1"
    assert normalize_role("approval2") == "approval2"


def test_normalize_role_valid_uppercase():
    assert normalize_role("ADMIN") == "admin"
    assert normalize_role("VIEWER") == "viewer"


def test_normalize_role_valid_with_whitespace():
    assert normalize_role(" editor ") == "editor"
    assert normalize_role("  admin  ") == "admin"


def test_normalize_role_invalid_returns_default():
    assert normalize_role("unknown") == "viewer"
    assert normalize_role("superuser") == "viewer"
    assert normalize_role("") == "viewer"


def test_normalize_role_none_returns_default():
    assert normalize_role(None) == "viewer"
