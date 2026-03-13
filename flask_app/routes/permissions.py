"""Authorization decorators for Flask route protection.

Usage
-----
    from flask_app.routes.permissions import role_required, admin_required

    @bp.route("/my-page")
    @login_required
    @role_required("editor", "admin", message="You need editor access.")
    def my_page():
        ...

    @bp.route("/admin-only")
    @login_required
    @admin_required()
    def admin_only():
        ...
"""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any

from flask import flash, redirect, url_for
from flask_login import current_user

from app_db import normalize_role


def role_required(*allowed_roles: str, message: str = "Access denied.") -> Callable:
    """Restrict a view to users whose role is in *allowed_roles*.

    Must be stacked **after** ``@login_required`` and **after** ``@bp.route``:

        @bp.route("/path")
        @login_required
        @role_required("editor", "admin")
        def view(): ...

    Args:
        *allowed_roles: One or more role strings that are permitted.
        message: Flash message shown to users who are denied access.

    Returns:
        A decorator that wraps the view function.
    """
    allowed = {normalize_role(role) for role in allowed_roles if role}

    def outer(fn: Callable) -> Callable:
        @wraps(fn)
        def inner(*args: Any, **kwargs: Any) -> Any:
            role = normalize_role(getattr(current_user, "role", "viewer"))
            if role in allowed:
                return fn(*args, **kwargs)
            flash(message)
            return redirect(url_for("home.index"))

        return inner

    return outer


def admin_required(message: str = "Access denied: Admins only.") -> Callable:
    """Shortcut decorator that restricts access to admin users only.

    Equivalent to ``@role_required("admin", message=message)``.
    """
    return role_required("admin", message=message)
