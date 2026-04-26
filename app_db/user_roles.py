"""Canonical role definitions and permission helpers.

All capability sets and role checks live here. Routes and templates should
use the helper functions or these constants instead of defining their own
role lists. See docs/ROLES_AND_PERMISSIONS.md for the permission matrix.
"""

from __future__ import annotations

from sqlalchemy import text

from app_db.engine import get_sql_engine

# --- Canonical role list (DB values) ---
# Enterprise naming: operator (staff), requestor (ticket requester), change_approver_1/2 (change workflow).
ROLE_CHOICES = (
    "viewer",
    "operator",
    "editor",
    "change_approver_1",
    "change_approver_2",
    "admin",
    "auditor",
    "requestor",
)
ALLOWED_ROLES = set(ROLE_CHOICES)
DEFAULT_ROLE = "viewer"

# Display names for UI (admin panel, home badge). DB values stay canonical.
ROLE_DISPLAY_NAMES = {
    "viewer": "Viewer",
    "operator": "Operator",
    "editor": "Editor",
    "change_approver_1": "Change Approver (L1)",
    "change_approver_2": "Change Approver (L2)",
    "admin": "Admin",
    "auditor": "Auditor",
    "requestor": "Requestor",
}


def get_role_display_name(role: str) -> str:
    """Return human-readable label for a role. Unknown roles get a capitalized fallback."""
    r = normalize_role(role)
    return ROLE_DISPLAY_NAMES.get(r, r.replace("_", " ").title() if r else "Viewer")


# --- Capability sets (named by capability, not by role) ---
# Roles that act as service-desk staff (assign/resolve/close).
# Decoupled from example/demo flags — this set defines internal staff privileges.
ROLES_SERVICE_DESK_STAFF = frozenset(
    {"operator", "editor", "change_approver_1", "change_approver_2", "admin"}
)

# Roles that can create/edit docs
ROLES_CAN_MANAGE_DOCS = frozenset(
    {"editor", "change_approver_1", "change_approver_2", "admin", "operator"}
)

# Roles that can do full CRUD on change requests (any status) and approve.
ROLES_CHANGE_FULL_CRUD = frozenset({"admin", "change_approver_1", "change_approver_2"})
ROLES_CHANGE_APPROVER_1 = frozenset({"change_approver_1", "admin"})
ROLES_CHANGE_APPROVER_2 = frozenset({"change_approver_2", "admin"})

# Roles that can mark approved change requests as complete (all staff internal roles).
ROLES_CAN_MARK_CHANGE_COMPLETE = ROLES_SERVICE_DESK_STAFF

# Admin-only (full mutate).
ROLES_ADMIN = frozenset({"admin"})

# Can view admin panel (user list, settings, SLA, audit log) — admin and auditor.
ROLES_CAN_VIEW_ADMIN = frozenset({"admin", "auditor"})
ROLES_AUDITOR = frozenset({"auditor"})

# Requestor — limited to own tickets; limited nav (ITOM-style).
ROLES_REQUESTOR = frozenset({"requestor"})

# Shift Scheduler: who can assign/change shifts and configure work hours (same as change approvers).
ROLES_SHIFT_MANAGE = frozenset({"admin", "change_approver_1", "change_approver_2"})


def normalize_role(value: str | None) -> str:
    """Return a valid role string; unknown values fall back to DEFAULT_ROLE."""
    candidate = (value or "").strip().lower()
    if candidate in ALLOWED_ROLES:
        return candidate
    return DEFAULT_ROLE


def can_manage_docs(role: str) -> bool:
    """True if this role can create and edit documentation."""
    r = normalize_role(role)
    if r == "admin":
        return True
    try:
        from app_db.rbac import get_role_capabilities

        return "can_manage_docs" in get_role_capabilities(r)
    except Exception:
        return r in ROLES_CAN_MANAGE_DOCS


def is_service_desk_staff(role: str) -> bool:
    """True if this role can assign/resolve/close tickets and see staff features."""
    r = normalize_role(role)
    if r == "admin":
        return True
    try:
        from app_db.rbac import get_role_capabilities

        return "service_desk_staff" in get_role_capabilities(r)
    except Exception:
        return r in ROLES_SERVICE_DESK_STAFF


# NOTE: The example/demo feature visibility helper was removed as the
# example features are being retired. Keep service-desk helper functions only.


