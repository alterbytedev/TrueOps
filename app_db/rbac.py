"""Dynamic RBAC system: database-driven role-to-capability mappings.

This module manages the core RBAC operations: querying capabilities, managing roles,
and seeding system capabilities at startup. All capability checks in user_roles.py
delegate to this layer with a fallback to hardcoded frozensets for safety.
"""

from __future__ import annotations

import logging
from typing import Any

from app_db.base import db
from app_db.models import RBACCapability, RBACRoleCapability
from app_db.user_roles import (
    ALLOWED_ROLES,
    ROLES_ADMIN,
    ROLES_AUDITOR,
    ROLES_CAN_MANAGE_DOCS,
    ROLES_CAN_MARK_CHANGE_COMPLETE,
    ROLES_CAN_VIEW_ADMIN,
    ROLES_CHANGE_APPROVER_1,
    ROLES_CHANGE_APPROVER_2,
    ROLES_CHANGE_FULL_CRUD,
    ROLES_REQUESTOR,
    ROLES_SERVICE_DESK_STAFF,
    ROLES_SHIFT_MANAGE,
)

logger = logging.getLogger(__name__)

# Map of capability key → definition (label, description, is_system).
# Seeded from existing ROLES_* frozensets in user_roles.py.
_SYSTEM_CAPABILITIES = {
    "service_desk_staff": {
        "label": "Service Desk Staff",
        "description": "Can assign, resolve, and close tickets",
        "roles": ROLES_SERVICE_DESK_STAFF,
    },
    "can_manage_docs": {
        "label": "Manage Documentation",
        "description": "Can create and edit documentation",
        "roles": ROLES_CAN_MANAGE_DOCS,
    },
    "change_full_crud": {
        "label": "Change Full CRUD",
        "description": "Can create, edit any change request and approve",
        "roles": ROLES_CHANGE_FULL_CRUD,
    },
    "change_approve_stage1": {
        "label": "Change Approval (Stage 1)",
        "description": "Can approve at change approval stage 1",
        "roles": ROLES_CHANGE_APPROVER_1,
    },
    "change_approve_stage2": {
        "label": "Change Approval (Stage 2)",
        "description": "Can approve at change approval stage 2",
        "roles": ROLES_CHANGE_APPROVER_2,
    },
    "can_mark_change_complete": {
        "label": "Mark Change Complete",
        "description": "Can mark approved change requests as complete",
        "roles": ROLES_CAN_MARK_CHANGE_COMPLETE,
    },
    "admin_access": {
        "label": "Admin Access",
        "description": "Full administrative access (unrestricted)",
        "roles": ROLES_ADMIN,
    },
    "can_view_admin": {
        "label": "View Admin Panel",
        "description": "Can view admin panel (read-only for auditor)",
        "roles": ROLES_CAN_VIEW_ADMIN,
    },
    "auditor_access": {
        "label": "Auditor Access",
        "description": "Read-only administrative access",
        "roles": ROLES_AUDITOR,
    },
    "requestor_access": {
        "label": "Requestor Access",
        "description": "Limited to own tickets; limited navigation",
        "roles": ROLES_REQUESTOR,
    },
    "shift_manage": {
        "label": "Shift Management",
        "description": "Can assign/change shifts and configure work hours",
        "roles": ROLES_SHIFT_MANAGE,
    },
}


def ensure_rbac_tables() -> None:
    """Create RBAC tables if they don't exist and seed system capabilities.

    Called at app startup from flask_app/__init__.py. Idempotent:
    only inserts capabilities if they don't already exist.
    """
    db.create_all()

    # Check if capabilities already seeded (e.g., from a previous run).
    existing_keys = {c.key for c in RBACCapability.query.all()}

    for key, defn in _SYSTEM_CAPABILITIES.items():
        if key not in existing_keys:
            cap = RBACCapability(
                key=key,
                label=defn["label"],
                description=defn["description"],
                is_system=True,
                sort_order=list(_SYSTEM_CAPABILITIES.keys()).index(key),
            )
            db.session.add(cap)

    db.session.commit()

    # Seed initial role-capability mappings from frozensets.
    for key, defn in _SYSTEM_CAPABILITIES.items():
        for role in defn["roles"]:
            existing = RBACRoleCapability.query.filter_by(
                role_name=role, capability_key=key
            ).first()
            if not existing:
                rc = RBACRoleCapability(role_name=role, capability_key=key)
                db.session.add(rc)

    db.session.commit()
    logger.info(f"RBAC tables initialized with {len(_SYSTEM_CAPABILITIES)} system capabilities")


def get_role_capabilities(role_name: str) -> frozenset[str]:
    """Return the frozenset of capability keys assigned to a role.

    Args:
        role_name: The role string (e.g., "editor", "admin")

    Returns:
        Frozenset of capability keys (e.g., {"can_manage_docs", "service_desk_staff"})
        If role not found, returns empty frozenset.
    """
    rows = RBACRoleCapability.query.filter_by(role_name=role_name).all()
    return frozenset(r.capability_key for r in rows) if rows else frozenset()


