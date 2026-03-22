"""Authentication routes: login, signup, logout, account, change-password, auth-check."""

from __future__ import annotations

import re

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app_db import User, db
from app_db.audit import log_audit
from app_db.models import validate_password
from flask_app.extensions import limiter, login_manager

bp = Blueprint("auth", __name__)


def _account_user() -> User | None:
    """Return the logged-in user row for account/profile views."""
    return db.session.get(User, current_user.id)


def _render_account(user: User):
    return render_template("account.html", user=user)


def _handle_profile_post(user: User):
    """Validate and persist profile contact fields; render account or redirect on success."""

    def _blank_to_none(value: str | None) -> str | None:
        cleaned = (value or "").strip()
        return cleaned if cleaned else None

    phone_whatsapp = (request.form.get("phone_whatsapp") or "").strip()
    phone_whatsapp = phone_whatsapp if phone_whatsapp else None

    teams_url = _blank_to_none(request.form.get("teams_url"))
    zoom_url = _blank_to_none(request.form.get("zoom_url"))
    other_url = _blank_to_none(request.form.get("other_url"))

    def _validate_http_url(value: str | None, field_name: str) -> bool:
        if value is None:
            return True
        if not re.match(r"^https?://", value, flags=re.IGNORECASE):
            flash(f"Invalid URL for {field_name}. Only http(s) links are allowed.")
            return False
        return True

    if not _validate_http_url(teams_url, "Ms Teams"):
        return _render_account(user)
    if not _validate_http_url(zoom_url, "Zoom"):
        return _render_account(user)
    if not _validate_http_url(other_url, "Other"):
        return _render_account(user)

    user.phone_whatsapp = phone_whatsapp
    user.teams_url = teams_url
    user.zoom_url = zoom_url
    user.other_url = other_url
    db.session.commit()

    log_audit(
        action="user.edit_contact",
        resource_type="user",
        resource_id=user.id,
        details=f"User '{user.username}' updated their profile contact details",
    )
    flash("Profile updated.")
    return redirect(url_for("home.index"))


def _handle_change_password_post(user: User):
    """Validate password change; render account or redirect on success."""
    current = request.form.get("current_password") or ""
    new_password = request.form.get("new_password") or ""
    confirm = request.form.get("confirm_password") or ""

    if not current:
        flash("Current password is required.")
        return _render_account(user)

    if not current_user.check_password(current):
        flash("Current password is incorrect.")
        return _render_account(user)

    password_error = validate_password(new_password)
    if password_error:
        flash(password_error)
        return _render_account(user)

    if new_password != confirm:
        flash("New password and confirmation do not match.")
        return _render_account(user)

    try:
        current_user.set_password(new_password)
        db.session.commit()
        log_audit(
            action="user.password_change",
            resource_type="user",
            resource_id=current_user.id,
            details=f"User '{current_user.username}' changed their password",
        )
        flash("Your password has been updated.")
        return redirect(url_for("home.index"))
    except ValueError:
        flash("Invalid new password.")
        return _render_account(user)


@login_manager.user_loader
def load_user(user_id: str) -> User | None:
    """Load a user by session ID for Flask-Login."""
    try:
        user_pk = int(user_id)
    except (TypeError, ValueError):
        return None
    user = db.session.get(User, user_pk)
    if user and not user.is_active:
        return None
    return user


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def login():
    """Display and handle the login form."""
    if current_user.is_authenticated:
        return redirect(url_for("home.index"))

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        if not username:
            flash("Invalid username or password")
        else:
            user = User.query.filter_by(username=username).first()

            if user and user.check_password(password):
                if not user.is_active:
                    flash("Your account has been suspended. Please contact the administrator.")
                    return render_template("login.html")

                login_user(user)
                log_audit(
                    action="auth.login.success",
                    resource_type="user",
                    resource_id=user.id,
                    details=f"User '{username}' logged in",
                    user_id=user.id,
                    username=user.username,
                )
                return redirect(url_for("home.index"))

            log_audit(
                action="auth.login.failure",
                details=f"Failed login attempt for username '{username}'",
            )
            flash("Invalid username or password")

    return render_template("login.html")


@bp.route("/signup", methods=["GET", "POST"])
@limiter.limit("5 per minute")
def signup():
    """Display and handle the self-service registration form."""
    from app_db.app_settings import get_allow_signup

    if current_user.is_authenticated:
        return redirect(url_for("home.index"))

    if not get_allow_signup():
        flash("Sign up is currently disabled.")
        return redirect(url_for("auth.login"))

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        if not username:
            flash("Username is required.")
        elif not email:
            flash("Email is required.")
        else:
            password_error = validate_password(password)
            if password_error:
                flash(password_error)
            else:
                user_exists = User.query.filter(
                    (User.username == username) | (User.email == email)
                ).first()
                if user_exists:
                    flash("Username or email already exists")
                else:
                    try:
                        new_user = User()
                        new_user.username = username
                        new_user.email = email
                        new_user.set_password(password)
                        db.session.add(new_user)
                        db.session.commit()
                        log_audit(
                            action="user.signup",
                            resource_type="user",
                            resource_id=new_user.id,
                            details=f"New user '{username}' self-registered",
                            user_id=new_user.id,
                            username=new_user.username,
                        )
                        flash("Account created! Please login.")
                        return redirect(url_for("auth.login"))
                    except ValueError:
                        flash("Invalid password.")

    return render_template("signup.html")


@bp.route("/logout")
@login_required
def logout():
    """Log out the current user and redirect to the login page."""
    # Some test doubles (e.g. _MockUser) may not define a ``username`` attribute,
    # so fall back to a stable identifier when building the audit message.
    username = getattr(current_user, "username", None)
    if not username:
        if hasattr(current_user, "get_id"):
            username = str(current_user.get_id())
        else:
            username = str(getattr(current_user, "id", "unknown"))

    log_audit(
        action="auth.logout",
        resource_type="user",
        resource_id=current_user.id,
        details=f"User '{username}' logged out",
    )
    logout_user()
    return redirect(url_for("auth.login"))


@bp.route("/account", methods=["GET", "POST"])
@login_required
@limiter.limit("5 per minute")
def account():
    """Unified profile and password settings for the logged-in user."""
    user = _account_user()
    if not user:
        flash("Profile not found.")
        return redirect(url_for("home.index"))

    if request.method == "POST":
        if "save_profile" in request.form:
            return _handle_profile_post(user)
        if "save_password" in request.form:
            return _handle_change_password_post(user)
        flash("Invalid form submission.")
        return _render_account(user)

    return _render_account(user)


@bp.route("/change-password", methods=["GET", "POST"])
@login_required
@limiter.limit("5 per minute")
def change_password():
    """Legacy URL for password change; GET redirects to /account#password."""
    if request.method == "GET":
        return redirect(url_for("auth.account") + "#password")

    user = _account_user()
    if not user:
        flash("Profile not found.")
        return redirect(url_for("home.index"))
    return _handle_change_password_post(user)


@bp.route("/profile", methods=["GET", "POST"])
@login_required
@limiter.limit("5 per minute")
def profile():
    """Legacy URL for profile edit; GET redirects to /account#profile."""
    if request.method == "GET":
        return redirect(url_for("auth.account") + "#profile")

    user = _account_user()
    if not user:
        flash("Profile not found.")
        return redirect(url_for("home.index"))
    return _handle_profile_post(user)


@bp.route("/auth-check")
def auth_check():
    """Lightweight endpoint for Streamlit auth polling (returns 200 or 401)."""
    if current_user.is_authenticated:
        return "Authenticated", 200
    return "Unauthorized", 401
