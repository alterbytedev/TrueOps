import re

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app_db import ROLE_CHOICES, Organization, User, db, normalize_role
from app_db.app_settings import (
    get_allow_signup,
    get_sla_target_hours,
    set_allow_signup,
    set_sla_target_hours,
)
from app_db.audit import get_recent_audit_logs, log_audit
from app_db.rbac import get_known_roles
from flask_app.routes.permissions import role_required

bp = Blueprint("admin", __name__)

USERNAME_MAX_LENGTH = 150
EMAIL_MAX_LENGTH = 150
MIN_PASSWORD_LENGTH = 8


@bp.route("/admin")
@login_required
@role_required("admin", message="Access denied: Admins only.")
def admin():
    users = User.query.order_by(User.username.asc()).all()
    audit_logs = get_recent_audit_logs(limit=100)
    total_users = len(users)
    active_users = sum(1 for user in users if user.is_active)
    suspended_users = total_users - active_users
    admin_users = sum(1 for user in users if (user.role or "viewer") == "admin")
    return render_template(
        "admin.html",
        users=users,
        roles=get_known_roles(),
        organizations=Organization.query.order_by(
            Organization.org_type.asc(), Organization.org_id_display.asc()
        ).all(),
        allow_signup_setting=get_allow_signup(),
        audit_logs=audit_logs,
        total_users=total_users,
        active_users=active_users,
        suspended_users=suspended_users,
        admin_users=admin_users,
        sla_critical_hours=get_sla_target_hours("critical"),
        sla_high_hours=get_sla_target_hours("high"),
        sla_medium_hours=get_sla_target_hours("medium"),
        sla_low_hours=get_sla_target_hours("low"),
    )


@bp.route("/admin/settings", methods=["POST"])
@login_required
@role_required("admin", message="Access denied: Admins only.")
def admin_settings():
    allow_signup_raw = (request.form.get("allow_signup") or "").strip().lower()
    allowed = allow_signup_raw in ("1", "true", "yes", "on")
    set_allow_signup(allowed)
    log_audit(
        action="settings.allow_signup",
        resource_type="setting",
        details=f"allow_signup set to {allowed}",
    )
    flash("Site settings updated.")
    return redirect(url_for("admin.admin"))


@bp.route("/admin/service-desk-sla", methods=["POST"])
@login_required
@role_required("admin", message="Access denied: Admins only.")
def admin_service_desk_sla():
    try:
        critical = max(0.25, min(720, float(request.form.get("sla_critical_hours") or 4)))
        high = max(0.25, min(720, float(request.form.get("sla_high_hours") or 8)))
        medium = max(0.25, min(720, float(request.form.get("sla_medium_hours") or 24)))
        low = max(0.25, min(720, float(request.form.get("sla_low_hours") or 72)))
    except (TypeError, ValueError):
        flash("Invalid SLA hours. Use numbers between 0.25 and 720.")
        return redirect(url_for("admin.admin"))
    set_sla_target_hours("critical", critical)
    set_sla_target_hours("high", high)
    set_sla_target_hours("medium", medium)
    set_sla_target_hours("low", low)
    log_audit(
        action="settings.service_desk_sla",
        resource_type="setting",
        details=f"SLA targets: critical={critical}h, high={high}h, medium={medium}h, low={low}h",
    )
    flash("Service Desk SLA targets updated.")
    return redirect(url_for("admin.admin"))


@bp.route("/admin/add", methods=["POST"])
@login_required
@role_required("admin", message="Access denied: Admins only.")
def admin_add_user():
    username = (request.form.get("username") or "").strip()
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""
    role_raw = (request.form.get("role") or "").strip().lower()
    role = normalize_role(role_raw)

    add_modal_param = {"open": "addModal"}

    if not username:
        flash("Username is required.")
        return redirect(url_for("admin.admin", **add_modal_param))
    if len(username) > USERNAME_MAX_LENGTH:
        flash("Username is too long.")
        return redirect(url_for("admin.admin", **add_modal_param))
    if not email:
        flash("Email is required.")
        return redirect(url_for("admin.admin", **add_modal_param))
    if len(email) > EMAIL_MAX_LENGTH:
        flash("Email is too long.")
        return redirect(url_for("admin.admin", **add_modal_param))
    if len(password) < MIN_PASSWORD_LENGTH:
        flash("Password must be at least 8 characters.")
        return redirect(url_for("admin.admin", **add_modal_param))
    if User.query.filter((User.username == username) | (User.email == email)).first():
        flash("Username or Email already exists")
        return redirect(url_for("admin.admin", **add_modal_param))

    try:
        new_user = User()
        new_user.username = username
        new_user.email = email
        new_user.organization_id = (request.form.get("organization_id") or "").strip() or None
        new_user.set_role(role)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()
        log_audit(
            action="user.create",
            resource_type="user",
            resource_id=new_user.id,
            details=f"Admin created user '{username}' with role '{role}'",
        )
        flash(f"User {username} added successfully with role '{role}'")
    except ValueError:
        flash("Invalid password.")
        return redirect(url_for("admin.admin", **add_modal_param))

    return redirect(url_for("admin.admin"))