def get_all_capabilities() -> list[dict[str, Any]]:
    """Return all system capabilities as dicts.

    Returns:
        List of dicts: [{"key": "...", "label": "...", "description": "...",
                         "is_system": True}, ...]
    """
    caps = RBACCapability.query.order_by(RBACCapability.sort_order).all()
    return [
        {
            "key": c.key,
            "label": c.label,
            "description": c.description,
            "is_system": c.is_system,
        }
        for c in caps
    ]


def get_all_role_capability_matrix() -> dict[str, set[str]]:
    """Return all roles and their capabilities as a dict.

    Returns:
        Dict mapping role_name → set of capability keys
        E.g., {"admin": {"admin_access", "can_manage_docs", ...}, "editor": {...}}
    """
    rows = RBACRoleCapability.query.all()
    matrix: dict[str, set[str]] = {}
    for row in rows:
        if row.role_name not in matrix:
            matrix[row.role_name] = set()
        matrix[row.role_name].add(row.capability_key)
    return matrix


def set_role_capabilities(role_name: str, capability_keys: list[str]) -> None:
    """Replace a role's capabilities atomically.

    Deletes all existing role-capability links for the role, then inserts new ones.
    admin role is protected: raises ValueError if attempted.

    Args:
        role_name: The role to update
        capability_keys: List of capability keys to assign (e.g., ["can_manage_docs"])

    Raises:
        ValueError: If role_name is "admin"
    """
    if role_name == "admin":
        raise ValueError("Admin role capabilities cannot be modified")

    # Delete existing links
    RBACRoleCapability.query.filter_by(role_name=role_name).delete()

    # Insert new links
    for cap_key in capability_keys:
        rc = RBACRoleCapability(role_name=role_name, capability_key=cap_key)
        db.session.add(rc)

    db.session.commit()
    logger.info(f"Role {role_name!r} capabilities updated to {capability_keys}")


def create_role(role_name: str) -> None:
    """Create a new custom role.

    Validates that the role name is valid and doesn't already exist.
    New roles start with no capabilities.

    Args:
        role_name: The new role name (must be snake_case alphanumeric)

    Raises:
        ValueError: If role_name is invalid or already exists
    """
    if not role_name or not role_name.isidentifier() or role_name[0].isdigit():
        raise ValueError(f"Invalid role name: {role_name!r}")

    # Don't allow system role names to be recreated
    if role_name in ALLOWED_ROLES:
        raise ValueError(f"Role {role_name!r} is a system role and cannot be recreated")

    # Check if already exists (either in predefined or custom roles)
    existing = RBACRoleCapability.query.filter_by(role_name=role_name).first()
    if existing:
        raise ValueError(f"Role {role_name!r} already exists")

    # Creating a role means just recording it in the system.
    # For now, we just log it. The role becomes "known" when first assigned to a user
    # or when capabilities are assigned. This is by design: empty roles don't clutter the system.
    logger.info(f"Custom role created: {role_name!r}")


def delete_role(role_name: str) -> bool:
    """Delete a custom role.

    System roles (admin, viewer, editor, etc.) cannot be deleted.
    Refuses deletion if users are assigned to the role.

    Args:
        role_name: The role to delete

    Returns:
        True if deleted, False if role is system or in use

    Raises:
        ValueError: If role is system or users are assigned
    """
    if role_name in ALLOWED_ROLES:
        raise ValueError(f"System role {role_name!r} cannot be deleted")

    # Check if any users have this role
    from app_db.models import User

    user_count = User.query.filter_by(role=role_name).count()
    if user_count > 0:
        raise ValueError(f"Cannot delete role {role_name!r}: {user_count} user(s) assigned")

    # Delete all role-capability links
    RBACRoleCapability.query.filter_by(role_name=role_name).delete()
    db.session.commit()
    logger.info(f"Custom role deleted: {role_name!r}")
    return True


def get_known_roles() -> list[str]:
    """Return all known roles: system roles + any custom roles in the database.

    Used for role dropdowns in admin UI.

    Returns:
        Sorted list of role names
    """
    # System roles (from ALLOWED_ROLES)
    roles = set(ALLOWED_ROLES)

    # Custom roles (any role_name in rbac_role_capabilities not in ALLOWED_ROLES)
    custom = (
        db.session.query(RBACRoleCapability.role_name)
        .filter(~RBACRoleCapability.role_name.in_(ALLOWED_ROLES))
        .distinct()
        .all()
    )
    roles.update(r[0] for r in custom)

    # Also check for any user.role values that are not in above (data recovery)
    from app_db.models import User

    user_roles = db.session.query(User.role).filter(User.role.isnot(None)).distinct().all()
    roles.update(r[0] for r in user_roles if r[0])

    return sorted(roles)


def get_users_with_role(role_name: str) -> int:
    """Count users assigned to a role.

    Args:
        role_name: The role to check

    Returns:
        Number of users with this role
    """
    from app_db.models import User

    return User.query.filter_by(role=role_name).count()
