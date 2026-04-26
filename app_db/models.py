"""ORM models for the application.

Core entities managed via Flask-SQLAlchemy. Add new domain models here
or in a dedicated `app_db/<feature>.py` for feature-scoped tables.
"""

from __future__ import annotations

import uuid

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app_db.base import db
from app_db.user_roles import normalize_role

# Minimum acceptable password length (shared constant — also used by route validators).
MIN_PASSWORD_LENGTH = 8


def validate_password(password: str) -> str | None:
    """Validate password complexity.

    Returns an error message string if invalid, or None if the password passes.

    Rules:
    - At least 8 characters
    - At least one uppercase letter
    - At least one lowercase letter
    - At least one digit
    """
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if not any(c.isupper() for c in password):
        return "Password must contain at least one uppercase letter."
    if not any(c.islower() for c in password):
        return "Password must contain at least one lowercase letter."
    if not any(c.isdigit() for c in password):
        return "Password must contain at least one digit."
    return None


class Organization(db.Model):
    """Organization anchor for internal and customer-visible records.

    Notes
    -----
    - `id` is a UUID v4 string (36 chars) for isolation and portability.
    - `org_type` is critical for visibility boundary logic.
    """

    __tablename__ = "organizations"

    id: str = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    org_id_display: str = db.Column(db.String(50), unique=True, nullable=False)
    org_type: str = db.Column(db.String(16), nullable=False)  # "internal" | "external"

    legal_name: str = db.Column(db.String(200), nullable=False)
    short_name: str = db.Column(db.String(100), nullable=False)
    tax_id: str | None = db.Column(db.String(64), nullable=True)
    sla_tier: str = db.Column(db.String(50), nullable=False, default="Standard")
    status: str = db.Column(db.String(32), nullable=False, default="active")

    address_street: str | None = db.Column(db.String(255), nullable=True)
    city: str | None = db.Column(db.String(100), nullable=True)
    province: str | None = db.Column(db.String(100), nullable=True)
    postal_code: str | None = db.Column(db.String(32), nullable=True)
    website_url: str | None = db.Column(db.String(255), nullable=True)

    # Optional anchor for who manages the org in the UI.
    account_manager_id: int | None = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)

    # --- Relationships ---
    members = db.relationship(
        "User",
        back_populates="organization",
        foreign_keys="User.organization_id",
    )
    tickets = db.relationship(
        "ServiceDeskTicket",
        back_populates="organization",
        foreign_keys="ServiceDeskTicket.organization_id",
    )
    change_requests = db.relationship(
        "ChangeRequest",
        back_populates="organization",
        foreign_keys="ChangeRequest.organization_id",
    )
    account_manager = db.relationship(
        "User",
        foreign_keys=[account_manager_id],
    )

    def __repr__(self) -> str:
        return (
            f"<Organization id={self.id!r} display={self.org_id_display!r} type={self.org_type!r}>"
        )


class User(UserMixin, db.Model):
    """Authenticated user account with role-based access control."""

    id: int = db.Column(db.Integer, primary_key=True)
    username: str = db.Column(db.String(150), unique=True, nullable=False)
    email: str = db.Column(db.String(150), unique=True, nullable=False)
    password: str = db.Column(db.String(256), nullable=False)
    role: str = db.Column(db.String(32), nullable=False, default="viewer")
    is_active: bool = db.Column(db.Boolean, nullable=False, default=True)

    # Optional contact details (visible/editable in the admin panel).
    # Store empty form submissions as NULL (see admin route handlers).
    phone_whatsapp: str | None = db.Column(db.String(64), nullable=True)
    teams_url: str | None = db.Column(db.String(512), nullable=True)
    zoom_url: str | None = db.Column(db.String(512), nullable=True)
    other_url: str | None = db.Column(db.String(512), nullable=True)

    # Optional organization anchor; if NULL the user is treated as "internal staff"
    # for visibility purposes.
    organization_id: str | None = db.Column(
        db.String(36), db.ForeignKey("organizations.id"), nullable=True
    )
    organization = db.relationship(
        "Organization",
        back_populates="members",
        foreign_keys=[organization_id],
    )

    def set_password(self, password: str) -> None:
        """Hash and store the password. Raises ValueError for blank input."""
        if password is None or not isinstance(password, str) or not password.strip():
            raise ValueError("Password must be a non-empty string")
        self.password = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        """Return True if *password* matches the stored hash."""
        return check_password_hash(self.password, password)

    def set_role(self, role: str) -> None:
        """Normalize and store a role. Unknown values fall back to 'viewer'."""
        self.role = normalize_role(role)

    def __repr__(self) -> str:
        return f"<User id={self.id} username={self.username!r} role={self.role!r}>"


