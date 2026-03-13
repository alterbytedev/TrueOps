"""Audit logging for sensitive operations.

Provides the ``AuditLog`` ORM model and the ``log_audit`` helper function.
Records security-relevant events so administrators can review who did what and
when.

Events logged automatically:
- Login success / failure
- User create / edit / delete (via admin panel or scripts)
- Role changes
- Password changes
- Site settings changes

Usage
-----
    from app_db.audit import log_audit

    log_audit(
        action="user.create",
        resource_type="user",
        resource_id=new_user.id,
        details=f"Created user '{username}' with role '{role}'",
    )
"""

from __future__ import annotations

import logging
from typing import Any

from flask import request
from flask_login import current_user

from app_db.base import db

logger = logging.getLogger(__name__)


class AuditLog(db.Model):
    """Immutable record of a security-relevant action."""

    __tablename__ = "audit_logs"

    id: int = db.Column(db.Integer, primary_key=True)
    user_id: int | None = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    username: str | None = db.Column(db.String(150), nullable=True)
    action: str = db.Column(db.String(100), nullable=False, index=True)
    resource_type: str | None = db.Column(db.String(50), nullable=True)
    resource_id: int | None = db.Column(db.Integer, nullable=True)
    details: str | None = db.Column(db.Text, nullable=True)
    ip_address: str | None = db.Column(db.String(45), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        server_default=db.func.now(),
        nullable=False,
        index=True,
    )

    def __repr__(self) -> str:
        return f"<AuditLog id={self.id} action={self.action!r} user={self.username!r}>"


def log_audit(
    action: str,
    resource_type: str | None = None,
    resource_id: int | None = None,
    details: str | None = None,
    user_id: int | None = None,
    username: str | None = None,
) -> None:
    """Write an audit log entry.

    Can be called inside or outside a request context. If called during a
    request, the current user and remote IP are captured automatically.

    Args:
        action: Short dotted event name, e.g. ``"user.create"`` or
                ``"auth.login.success"``.
        resource_type: The type of entity affected, e.g. ``"user"`` or
                       ``"setting"``.
        resource_id: The primary key of the affected entity, if applicable.
        details: Free-form description logged for human review.
        user_id: Override the acting user's ID (defaults to ``current_user.id``).
        username: Override the acting user's name (defaults to
                  ``current_user.username``).
    """
    # Resolve acting user from request context when not explicitly provided.
    _user_id: int | None = user_id
    _username: str | None = username
    _ip: str | None = None

    try:
        if hasattr(current_user, "id") and current_user.is_authenticated:
            if _user_id is None:
                _user_id = current_user.id
            if _username is None:
                _username = getattr(current_user, "username", None)
        _ip = _get_remote_ip()
    except RuntimeError:
        # Outside of request context (e.g. scripts) — that's fine.
        pass

    try:
        entry = AuditLog(
            user_id=_user_id,
            username=_username,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            ip_address=_ip,
        )
        db.session.add(entry)
        db.session.commit()
    except Exception as exc:  # noqa: BLE001
        # Audit logging must never crash the main request.
        logger.error("Failed to write audit log entry (action=%r): %s", action, exc)
        db.session.rollback()


def _get_remote_ip() -> str | None:
    """Return the client IP, honouring X-Forwarded-For when behind a proxy."""
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.remote_addr


def get_recent_audit_logs(limit: int = 200) -> list[Any]:
    """Return the most recent audit log entries for the admin view."""
    return (
        AuditLog.query.order_by(AuditLog.created_at.desc())
        .limit(limit)
        .all()
    )
