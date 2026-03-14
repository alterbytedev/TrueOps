"""Unit tests for app_db.user_roles."""

import pytest

from app_db.user_roles import (
    can_approve_change_stage1,
    can_approve_change_stage2,
    can_change_full_crud,
    can_manage_docs,
    can_mark_change_complete,
    can_see_example_features,
    can_view_admin,
    is_admin,
    is_auditor,
    is_requestor,
    is_service_desk_staff,
    normalize_role,
)


def test_normalize_role_valid_lowercase():
    assert normalize_role("admin") == "admin"
    assert normalize_role("viewer") == "viewer"
    assert normalize_role("operator") == "operator"
    assert normalize_role("editor") == "editor"
    assert normalize_role("change_approver_1") == "change_approver_1"
    assert normalize_role("change_approver_2") == "change_approver_2"
    assert normalize_role("requestor") == "requestor"
    assert normalize_role("auditor") == "auditor"


def test_normalize_role_valid_uppercase():
    assert normalize_role("ADMIN") == "admin"
    assert normalize_role("VIEWER") == "viewer"
    assert normalize_role("OPERATOR") == "operator"
    assert normalize_role("REQUESTOR") == "requestor"


def test_normalize_role_valid_with_whitespace():
    assert normalize_role(" editor ") == "editor"
    assert normalize_role("  admin  ") == "admin"


def test_normalize_role_legacy_fallback_to_default():
    """Legacy role names (user, customer, approval1, approval2) are not in ROLE_CHOICES; fall back to viewer."""
    assert normalize_role("user") == "viewer"
    assert normalize_role("customer") == "viewer"
    assert normalize_role("approval1") == "viewer"
    assert normalize_role("approval2") == "viewer"


def test_normalize_role_invalid_returns_default():
    assert normalize_role("unknown") == "viewer"
    assert normalize_role("superuser") == "viewer"
    assert normalize_role("") == "viewer"


def test_normalize_role_none_returns_default():
    assert normalize_role(None) == "viewer"


# --- Helper functions ---


def test_can_manage_docs():
    assert can_manage_docs("editor") is True
    assert can_manage_docs("change_approver_1") is True
    assert can_manage_docs("change_approver_2") is True
    assert can_manage_docs("admin") is True
    assert can_manage_docs("operator") is False
    assert can_manage_docs("viewer") is False
    assert can_manage_docs("requestor") is False


def test_is_service_desk_staff():
    assert is_service_desk_staff("operator") is True
    assert is_service_desk_staff("editor") is True
    assert is_service_desk_staff("change_approver_1") is True
    assert is_service_desk_staff("change_approver_2") is True
    assert is_service_desk_staff("admin") is True
    assert is_service_desk_staff("viewer") is False
    assert is_service_desk_staff("requestor") is False


def test_can_see_example_features():
    assert can_see_example_features("operator") is True
    assert can_see_example_features("admin") is True
    assert can_see_example_features("viewer") is False
    assert can_see_example_features("requestor") is False


def test_can_change_full_crud():
    assert can_change_full_crud("admin") is True
    assert can_change_full_crud("change_approver_1") is True
    assert can_change_full_crud("change_approver_2") is True
    assert can_change_full_crud("editor") is False
    assert can_change_full_crud("operator") is False
    assert can_change_full_crud("viewer") is False


def test_can_approve_change_stage1():
    assert can_approve_change_stage1("change_approver_1") is True
    assert can_approve_change_stage1("admin") is True
    assert can_approve_change_stage1("change_approver_2") is False
    assert can_approve_change_stage1("editor") is False


def test_can_approve_change_stage2():
    assert can_approve_change_stage2("change_approver_2") is True
    assert can_approve_change_stage2("admin") is True
    assert can_approve_change_stage2("change_approver_1") is False
    assert can_approve_change_stage2("editor") is False


def test_can_mark_change_complete():
    assert can_mark_change_complete("operator") is True
    assert can_mark_change_complete("editor") is True
    assert can_mark_change_complete("change_approver_1") is True
    assert can_mark_change_complete("change_approver_2") is True
    assert can_mark_change_complete("admin") is True
    assert can_mark_change_complete("viewer") is False
    assert can_mark_change_complete("requestor") is False
    assert can_mark_change_complete("auditor") is False


def test_is_admin():
    assert is_admin("admin") is True
    assert is_admin("editor") is False
    assert is_admin("viewer") is False


def test_is_requestor():
    assert is_requestor("requestor") is True
    assert is_requestor("viewer") is False
    assert is_requestor("operator") is False


def test_can_view_admin():
    assert can_view_admin("admin") is True
    assert can_view_admin("auditor") is True
    assert can_view_admin("viewer") is False
    assert can_view_admin("operator") is False
    assert can_view_admin("requestor") is False


def test_is_auditor():
    assert is_auditor("auditor") is True
    assert is_auditor("admin") is False
    assert is_auditor("viewer") is False


def test_helpers_normalize_role():
    """Helpers accept any input and use normalize_role; unknown role falls back to viewer."""
    assert can_manage_docs("UNKNOWN") is False
    assert is_admin("UNKNOWN") is False
    assert is_auditor("UNKNOWN") is False
    assert is_requestor("UNKNOWN") is False
    assert can_view_admin("UNKNOWN") is False
    assert is_service_desk_staff("  operator  ") is True