class ChangeRequest(db.Model):
    """A change management request that goes through a two-stage approval workflow."""

    __tablename__ = "change_requests"
    __table_args__ = (db.Index("ix_change_requests_updated_at_id", "updated_at", "id"),)

    id: int = db.Column(db.Integer, primary_key=True)
    title: str = db.Column(db.String(200), nullable=False)
    background: str | None = db.Column(db.Text, nullable=True)
    current_state: str | None = db.Column(db.Text, nullable=True)
    planned_changes: str | None = db.Column(db.Text, nullable=True)
    rollback_plan: str | None = db.Column(db.Text, nullable=True)
    execute_at = db.Column(db.DateTime(timezone=True), nullable=True)
    severity: str = db.Column(db.String(20), nullable=False)
    attachment_filename: str | None = db.Column(db.String(255), nullable=True)
    status: str = db.Column(db.String(32), nullable=False)
    created_by: int = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        server_default=db.func.now(),
        onupdate=db.func.now(),
        nullable=False,
    )
    approved_by_1: int | None = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    approved_by_2: int | None = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    rejection_reason: str | None = db.Column(db.Text, nullable=True)
    rejected_by: int | None = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    rejected_at = db.Column(db.DateTime(timezone=True), nullable=True)
    completion_notes: str | None = db.Column(db.Text, nullable=True)

    organization_id: str = db.Column(
        db.String(36), db.ForeignKey("organizations.id"), nullable=False
    )
    is_customer_visible: bool = db.Column(db.Boolean, nullable=False, default=False)

    attachments = db.relationship(
        "ChangeRequestAttachment",
        back_populates="change_request",
        cascade="all, delete-orphan",
        order_by="ChangeRequestAttachment.created_at",
    )
    comments = db.relationship(
        "ChangeRequestComment",
        back_populates="change_request",
        cascade="all, delete-orphan",
    )
    organization = db.relationship(
        "Organization",
        back_populates="change_requests",
        foreign_keys=[organization_id],
    )

    @property
    def display_id(self) -> str:
        """Human-readable ID, e.g. CR-001."""
        return f"CR-{self.id:03d}"

    def __repr__(self) -> str:
        return f"<ChangeRequest id={self.id} status={self.status!r}>"


