"""Admin RBAC management: dynamic role-to-capability assignment.

Provides routes for viewing and modifying role capabilities through a web UI.
All routes require admin access and are audit-logged.
"""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required

from app_db.audit import log_audit
from app_db.rbac import (
    create_role,
    delete_role,
    get_all_capabilities,
    get_all_role_capability_matrix,
    get_known_roles,
    get_users_with_role,
    set_role_capabilities,
)
from flask_app.routes.permissions import admin_required

bp = Blueprint("admin_rbac", __name__)


@bp.route("/admin/rbac")
@login_required
@admin_required()
def rbac_index():
    """Display the RBAC capability matrix: all roles and their capabilities."""
    capabilities = get_all_capabilities()
    matrix = get_all_role_capability_matrix()
    known_roles = get_known_roles()

    # Enrich matrix with user counts and metadata
    role_data = []
    for role_name in sorted(known_roles):
        user_count = get_users_with_role(role_name)
        is_system = role_name in (
            "viewer",
            "operator",
            "editor",
            "change_approver_1",
            "change_approver_2",
            "admin",
            "auditor",
            "requestor",
        )
        role_data.append(
            {
                "name": role_name,
                "user_count": user_count,
                "is_system": is_system,
                "capabilities": matrix.get(role_name, set()),
            }
        )

    return render_template(
        "admin/rbac.html",
        role_data=role_data,
        capabilities=capabilities,
    )


@bp.route("/admin/rbac/roles", methods=["POST"])
@login_required
@admin_required()
def rbac_create_role():
    """Create a new custom role."""
    role_name = (request.form.get("role_name") or "").strip().lower()

    if not role_name:
        flash("Role name is required.")
        return redirect(url_for("admin_rbac.rbac_index"))

    try:
        create_role(role_name)
        log_audit(
            action="rbac.role.create",
            resource_type="rbac_role",
            resource_id=role_name,
            details=f"Custom role created: {role_name}",
        )
        flash(f"Role '{role_name}' created successfully.")
    except ValueError as e:
        flash(f"Error creating role: {e}")

    return redirect(url_for("admin_rbac.rbac_index"))


@bp.route("/admin/rbac/roles/<role_name>", methods=["POST"])
@login_required
@admin_required()
def rbac_delete_role(role_name: str):
    """Delete a custom role.

    Refuses deletion if:
    - Role is a system role
    - Users are assigned to the role
    """
    try:
        delete_role(role_name)
        log_audit(
            action="rbac.role.delete",
            resource_type="rbac_role",
            resource_id=role_name,
            details=f"Custom role deleted: {role_name}",
        )
        flash(f"Role '{role_name}' deleted successfully.")
    except ValueError as e:
        flash(f"Error deleting role: {e}")

    return redirect(url_for("admin_rbac.rbac_index"))


@bp.route("/admin/rbac/roles/<role_name>/capabilities", methods=["POST"])
@login_required
@admin_required()
def rbac_update_role_capabilities(role_name: str):
    """Update a role's capabilities.

    Receives checkboxes for each capability. Unchecked = not included.
    Replaces the entire capability set atomically.
    """
    if role_name == "admin":
        flash("Admin role capabilities cannot be modified.")
        return redirect(url_for("admin_rbac.rbac_index"))

    # Gather checked capabilities from form
    all_capabilities = get_all_capabilities()
    capability_keys = [cap["key"] for cap in all_capabilities]
    selected_capabilities = [
        key for key in capability_keys if request.form.get(f"capability_{key}") == "on"
    ]

    try:
        set_role_capabilities(role_name, selected_capabilities)
        log_audit(
            action="rbac.capabilities.update",
            resource_type="rbac_role",
            resource_id=role_name,
            details=f"Capabilities for {role_name} updated to: {selected_capabilities}",
        )
        flash(f"Capabilities for '{role_name}' updated successfully.")
    except ValueError as e:
        flash(f"Error updating capabilities: {e}")

    return redirect(url_for("admin_rbac.rbac_index"))