@bp.route("/admin/edit/<int:user_id>", methods=["POST"])
@login_required
@role_required("admin", message="Access denied: Admins only.")
def admin_edit_user(user_id):
    user = User.query.get_or_404(user_id)
    username = (request.form.get("username") or "").strip()
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""
    role_raw = (request.form.get("role") or "").strip().lower()
    role = normalize_role(role_raw)

    def _blank_to_none(value: str | None) -> str | None:
        cleaned = (value or "").strip()
        return cleaned if cleaned else None

    # Contact fields
    phone_whatsapp = _blank_to_none(request.form.get("phone_whatsapp"))
    teams_url = _blank_to_none(request.form.get("teams_url"))
    zoom_url = _blank_to_none(request.form.get("zoom_url"))
    other_url = _blank_to_none(request.form.get("other_url"))

    if not username:
        flash("Username is required.")
        return redirect(url_for("admin.admin"))
    if len(username) > USERNAME_MAX_LENGTH:
        flash("Username is too long.")
        return redirect(url_for("admin.admin"))
    if not email:
        flash("Email is required.")
        return redirect(url_for("admin.admin"))
    if len(email) > EMAIL_MAX_LENGTH:
        flash("Email is too long.")
        return redirect(url_for("admin.admin"))
    other_with_username = User.query.filter(User.username == username, User.id != user_id).first()
    if other_with_username:
        flash("Another user already has that username.")
        return redirect(url_for("admin.admin"))
    other_with_email = User.query.filter(User.email == email, User.id != user_id).first()
    if other_with_email:
        flash("Another user already has that email.")
        return redirect(url_for("admin.admin"))

    if len(password) > 0 and len(password) < MIN_PASSWORD_LENGTH:
        flash("Password must be at least 8 characters, or leave blank to keep current.")
        return redirect(url_for("admin.admin"))

    def _validate_http_url(value: str | None, field_name: str) -> bool:
        if value is None:
            return True
        if not re.match(r"^https?://", value, flags=re.IGNORECASE):
            flash(f"Invalid URL for {field_name}. Only http(s) links are allowed.")
            return False
        return True

    if (
        not _validate_http_url(teams_url, "Ms Teams")
        or not _validate_http_url(zoom_url, "Zoom")
        or not _validate_http_url(other_url, "Other")
    ):
        return redirect(url_for("admin.admin"))

    user.username = username
    user.email = email
    user.organization_id = (request.form.get("organization_id") or "").strip() or None
    user.phone_whatsapp = phone_whatsapp
    user.teams_url = teams_url
    user.zoom_url = zoom_url
    user.other_url = other_url
    user.set_role(role)

    if password:
        try:
            user.set_password(password)
        except ValueError:
            flash("Invalid password.")
            return redirect(url_for("admin.admin"))

    db.session.commit()
    log_audit(
        action="user.edit",
        resource_type="user",
        resource_id=user.id,
        details=f"Admin updated user '{user.username}' (including possible contact changes) — role='{role}'",
    )
    flash(f"User {user.username} updated with role '{role}'")
    return redirect(url_for("admin.admin"))


@bp.route("/admin/suspend/<int:user_id>", methods=["POST"])
@login_required
@role_required("admin", message="Access denied: Admins only.")
def admin_suspend_user(user_id):
    if user_id == current_user.id:
        flash("You cannot suspend your own admin account!")
        return redirect(url_for("admin.admin"))

    user = User.query.get_or_404(user_id)
    user.is_active = False
    db.session.commit()
    log_audit(
        action="user.suspend",
        resource_type="user",
        resource_id=user_id,
        details=f"Admin suspended user '{user.username}'",
    )
    flash(f"User {user.username} suspended")
    return redirect(url_for("admin.admin"))


@bp.route("/admin/reactivate/<int:user_id>", methods=["POST"])
@login_required
@role_required("admin", message="Access denied: Admins only.")
def admin_reactivate_user(user_id):
    user = User.query.get_or_404(user_id)
    user.is_active = True
    db.session.commit()
    log_audit(
        action="user.reactivate",
        resource_type="user",
        resource_id=user_id,
        details=f"Admin reactivated user '{user.username}'",
    )
    flash(f"User {user.username} reactivated")
    return redirect(url_for("admin.admin"))


@bp.route("/admin/delete/<int:user_id>", methods=["POST"])
@login_required
@role_required("admin", message="Access denied: Admins only.")
def admin_delete_user(user_id):
    """Keep delete route for backward compatibility, but handle as suspension
    unless explicit permanent delete is implemented later.
    """
    return admin_suspend_user(user_id)


@bp.route("/admin/fragments/users")
@login_required
@role_required("admin", message="Access denied: Admins only.")
def admin_users_fragment():
    # Redirect to full admin page if not an HTMX request (avoid returning an unstyled fragment)
    if not request.headers.get("HX-Request"):
        return redirect(url_for("admin.admin", **request.args.to_dict()))

    q = (request.args.get("q") or "").strip()
    role = (request.args.get("role") or "").strip().lower()
    status = (request.args.get("status") or "all").strip().lower()

    users_q = User.query
    if q:
        like = f"%{q}%"
        users_q = users_q.filter((User.username.ilike(like)) | (User.email.ilike(like)))
    if role:
        users_q = users_q.filter(User.role == role)
    if status == "active":
        users_q = users_q.filter(User.is_active)
    elif status == "suspended":
        users_q = users_q.filter(~User.is_active)

    users = users_q.order_by(User.username.asc()).all()
    return render_template("admin/_users_fragment.html", users=users)