class ChangeRequestActivity(db.Model):
    """Log of lifecycle events for a change request."""

    __tablename__ = "change_request_activity"

    id: int = db.Column(db.Integer, primary_key=True)
    change_request_id: int = db.Column(
        db.Integer,
        db.ForeignKey("change_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: str = db.Column(db.String(32), nullable=False)
    performed_by_id: int | None = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    old_status: str | None = db.Column(db.String(32), nullable=True)
    new_status: str | None = db.Column(db.String(32), nullable=True)
    extra: str | None = db.Column(db.Text, nullable=True)  # e.g. rejection reason, notes

    def __repr__(self) -> str:
        return f"<ChangeRequestActivity id={self.id} cr_id={self.change_request_id} type={self.event_type!r}>"


class ChangeRequestAttachment(db.Model):
    """Supporting documentation for a change request."""

    __tablename__ = "change_request_attachments"

    id: int = db.Column(db.Integer, primary_key=True)
    change_request_id: int = db.Column(
        db.Integer,
        db.ForeignKey("change_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stored_filename: str = db.Column(db.String(255), nullable=False)
    original_filename: str | None = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    change_request = db.relationship("ChangeRequest", back_populates="attachments")

    def __repr__(self) -> str:
        return f"<ChangeRequestAttachment id={self.id} cr_id={self.change_request_id} file={self.stored_filename!r}>"


class ChangeRequestComment(db.Model):
    """A comment or internal note attached to a change request."""

    __tablename__ = "change_request_comments"
    __table_args__ = (
        db.Index("ix_change_request_comments_cr_id_created_at", "change_request_id", "created_at"),
    )

    id: int = db.Column(db.Integer, primary_key=True)
    change_request_id: int = db.Column(
        db.Integer,
        db.ForeignKey("change_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: int = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    body: str = db.Column(db.Text, nullable=False)
    is_internal: bool = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    change_request = db.relationship("ChangeRequest", back_populates="comments")
    attachments = db.relationship(
        "ChangeRequestCommentAttachment",
        back_populates="comment",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<ChangeRequestComment id={self.id} cr_id={self.change_request_id}>"


class ChangeRequestCommentAttachment(db.Model):
    """Attachment record for a change request comment."""

    __tablename__ = "change_request_comment_attachments"

    id: int = db.Column(db.Integer, primary_key=True)
    comment_id: int = db.Column(
        db.Integer,
        db.ForeignKey("change_request_comments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stored_filename: str = db.Column(db.String(255), nullable=False)
    original_filename: str | None = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    comment = db.relationship("ChangeRequestComment", back_populates="attachments")

    def __repr__(self) -> str:
        return f"<ChangeRequestCommentAttachment id={self.id} comment_id={self.comment_id} file={self.stored_filename!r}>"


class ServiceDeskTicket(db.Model):
    """An incident/request/ticket tracked by the Service Desk area."""

    __tablename__ = "service_desk_tickets"
    __table_args__ = (db.Index("ix_service_desk_tickets_updated_at_id", "updated_at", "id"),)

    id: int = db.Column(db.Integer, primary_key=True)
    type: str = db.Column(db.String(20), nullable=False, default="incident")
    title: str = db.Column(db.String(300), nullable=False)
    description: str = db.Column(db.Text, nullable=False)
    priority: str = db.Column(db.String(20), nullable=False, default="medium")
    status: str = db.Column(db.String(32), nullable=False, default="open")
    category: str | None = db.Column(db.String(100), nullable=True)
    requester_id: int = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    assignee_id: int | None = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    due_at = db.Column(db.DateTime(timezone=True), nullable=True)
    resolved_at = db.Column(db.DateTime(timezone=True), nullable=True)
    closed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    attachment_filename: str | None = db.Column(db.String(255), nullable=True)
    timer_started_at = db.Column(db.DateTime(timezone=True), nullable=True)
    timer_paused_at = db.Column(db.DateTime(timezone=True), nullable=True)
    accumulated_active_seconds: int = db.Column(db.Integer, nullable=False, default=0)
    accumulated_paused_seconds: int = db.Column(db.Integer, nullable=False, default=0)
    escalated_at = db.Column(db.DateTime(timezone=True), nullable=True)
    attachments = db.relationship(
        "ServiceDeskAttachment",
        back_populates="ticket",
        cascade="all, delete-orphan",
    )
    comments = db.relationship(
        "ServiceDeskComment",
        backref="ticket",
        cascade="all, delete-orphan",
    )
    pending_logs = db.relationship(
        "ServiceDeskPendingLog",
        backref="ticket",
        cascade="all, delete-orphan",
    )
    activity_logs = db.relationship(
        "ServiceDeskActivityLog",
        backref="ticket",
        cascade="all, delete-orphan",
    )
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        server_default=db.func.now(),
        onupdate=db.func.now(),
        nullable=False,
    )

    organization_id: str = db.Column(
        db.String(36), db.ForeignKey("organizations.id"), nullable=False
    )
    is_customer_visible: bool = db.Column(db.Boolean, nullable=False, default=False)

    @property
    def display_number(self) -> str:
        return f"SD-{self.id:04d}"

    organization = db.relationship(
        "Organization",
        back_populates="tickets",
        foreign_keys=[organization_id],
    )

    def __repr__(self) -> str:
        return f"<ServiceDeskTicket id={self.id} status={self.status!r}>"


class ServiceDeskAttachment(db.Model):
    """Attachment record for a service desk ticket."""

    __tablename__ = "service_desk_attachments"

    id: int = db.Column(db.Integer, primary_key=True)
    ticket_id: int = db.Column(
        db.Integer, db.ForeignKey("service_desk_tickets.id", ondelete="CASCADE"), nullable=False
    )
    stored_filename: str = db.Column(db.String(255), nullable=False)
    original_filename: str | None = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    ticket = db.relationship("ServiceDeskTicket", back_populates="attachments")

    def __repr__(self) -> str:
        return f"<ServiceDeskAttachment id={self.id} ticket_id={self.ticket_id} file={self.stored_filename!r}>"


class ServiceDeskPendingLog(db.Model):
    """Log of each time a ticket was set to pending (SLA timer paused)."""

    __tablename__ = "service_desk_pending_log"
    # Index created in ensure_service_desk_tables() with IF NOT EXISTS to avoid duplicate on startup

    id: int = db.Column(db.Integer, primary_key=True)
    ticket_id: int = db.Column(
        db.Integer,
        db.ForeignKey("service_desk_tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reason: str = db.Column(db.Text, nullable=False)
    paused_at = db.Column(db.DateTime(timezone=True), nullable=False)
    resumed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    paused_duration_seconds: int | None = db.Column(db.Integer, nullable=True)

    def __repr__(self) -> str:
        return f"<ServiceDeskPendingLog id={self.id} ticket_id={self.ticket_id}>"


class ServiceDeskActivityLog(db.Model):
    """Log of assignment and status changes for a service desk ticket."""

    __tablename__ = "service_desk_activity_log"

    id: int = db.Column(db.Integer, primary_key=True)
    ticket_id: int = db.Column(
        db.Integer,
        db.ForeignKey("service_desk_tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: str = db.Column(db.String(20), nullable=False)  # 'assignment' | 'status_change'
    performed_by_id: int | None = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    # Assignment fields (nullable when event_type != 'assignment')
    old_assignee_id: int | None = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    new_assignee_id: int | None = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    # Status fields (nullable when event_type != 'status_change')
    old_status: str | None = db.Column(db.String(32), nullable=True)
    new_status: str | None = db.Column(db.String(32), nullable=True)
    extra: str | None = db.Column(db.Text, nullable=True)  # e.g. pending_reason

    def __repr__(self) -> str:
        return f"<ServiceDeskActivityLog id={self.id} ticket_id={self.ticket_id} event_type={self.event_type!r}>"


class ServiceDeskCommentAttachment(db.Model):
    """Attachment record for a service desk comment (chat message)."""

    __tablename__ = "service_desk_comment_attachments"

    id: int = db.Column(db.Integer, primary_key=True)
    comment_id: int = db.Column(
        db.Integer,
        db.ForeignKey("service_desk_comments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stored_filename: str = db.Column(db.String(255), nullable=False)
    original_filename: str | None = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    comment = db.relationship("ServiceDeskComment", back_populates="attachments")

    def __repr__(self) -> str:
        return f"<ServiceDeskCommentAttachment id={self.id} comment_id={self.comment_id} file={self.stored_filename!r}>"


class ServiceDeskComment(db.Model):
    """A comment or internal note attached to a Service Desk ticket."""

    __tablename__ = "service_desk_comments"
    __table_args__ = (
        db.Index("ix_service_desk_comments_ticket_id_created_at", "ticket_id", "created_at"),
    )

    id: int = db.Column(db.Integer, primary_key=True)
    ticket_id: int = db.Column(
        db.Integer,
        db.ForeignKey("service_desk_tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: int = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    body: str = db.Column(db.Text, nullable=False)
    is_internal: bool = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    attachments = db.relationship(
        "ServiceDeskCommentAttachment",
        back_populates="comment",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<ServiceDeskComment id={self.id} ticket_id={self.ticket_id}>"


class DocumentationPage(db.Model):
    """A markdown-based documentation page with slug-based URL and tagging."""

    __tablename__ = "documentation_pages"

    id: int = db.Column(db.Integer, primary_key=True)
    title: str = db.Column(db.String(200), nullable=False)
    slug: str = db.Column(db.String(220), nullable=False, unique=True, index=True)
    summary: str | None = db.Column(db.String(320), nullable=True)
    content_html: str = db.Column(db.Text, nullable=False)
    tags_csv: str | None = db.Column(db.String(500), nullable=True)
    created_by: int = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        server_default=db.func.now(),
        onupdate=db.func.now(),
        nullable=False,
        index=True,
    )

    def __repr__(self) -> str:
        return f"<DocumentationPage id={self.id} slug={self.slug!r}>"


class UserTodoItem(db.Model):
    """Personal todo list item for a user."""

    __tablename__ = "user_todo_items"

    id: int = db.Column(db.Integer, primary_key=True)
    user_id: int = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    text: str = db.Column(db.String(500), nullable=False)
    completed: bool = db.Column(db.Boolean, default=False, nullable=False)
    sort_order: int = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    def __repr__(self) -> str:
        return f"<UserTodoItem id={self.id} user_id={self.user_id} completed={self.completed}>"


class UserNotepad(db.Model):
    """Personal scratchpad note for a user."""

    __tablename__ = "user_notepads"

    id: int = db.Column(db.Integer, primary_key=True)
    user_id: int = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    title: str = db.Column(db.String(200), nullable=False)
    content: str = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        server_default=db.func.now(),
        onupdate=db.func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<UserNotepad id={self.id} user_id={self.user_id} title={self.title!r}>"


class UserNotification(db.Model):
    """In-app notification for users involved in change requests or service desk tickets."""

    __tablename__ = "user_notifications"
    __table_args__ = (
        db.Index("ix_user_notifications_user_created", "user_id", "created_at"),
        db.Index("ix_user_notifications_user_read", "user_id", "is_read"),
    )

    id: int = db.Column(db.Integer, primary_key=True)
    user_id: int = db.Column(
        db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    notification_type: str = db.Column(db.String(32), nullable=False)
    title: str = db.Column(db.String(200), nullable=False)
    body: str | None = db.Column(db.Text, nullable=True)
    link_url: str | None = db.Column(db.String(500), nullable=True)
    source_type: str | None = db.Column(db.String(20), nullable=True)
    source_id: int | None = db.Column(db.Integer, nullable=True)
    is_read: bool = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    user = db.relationship("User", backref="notifications")

    def __repr__(self) -> str:
        return f"<UserNotification id={self.id} user_id={self.user_id} type={self.notification_type!r}>"


# --- Shift Scheduler ---

WORK_MODE_24H = "24h"
WORK_MODE_BUSINESS_HOURS = "business_hours"
SHIFT_WORK_MODES = (WORK_MODE_24H, WORK_MODE_BUSINESS_HOURS)


class ShiftScheduleConfig(db.Model):
    """Singleton config for shift scheduler: work mode and business hours."""

    __tablename__ = "shift_schedule_config"

    id: int = db.Column(db.Integer, primary_key=True)
    work_mode: str = db.Column(db.String(32), nullable=False, default=WORK_MODE_24H)
    business_start_time = db.Column(db.Time, nullable=True)  # e.g. 09:00
    business_end_time = db.Column(db.Time, nullable=True)  # e.g. 17:00
    timezone: str = db.Column(db.String(64), nullable=False, default="UTC")
    updated_at = db.Column(
        db.DateTime(timezone=True),
        server_default=db.func.now(),
        onupdate=db.func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<ShiftScheduleConfig id={self.id} work_mode={self.work_mode!r}>"


class ShiftTemplate(db.Model):
    """Reusable shift slot definition (e.g. Morning 06:00–14:00, Night 22:00–06:00)."""

    __tablename__ = "shift_templates"

    id: int = db.Column(db.Integer, primary_key=True)
    name: str = db.Column(db.String(100), nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    color: str | None = db.Column(db.String(20), nullable=True)  # e.g. #3b82f6 or CSS color name
    min_people: int = db.Column(db.Integer, nullable=False, default=1, server_default="1")
    max_people: int | None = db.Column(db.Integer, nullable=True)

    assignments = db.relationship(
        "ShiftAssignment",
        back_populates="shift_template",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<ShiftTemplate id={self.id} name={self.name!r}>"


class ShiftAssignment(db.Model):
    """Assignment of a user to a shift template on a specific date (one per user per day)."""

    __tablename__ = "shift_assignments"
    __table_args__ = (
        db.UniqueConstraint("user_id", "date", name="uq_shift_assignments_user_date"),
    )

    id: int = db.Column(db.Integer, primary_key=True)
    user_id: int = db.Column(
        db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True
    )
    shift_template_id: int | None = db.Column(
        db.Integer,
        db.ForeignKey("shift_templates.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    date = db.Column(db.Date, nullable=False, index=True)
    is_off: bool = db.Column(db.Boolean, nullable=False, default=False)
    created_by: int = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True),
        server_default=db.func.now(),
        nullable=False,
    )

    user = db.relationship("User", foreign_keys=[user_id])
    created_by_user = db.relationship("User", foreign_keys=[created_by])
    shift_template = db.relationship("ShiftTemplate", back_populates="assignments")

    def __repr__(self) -> str:
        return f"<ShiftAssignment id={self.id} user_id={self.user_id} date={self.date}>"


class RBACCapability(db.Model):
    """Named capability (permission) in the RBAC system.

    System capabilities are seeded at startup from existing role definitions.
    Administrators can create custom capabilities (future extension).
    """

    __tablename__ = "rbac_capabilities"
    __table_args__ = (db.UniqueConstraint("key", name="uq_rbac_capabilities_key"),)

    id: int = db.Column(db.Integer, primary_key=True)
    key: str = db.Column(db.String(64), unique=True, nullable=False)
    label: str = db.Column(db.String(120), nullable=False)
    description: str | None = db.Column(db.Text, nullable=True)
    sort_order: int = db.Column(db.Integer, nullable=False, default=0)
    is_system: bool = db.Column(db.Boolean, nullable=False, default=False)

    role_capabilities = db.relationship(
        "RBACRoleCapability",
        back_populates="capability",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<RBACCapability key={self.key!r}>"


class RBACRoleCapability(db.Model):
    """Association of a capability to a role.

    Many-to-many link: role_name (string, not FK) to capability (FK).
    Allows custom roles not in the user.role enum.
    """

    __tablename__ = "rbac_role_capabilities"
    __table_args__ = (
        db.UniqueConstraint(
            "role_name", "capability_key", name="uq_rbac_role_capabilities_role_cap"
        ),
    )

    id: int = db.Column(db.Integer, primary_key=True)
    role_name: str = db.Column(db.String(64), nullable=False, index=True)
    capability_key: str = db.Column(
        db.String(64), db.ForeignKey("rbac_capabilities.key"), nullable=False, index=True
    )

    capability = db.relationship("RBACCapability", back_populates="role_capabilities")

    def __repr__(self) -> str:
        return f"<RBACRoleCapability role={self.role_name!r} cap={self.capability_key!r}>"