def can_change_full_crud(role: str) -> bool:
    """True if this role can edit any change request and perform approvals."""
    r = normalize_role(role)
    if r == "admin":
        return True
    try:
        from app_db.rbac import get_role_capabilities

        return "change_full_crud" in get_role_capabilities(r)
    except Exception:
        return r in ROLES_CHANGE_FULL_CRUD


def can_approve_change_stage1(role: str) -> bool:
    """True if this role can approve at change approval stage 1."""
    r = normalize_role(role)
    if r == "admin":
        return True
    try:
        from app_db.rbac import get_role_capabilities

        return "change_approve_stage1" in get_role_capabilities(r)
    except Exception:
        return r in ROLES_CHANGE_APPROVER_1


def can_approve_change_stage2(role: str) -> bool:
    """True if this role can approve at change approval stage 2."""
    r = normalize_role(role)
    if r == "admin":
        return True
    try:
        from app_db.rbac import get_role_capabilities

        return "change_approve_stage2" in get_role_capabilities(r)
    except Exception:
        return r in ROLES_CHANGE_APPROVER_2


def can_mark_change_complete(role: str) -> bool:
    """True if this role can mark approved change requests as complete."""
    r = normalize_role(role)
    if r == "admin":
        return True
    try:
        from app_db.rbac import get_role_capabilities

        return "can_mark_change_complete" in get_role_capabilities(r)
    except Exception:
        return r in ROLES_CAN_MARK_CHANGE_COMPLETE


def is_admin(role: str) -> bool:
    """True if this role is administrator."""
    r = normalize_role(role)
    if r == "admin":
        return True
    try:
        from app_db.rbac import get_role_capabilities

        return "admin_access" in get_role_capabilities(r)
    except Exception:
        return r in ROLES_ADMIN


def is_requestor(role: str) -> bool:
    """True if this role is requestor (limited to own tickets; limited nav)."""
    r = normalize_role(role)
    try:
        from app_db.rbac import get_role_capabilities

        return "requestor_access" in get_role_capabilities(r)
    except Exception:
        return r in ROLES_REQUESTOR


def can_view_admin(role: str) -> bool:
    """True if this role can view the admin panel (read-only for auditor)."""
    r = normalize_role(role)
    if r == "admin":
        return True
    try:
        from app_db.rbac import get_role_capabilities

        return "can_view_admin" in get_role_capabilities(r)
    except Exception:
        return r in ROLES_CAN_VIEW_ADMIN


def is_auditor(role: str) -> bool:
    """True if this role is auditor (view-only admin access)."""
    r = normalize_role(role)
    try:
        from app_db.rbac import get_role_capabilities

        return "auditor_access" in get_role_capabilities(r)
    except Exception:
        return r in ROLES_AUDITOR


def can_manage_shifts(role: str) -> bool:
    """True if this role can assign/change shifts and configure work hours."""
    r = normalize_role(role)
    if r == "admin":
        return True
    try:
        from app_db.rbac import get_role_capabilities

        return "shift_manage" in get_role_capabilities(r)
    except Exception:
        return r in ROLES_SHIFT_MANAGE


def can_view_shifts(role: str) -> bool:
    """True if this role can view the shift schedule (staff)."""
    return normalize_role(role) in ROLES_SERVICE_DESK_STAFF


def ensure_user_role_column():
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                """
                ALTER TABLE IF EXISTS "user"
                ADD COLUMN IF NOT EXISTS role VARCHAR(32)
                """
            )
        )
        conn.execute(
            text(
                """
                UPDATE "user"
                SET role = :default_role
                WHERE role IS NULL OR btrim(role) = ''
                """
            ),
            {
                "default_role": DEFAULT_ROLE,
            },
        )


# Legacy role names (Phase B rename). Migrate existing DB values to new names once.
_LEGACY_ROLE_MIGRATIONS = (
    ("user", "operator"),
    ("customer", "requestor"),
    ("approval1", "change_approver_1"),
    ("approval2", "change_approver_2"),
)


def migrate_legacy_role_values() -> None:
    """One-time migration: update legacy role strings to enterprise names. Idempotent."""
    with get_sql_engine().begin() as conn:
        for old_role, new_role in _LEGACY_ROLE_MIGRATIONS:
            conn.execute(
                text(
                    """
                    UPDATE "user"
                    SET role = :new_role
                    WHERE role = :old_role
                    """
                ),
                {"old_role": old_role, "new_role": new_role},
            )
