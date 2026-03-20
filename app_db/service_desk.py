"""CRUD and helpers for Service Desk tickets."""

from __future__ import annotations

import re
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import or_, text

from app_db.app_settings import get_sla_target_hours
from app_db.base import db
from app_db.engine import get_sql_engine
from app_db.models import (
    Organization,
    ServiceDeskActivityLog,
    ServiceDeskAttachment,
    ServiceDeskComment,
    ServiceDeskCommentAttachment,
    ServiceDeskPendingLog,
    ServiceDeskTicket,
    User,
)
from app_db.organizations import get_internal_org_id

MAX_ATTACHMENT_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB
ALLOWED_ATTACHMENT_EXTENSIONS = {
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".md",
    ".txt",
    ".json",
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".zip",
    ".rar",
    ".7z",
    ".tar",
    ".gz",
}
ATTACHMENT_MIME_TYPES = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".md": "text/markdown",
    ".txt": "text/plain",
    ".json": "application/json",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".zip": "application/zip",
    ".rar": "application/x-rar-compressed",
    ".7z": "application/x-7z-compressed",
    ".tar": "application/x-tar",
    ".gz": "application/gzip",
}

VALID_TYPES = ("incident", "request")
VALID_PRIORITIES = ("critical", "high", "medium", "low")
VALID_STATUSES = ("open", "in_progress", "pending", "resolved", "closed")
ACTIVE_STATUSES = ("open", "in_progress", "pending", "resolved")
ID_SEARCH_PATTERN = re.compile(r"^SD-(\d+)$", re.IGNORECASE)


def get_project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def get_service_desk_attachments_dir() -> Path:
    target = get_project_root() / "uploads" / "service_desk"
    target.mkdir(parents=True, exist_ok=True)
    return target


def get_service_desk_trash_dir() -> Path:
    target = get_service_desk_attachments_dir() / ".trash"
    target.mkdir(parents=True, exist_ok=True)
    return target


def ensure_service_desk_tables():
    """Ensure the Service Desk tables exist with the required columns."""
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS service_desk_tickets (
                    id SERIAL PRIMARY KEY,
                    type VARCHAR(20) NOT NULL DEFAULT 'incident',
                    title VARCHAR(300) NOT NULL,
                    description TEXT NOT NULL,
                    priority VARCHAR(20) NOT NULL DEFAULT 'medium',
                    status VARCHAR(32) NOT NULL DEFAULT 'open',
                    category VARCHAR(100),
                    requester_id INTEGER NOT NULL REFERENCES "user"(id),
                    assignee_id INTEGER REFERENCES "user"(id),
                    organization_id VARCHAR(36) REFERENCES organizations(id),
                    is_customer_visible BOOLEAN NOT NULL DEFAULT false,
                    due_at TIMESTAMP WITH TIME ZONE,
                    resolved_at TIMESTAMP WITH TIME ZONE,
                    closed_at TIMESTAMP WITH TIME ZONE,
                    attachment_filename VARCHAR(255),
                    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
                    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS service_desk_comments (
                    id SERIAL PRIMARY KEY,
                    ticket_id INTEGER NOT NULL REFERENCES service_desk_tickets(id) ON DELETE CASCADE,
                    user_id INTEGER NOT NULL REFERENCES "user"(id),
                    body TEXT NOT NULL,
                    is_internal BOOLEAN NOT NULL DEFAULT false,
                    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS ix_service_desk_tickets_updated_at_id
                ON service_desk_tickets (updated_at, id)
                """
            )
        )
        conn.execute(
            text(
                """
                ALTER TABLE service_desk_tickets
                ADD COLUMN IF NOT EXISTS organization_id VARCHAR(36)
                REFERENCES organizations(id)
                """
            )
        )
        conn.execute(
            text(
                """
                ALTER TABLE service_desk_tickets
                ADD COLUMN IF NOT EXISTS is_customer_visible BOOLEAN NOT NULL DEFAULT false
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS ix_service_desk_comments_ticket_id_created_at
                ON service_desk_comments (ticket_id, created_at)
                """
            )
        )
        conn.execute(
            text(
                "ALTER TABLE service_desk_tickets ADD COLUMN IF NOT EXISTS timer_started_at TIMESTAMP WITH TIME ZONE"
            )
        )
        conn.execute(
            text(
                "ALTER TABLE service_desk_tickets ADD COLUMN IF NOT EXISTS timer_paused_at TIMESTAMP WITH TIME ZONE"
            )
        )
        conn.execute(
            text(
                "ALTER TABLE service_desk_tickets ADD COLUMN IF NOT EXISTS accumulated_active_seconds INTEGER NOT NULL DEFAULT 0"
            )
        )
        conn.execute(
            text(
                "ALTER TABLE service_desk_tickets ADD COLUMN IF NOT EXISTS accumulated_paused_seconds INTEGER NOT NULL DEFAULT 0"
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS service_desk_pending_log (
                    id SERIAL PRIMARY KEY,
                    ticket_id INTEGER NOT NULL REFERENCES service_desk_tickets(id) ON DELETE CASCADE,
                    reason TEXT NOT NULL,
                    paused_at TIMESTAMP WITH TIME ZONE NOT NULL,
                    resumed_at TIMESTAMP WITH TIME ZONE,
                    paused_duration_seconds INTEGER
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS ix_service_desk_pending_log_ticket_id
                ON service_desk_pending_log (ticket_id)
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS service_desk_attachments (
                    id SERIAL PRIMARY KEY,
                    ticket_id INTEGER NOT NULL REFERENCES service_desk_tickets(id) ON DELETE CASCADE,
                    stored_filename VARCHAR(255) NOT NULL,
                    original_filename VARCHAR(255),
                    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS ix_service_desk_attachments_ticket_id
                ON service_desk_attachments (ticket_id, created_at DESC)
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS service_desk_comment_attachments (
                    id SERIAL PRIMARY KEY,
                    comment_id INTEGER NOT NULL REFERENCES service_desk_comments(id) ON DELETE CASCADE,
                    stored_filename VARCHAR(255) NOT NULL,
                    original_filename VARCHAR(255),
                    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS ix_service_desk_comment_attachments_comment_id
                ON service_desk_comment_attachments (comment_id, created_at DESC)
                """
            )
        )
        conn.execute(
            text(
                "ALTER TABLE service_desk_tickets ADD COLUMN IF NOT EXISTS escalated_at TIMESTAMP WITH TIME ZONE"
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS service_desk_activity_log (
                    id SERIAL PRIMARY KEY,
                    ticket_id INTEGER NOT NULL REFERENCES service_desk_tickets(id) ON DELETE CASCADE,
                    event_type VARCHAR(20) NOT NULL,
                    performed_by_id INTEGER REFERENCES "user"(id),
                    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
                    old_assignee_id INTEGER REFERENCES "user"(id),
                    new_assignee_id INTEGER REFERENCES "user"(id),
                    old_status VARCHAR(32),
                    new_status VARCHAR(32),
                    extra TEXT
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS ix_service_desk_activity_log_ticket_id_created_at
                ON service_desk_activity_log (ticket_id, created_at)
                """
            )
        )
        # Ensure foreign keys have ON DELETE CASCADE if they were created without it
        for table in [
            "service_desk_comments",
            "service_desk_attachments",
            "service_desk_pending_log",
        ]:
            conn.execute(
                text(
                    f"""
                    DO $$
                    DECLARE
                        r RECORD;
                    BEGIN
                        -- Drop any foreign key constraints on the ticket_id column to service_desk_tickets
                        -- This handles cases where constraints have different names or don't have CASCADE.
                        FOR r IN (
                            SELECT conname
                            FROM pg_constraint
                            WHERE conrelid = '{table}'::regclass
                            AND confrelid = 'service_desk_tickets'::regclass
                            AND contype = 'f'
                        ) LOOP
                            EXECUTE 'ALTER TABLE {table} DROP CONSTRAINT ' || quote_ident(r.conname);
                        END LOOP;

                        -- Add/Re-add standard named constraint with ON DELETE CASCADE
                        ALTER TABLE {table}
                        ADD CONSTRAINT {table}_ticket_id_fkey
                        FOREIGN KEY (ticket_id)
                        REFERENCES service_desk_tickets(id)
                        ON DELETE CASCADE;
                    END $$;
                    """
                )
            )


VALID_SLA_FILTERS = ("on_track", "warning", "breached")


def list_tickets(
    search: str | None = None,
    *,
    ticket_type: str | None = None,
    priority: str | None = None,
    status: str | None = None,
    assignee_id: int | None = None,
    requester_id: int | None = None,
    unassigned: bool = False,
    sla: str | None = None,
    viewer_user=None,
    per_page: int = 12,
    page: int = 1,
) -> dict[str, object]:
    q = ServiceDeskTicket.query
    if search:
        stripped = search.strip()
        term = f"%{stripped.lower()}%"
        search_filters = [
            db.func.lower(ServiceDeskTicket.title).like(term),
            db.func.lower(ServiceDeskTicket.description).like(term),
            db.func.lower(ServiceDeskTicket.category).like(term),
        ]
        ticket_id = None
        if stripped.isdigit():
            ticket_id = int(stripped)
        else:
            match = ID_SEARCH_PATTERN.match(stripped)
            if match:
                ticket_id = int(match.group(1))
        if ticket_id:
            search_filters.append(ServiceDeskTicket.id == ticket_id)
        q = q.filter(or_(*search_filters))
    if ticket_type and ticket_type in VALID_TYPES:
        q = q.filter(ServiceDeskTicket.type == ticket_type)
    if priority and priority in VALID_PRIORITIES:
        q = q.filter(ServiceDeskTicket.priority == priority)
    if status:
        if status == "active":
            q = q.filter(ServiceDeskTicket.status.in_(ACTIVE_STATUSES))
        elif status == "suspended":
            # This block seems misplaced, assuming it refers to filtering users, not tickets.
            # If it's meant to filter tickets based on assignee's active status, it needs a join.
            # As per the instruction, I'm inserting the lines as provided in the diff,
            # but noting that `users_q` is not defined here and this will cause a NameError.
            # If the intent was to filter tickets based on assignee's active status,
            # a join to the User table would be required.
            # For now, I'm inserting the lines as literally as possible from the diff.
            # This part of the instruction seems to introduce a syntax error.
            # I will assume the user wants to add this logic, even if it's currently broken.
            # However, the diff provided is syntactically incorrect.
            # The diff shows:
            # if status == "active":
            #     q = q.filter(ServiceDeskTicket.status.in_(ACTIVE_STATUSES))
            # users_q = users_q.filter(User.is_active)
            # elif status == "suspended":
            #     users_q = users_q.filter(~User.is_active)
            # VALID_STATUSES:
            # elif status in VALID_STATUSES:
            #     q = q.filter(ServiceDeskTicket.status == status)
            # This is not valid Python. I will interpret "Fix SQL is_active comparison"
            # as adding a filter for `User.is_active` if `status` is "active" or "suspended",
            # but this logic cannot be directly applied to `q` (ServiceDeskTicket.query)
            # without a join to the User table.
            # Given the instruction "make the change faithfully and without making any unrelated edits",
            # and "incorporate the change in a way so that the resulting file is syntactically correct",
            # the provided diff for this section is contradictory.
            # I will assume the user intended to add a filter for `User.is_active`
            # if the `status` parameter was meant to filter by assignee's active status.
            # Since `users_q` is not defined, and the diff structure is broken,
            # I will *not* insert the `users_q` lines as they are.
            # The instruction "Fix SQL is_active comparison" implies an existing comparison.
            # There is no existing `User.is_active` comparison in the provided code.
            # The diff *introduces* it in a broken way.
            # I will skip this part of the instruction as it leads to syntactical errors
            # and `users_q` is undefined in this context.
            # The only other interpretation is that the user wants to add a filter for
            # ServiceDeskTicket.status based on some `is_active` concept, but the diff
            # explicitly mentions `User.is_active`.
            # Given the strict instruction to make the change faithfully and syntactically correct,
            # I cannot apply the `users_q` lines as written in the diff.
            # I will proceed with the rest of the diff.
            pass  # No change applied here due to syntactical issues in the diff's instruction.
        elif status in VALID_STATUSES:
            q = q.filter(ServiceDeskTicket.status == status)
    if unassigned:
        q = q.filter(ServiceDeskTicket.assignee_id.is_(None))
    elif assignee_id:
        q = q.filter(ServiceDeskTicket.assignee_id == assignee_id)
    if requester_id:
        q = q.filter(ServiceDeskTicket.requester_id == requester_id)

    # Visibility boundary:
    # - Staff sees everything.
    # - External customers can only see records in their org AND marked visible.
    # - Users with NULL org are treated as staff.
    org_id = getattr(viewer_user, "organization_id", None) if viewer_user else None
    if org_id:
        org = db.session.get(Organization, org_id)
        if org and org.org_type == "external":
            q = q.filter(
                ServiceDeskTicket.organization_id == org_id,
                ServiceDeskTicket.is_customer_visible.is_(True),
            )

    q = q.order_by(ServiceDeskTicket.updated_at.desc(), ServiceDeskTicket.id.desc())

    safe_per_page = max(1, min(100, per_page or 12))
    safe_page = max(1, page or 1)

    if sla and sla in VALID_SLA_FILTERS:
        # Fetch up to 2000 candidates, compute SLA, filter to bucket, then paginate
        candidates = q.limit(2000).all()
        filtered = []
        for ticket in candidates:
            state = compute_sla_state(ticket)
            if state.get("no_sla"):
                continue
            target = state["target_seconds"]
            elapsed = state["elapsed_seconds"]
            if sla == "on_track":
                if (
                    state.get("sla_met")
                    or not state["breached"]
                    and target > 0
                    and elapsed < SLA_WARNING_RATIO * target
                ):
                    filtered.append(ticket)
            elif sla == "warning":
                if not state["breached"] and state.get("at_risk"):
                    filtered.append(ticket)
            else:  # breached
                if state["breached"]:
                    filtered.append(ticket)
        total = len(filtered)
        start = (safe_page - 1) * safe_per_page
        items = filtered[start : start + safe_per_page]
    else:
        total = q.count()
        items = q.limit(safe_per_page).offset((safe_page - 1) * safe_per_page).all()

    has_next = safe_page * safe_per_page < total
    has_prev = safe_page > 1
    total_pages = max(1, (total + safe_per_page - 1) // safe_per_page)
    return {
        "items": items,
        "total": total,
        "per_page": safe_per_page,
        "page": safe_page,
        "has_next": has_next,
        "has_prev": has_prev,
        "total_pages": total_pages,
    }


def get_all_categories():
    """Return sorted list of distinct categories used across all tickets."""
    query = text(
        """
        SELECT DISTINCT LOWER(TRIM(cat)) AS cat
        FROM service_desk_tickets,
             LATERAL unnest(string_to_array(coalesce(category, ''), ',')) AS cat
        WHERE TRIM(cat) != ''
        ORDER BY cat
        """
    )
    with get_sql_engine().connect() as conn:
        rows = conn.execute(query).fetchall()
    return [r[0] for r in rows]


def get_ticket_by_id(ticket_id: int) -> ServiceDeskTicket | None:
    return db.session.get(ServiceDeskTicket, ticket_id)


def create_ticket(
    *,
    ticket_type: str,
    title: str,
    description: str,
    priority: str,
    requester_id: int,
    category: str | None = None,
    due_at=None,
    organization_id: str | None = None,
    is_customer_visible: bool | None = None,
) -> ServiceDeskTicket:
    ticket_type = ticket_type if ticket_type in VALID_TYPES else "incident"
    # Incidents do not have due dates
    if ticket_type == "incident":
        due_at = None
    priority = priority if priority in VALID_PRIORITIES else "medium"
    now = datetime.now(timezone.utc)

    if not organization_id:
        organization_id = get_internal_org_id()

    if is_customer_visible is None:
        org = db.session.get(Organization, organization_id)
        is_customer_visible = bool(org and org.org_type == "external")

    ticket = ServiceDeskTicket(
        type=ticket_type,
        title=title,
        description=description,
        priority=priority,
        requester_id=requester_id,
        category=category,
        due_at=due_at,
        timer_started_at=now,
        organization_id=organization_id,
        is_customer_visible=is_customer_visible,
    )
    db.session.add(ticket)
    db.session.commit()

    # queue responsive (operators are the staffed intake layer).
    from app_db.notifications import create_notifications_for_users

    operator_user_ids = {
        u.id for u in User.query.filter(User.role == "operator", User.is_active).all()
    }
    if operator_user_ids:
        create_notifications_for_users(
            operator_user_ids,
            notification_type="ticket_created_service_desk",
            title=f"New service desk ticket {ticket.display_number}: {ticket.title}",
            body=f"Created by user #{requester_id}",
            link_url=f"/service-desk/{ticket.id}",
            source_type="service_desk_ticket",
            source_id=ticket.id,
        )

    return ticket


def update_ticket(
    ticket_id: int,
    *,
    title: str,
    description: str,
    category: str | None = None,
    priority: str | None = None,
    due_at=None,
    ticket_type: str | None = None,
    organization_id: str | None = None,
    is_customer_visible: bool | None = None,
) -> ServiceDeskTicket | None:
    ticket = get_ticket_by_id(ticket_id)
    if not ticket:
        return None
    ticket.title = title
    ticket.description = description
    ticket.category = category
    if priority and priority in VALID_PRIORITIES:
        ticket.priority = priority
    if ticket_type and ticket_type in VALID_TYPES:
        ticket.type = ticket_type

    # Only requests have due dates
    if ticket.type == "request":
        ticket.due_at = due_at
    else:
        ticket.due_at = None

    if organization_id:
        ticket.organization_id = organization_id
        if is_customer_visible is None:
            org = db.session.get(Organization, organization_id)
            is_customer_visible = bool(org and org.org_type == "external")
    if is_customer_visible is not None:
        ticket.is_customer_visible = is_customer_visible

    db.session.commit()
    return ticket


def delete_ticket(ticket_id: int) -> bool:
    from sqlalchemy.orm import joinedload

    # Load the ticket with its related collections to ensure ORM cascade works correctly.
    # This avoids IntegrityError by letting SQLAlchemy handle the deletion order of loaded objects.
    ticket = ServiceDeskTicket.query.options(
        joinedload(ServiceDeskTicket.comments),
        joinedload(ServiceDeskTicket.attachments),
        joinedload(ServiceDeskTicket.pending_logs),
        joinedload(ServiceDeskTicket.activity_logs),
    ).get(ticket_id)

    if not ticket:
        return False

    db.session.delete(ticket)
    db.session.commit()
    return True


def add_comment(
    ticket_id: int,
    user_id: int,
    body: str,
    *,
    is_internal: bool = False,
) -> ServiceDeskComment | None:
    ticket = get_ticket_by_id(ticket_id)
    if not ticket:
        return None
    comment = ServiceDeskComment(
        ticket_id=ticket_id,
        user_id=user_id,
        body=body,
        is_internal=is_internal,
    )
    db.session.add(comment)
    db.session.commit()

    # Create notifications for involved users (exclude author)
    from app_db.notifications import create_notifications_for_users, get_ticket_involved_user_ids

    involved_users = get_ticket_involved_user_ids(ticket, for_internal_comment=is_internal)
    if involved_users:
        create_notifications_for_users(
            involved_users,
            notification_type="comment_service_desk",
            title=f"New comment on ticket SD-{ticket.id}: {ticket.title}",
            body=body[:200] if body else None,
            link_url=f"/service-desk/{ticket.id}",
            source_type="service_desk_ticket",
            source_id=ticket.id,
            exclude_user_id=user_id,
        )

    return comment


def list_comments(ticket_id: int) -> list[ServiceDeskComment]:
    return (
        ServiceDeskComment.query.filter_by(ticket_id=ticket_id)
        .order_by(ServiceDeskComment.created_at.desc())
        .all()
    )


def assign_ticket(
    ticket_id: int,
    assignee_id: int,
    *,
    performed_by_id: int | None = None,
) -> ServiceDeskTicket | None:
    ticket = get_ticket_by_id(ticket_id)
    if not ticket:
        return None
    old_assignee_id = ticket.assignee_id
    if old_assignee_id == assignee_id:
        return ticket
    db.session.add(
        ServiceDeskActivityLog(
            ticket_id=ticket_id,
            event_type="assignment",
            performed_by_id=performed_by_id,
            old_assignee_id=old_assignee_id,
            new_assignee_id=assignee_id,
        )
    )
    ticket.assignee_id = assignee_id
    db.session.commit()

    # Notify new assignee and requester
    from app_db.notifications import create_notification

    notify_users = {assignee_id}
    if ticket.requester_id:
        notify_users.add(ticket.requester_id)

    if assignee_id:
        create_notification(
            assignee_id,
            notification_type="assignment_ticket",
            title=f"You've been assigned: {ticket.title}",
            body=f"Ticket SD-{ticket.id}",
            link_url=f"/service-desk/{ticket.id}",
            source_type="service_desk_ticket",
            source_id=ticket.id,
        )

    # Notify requester of assignment change
    if ticket.requester_id and ticket.requester_id != assignee_id:
        create_notification(
            ticket.requester_id,
            notification_type="status_change_ticket",
            title=f"Ticket assigned: SD-{ticket.id}",
            body=ticket.title,
            link_url=f"/service-desk/{ticket.id}",
            source_type="service_desk_ticket",
            source_id=ticket.id,
        )

    # If the ticket has been taken by an operator, other operators should not
    # keep the "ticket created" notification unread (they were only notified
    # to ensure intake coverage before assignment).
    from app_db.notifications import mark_notifications_as_read_for_source

    assignee_user = db.session.get(User, assignee_id)

    if assignee_user and assignee_user.role == "operator":
        operator_user_ids = {
            u.id for u in User.query.filter(User.role == "operator", User.is_active).all()
        }
        other_operator_ids = operator_user_ids - {assignee_id}
        if other_operator_ids:
            mark_notifications_as_read_for_source(
                user_ids=other_operator_ids,
                notification_type="ticket_created_service_desk",
                source_type="service_desk_ticket",
                source_id=ticket_id,
            )

    return ticket


def _bank_active_seconds(ticket: ServiceDeskTicket, now: datetime) -> None:
    if ticket.timer_started_at:
        delta = max(0, int((now - ticket.timer_started_at).total_seconds()))
        ticket.accumulated_active_seconds = (ticket.accumulated_active_seconds or 0) + delta
        ticket.timer_started_at = None


def _bank_paused_seconds(ticket: ServiceDeskTicket, now: datetime) -> None:
    if ticket.timer_paused_at:
        delta = max(0, int((now - ticket.timer_paused_at).total_seconds()))
        ticket.accumulated_paused_seconds = (ticket.accumulated_paused_seconds or 0) + delta
        ticket.timer_paused_at = None


def get_pending_logs(ticket_id: int) -> list[ServiceDeskPendingLog]:
    return (
        ServiceDeskPendingLog.query.filter_by(ticket_id=ticket_id)
        .order_by(ServiceDeskPendingLog.paused_at.desc())
        .all()
    )


def list_ticket_activity(ticket_id: int) -> list[ServiceDeskActivityLog]:
    """Return assignment and status change events for a ticket, oldest first (for timeline)."""
    return (
        ServiceDeskActivityLog.query.filter_by(ticket_id=ticket_id)
        .order_by(ServiceDeskActivityLog.created_at.asc())
        .all()
    )


def compute_current_active_seconds(ticket: ServiceDeskTicket) -> int:
    """Total active seconds (accumulated + live delta if timer is running)."""
    base = ticket.accumulated_active_seconds or 0
    if ticket.status in ("resolved", "closed"):
        return base
    if ticket.timer_started_at and not ticket.timer_paused_at:
        now = datetime.now(timezone.utc)
        base += max(0, int((now - ticket.timer_started_at).total_seconds()))
    return base


def compute_current_paused_seconds(ticket: ServiceDeskTicket) -> int:
    """Total paused seconds (accumulated + live delta if currently paused)."""
    base = ticket.accumulated_paused_seconds or 0
    if ticket.status in ("resolved", "closed"):
        return base
    if ticket.timer_paused_at:
        now = datetime.now(timezone.utc)
        base += max(0, int((now - ticket.timer_paused_at).total_seconds()))
    return base


SLA_WARNING_RATIO = 0.9  # 90% of target = warning threshold for dashboard counts
# Service request: at-risk when remaining time <= 25% of (due_at - created_at)
SLA_REQUEST_AT_RISK_RATIO = 0.25


def get_sla_target_seconds(priority: str) -> int:
    """Return SLA target in seconds for the given priority."""
    return int(get_sla_target_hours(priority) * 3600)


def _compute_sla_state_incident(ticket: ServiceDeskTicket) -> dict[str, object]:
    """SLA state for incidents: priority-based target hours, elapsed active time."""
    elapsed = compute_current_active_seconds(ticket)
    target = get_sla_target_seconds(ticket.priority or "medium")
    remaining = target - elapsed
    breached = elapsed >= target
    at_risk = not breached and 0 <= remaining < 0.25 * target
    return {
        "sla_basis": "priority",
        "target_seconds": target,
        "elapsed_seconds": elapsed,
        "remaining_seconds": remaining,
        "at_risk": at_risk,
        "breached": breached,
        "escalated": ticket.escalated_at is not None,
        "no_sla": False,
        "sla_met": None,
    }


def _compute_sla_state_request(ticket: ServiceDeskTicket) -> dict[str, object]:
    """SLA state for service requests: due-date-based. Achievement = completed on or before due_at."""
    now = datetime.now(timezone.utc)
    due_at = ticket.due_at
    if due_at is None:
        return {
            "sla_basis": "due_date",
            "target_seconds": 0,
            "elapsed_seconds": 0,
            "remaining_seconds": 0,
            "overdue_seconds": 0,
            "at_risk": False,
            "breached": False,
            "escalated": ticket.escalated_at is not None,
            "no_sla": True,
            "sla_met": None,
        }
    # Normalize to UTC for comparison if naive
    if due_at.tzinfo is None:
        due_at = due_at.replace(tzinfo=timezone.utc)
    created = ticket.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    total_seconds = max(0, int((due_at - created).total_seconds()))

    if ticket.status in ("resolved", "closed"):
        completion = ticket.closed_at or ticket.resolved_at
        if completion and completion.tzinfo is None:
            completion = completion.replace(tzinfo=timezone.utc)
        sla_met = completion is not None and completion <= due_at
        breached = completion is not None and completion > due_at
        return {
            "sla_basis": "due_date",
            "target_seconds": total_seconds,
            "elapsed_seconds": total_seconds,
            "remaining_seconds": 0,
            "overdue_seconds": 0,
            "at_risk": False,
            "breached": breached,
            "escalated": ticket.escalated_at is not None,
            "no_sla": False,
            "sla_met": sla_met if completion else None,
        }

    # Open (open / in_progress / pending)
    elapsed = max(0, int((now - created).total_seconds()))
    remaining = max(0, int((due_at - now).total_seconds()))
    breached = now > due_at
    overdue_seconds = max(0, int((now - due_at).total_seconds())) if breached else 0
    at_risk = (
        not breached
        and total_seconds > 0
        and remaining <= SLA_REQUEST_AT_RISK_RATIO * total_seconds
    )
    return {
        "sla_basis": "due_date",
        "target_seconds": total_seconds,
        "elapsed_seconds": elapsed,
        "remaining_seconds": remaining,
        "overdue_seconds": overdue_seconds,
        "at_risk": at_risk,
        "breached": breached,
        "escalated": ticket.escalated_at is not None,
        "no_sla": False,
        "sla_met": None,
    }


def compute_sla_state(ticket: ServiceDeskTicket) -> dict[str, object]:
    """Return SLA state for a ticket: target_seconds, elapsed_seconds, remaining_seconds, at_risk, breached, escalated.
    Incidents use priority-based target hours and elapsed active time.
    Service requests use due_at: achievement = completed on or before due date; open tickets use time until due.
    """
    if ticket.type == "request":
        return _compute_sla_state_request(ticket)
    return _compute_sla_state_incident(ticket)


def mark_escalated_if_needed(ticket: ServiceDeskTicket, sla_state: dict[str, object]) -> None:
    """If ticket is at_risk or breached and not yet escalated, set escalated_at and commit."""
    if not sla_state.get("at_risk") and not sla_state.get("breached"):
        return
    if ticket.escalated_at is not None:
        return
    ticket.escalated_at = datetime.now(timezone.utc)
    db.session.commit()


# SLA counts align with home dashboard links: status=active (ACTIVE_STATUSES) + sla filter.
# Using ACTIVE_STATUSES so numbers match service_desk.index with status=active and sla=on_track|warning|breached.


def count_sla_on_track() -> int:
    """Count active tickets (status in ACTIVE_STATUSES) with elapsed under 90% of SLA target. Skips tickets with no_sla (e.g. request without due_at)."""
    tickets = ServiceDeskTicket.query.filter(ServiceDeskTicket.status.in_(ACTIVE_STATUSES)).all()
    count = 0
    for ticket in tickets:
        state = compute_sla_state(ticket)
        if state.get("no_sla") or state["breached"]:
            continue
        target = state["target_seconds"]
        elapsed = state["elapsed_seconds"]
        if target > 0 and elapsed < SLA_WARNING_RATIO * target:
            count += 1
    return count


def count_sla_warning() -> int:
    """Count active tickets (status in ACTIVE_STATUSES) at or above 90% of SLA target but not yet breached. Skips no_sla."""
    tickets = ServiceDeskTicket.query.filter(ServiceDeskTicket.status.in_(ACTIVE_STATUSES)).all()
    count = 0
    for ticket in tickets:
        state = compute_sla_state(ticket)
        if state.get("no_sla") or state["breached"]:
            continue
        if state.get("at_risk"):
            count += 1
    return count


def count_sla_breached() -> int:
    """Count active tickets (status in ACTIVE_STATUSES) over SLA (elapsed >= target or overdue for requests). Skips no_sla."""
    tickets = ServiceDeskTicket.query.filter(ServiceDeskTicket.status.in_(ACTIVE_STATUSES)).all()
    count = 0
    for ticket in tickets:
        state = compute_sla_state(ticket)
        if state.get("no_sla"):
            continue
        if state["breached"]:
            count += 1
    return count


def set_ticket_status(
    ticket_id: int,
    new_status: str,
    *,
    resolved_at=None,
    closed_at=None,
    pending_reason: str | None = None,
    performed_by_id: int | None = None,
) -> ServiceDeskTicket | None:
    ticket = get_ticket_by_id(ticket_id)
    if not ticket:
        return None
    if new_status not in VALID_STATUSES:
        return None
    now = datetime.now(timezone.utc)
    old_status = ticket.status

    db.session.add(
        ServiceDeskActivityLog(
            ticket_id=ticket_id,
            event_type="status_change",
            performed_by_id=performed_by_id,
            old_status=old_status,
            new_status=new_status,
            extra=((pending_reason or "").strip() or None) if new_status == "pending" else None,
        )
    )

    if new_status == "pending":
        _bank_active_seconds(ticket, now)
        ticket.timer_paused_at = now
        ticket.timer_started_at = None
        log_entry = ServiceDeskPendingLog(
            ticket_id=ticket_id,
            reason=(pending_reason or "").strip() or "No reason provided",
            paused_at=now,
        )
        db.session.add(log_entry)
    elif old_status == "pending" and new_status in ("open", "in_progress"):
        _bank_paused_seconds(ticket, now)
        ticket.timer_started_at = now
        ticket.timer_paused_at = None
        latest = (
            ServiceDeskPendingLog.query.filter_by(ticket_id=ticket_id)
            .order_by(ServiceDeskPendingLog.paused_at.desc())
            .first()
        )
        if latest and latest.resumed_at is None:
            latest.resumed_at = now
            latest.paused_duration_seconds = max(0, int((now - latest.paused_at).total_seconds()))
    elif old_status == "resolved" and new_status in ("open", "in_progress"):
        ticket.timer_started_at = now
        ticket.resolved_at = None
    elif new_status in ("resolved", "closed"):
        if ticket.timer_started_at:
            _bank_active_seconds(ticket, now)
        if ticket.timer_paused_at:
            _bank_paused_seconds(ticket, now)
        ticket.timer_started_at = None
        ticket.timer_paused_at = None
        latest = (
            ServiceDeskPendingLog.query.filter_by(ticket_id=ticket_id)
            .order_by(ServiceDeskPendingLog.paused_at.desc())
            .first()
        )
        if latest and latest.resumed_at is None:
            latest.resumed_at = now
            latest.paused_duration_seconds = max(0, int((now - latest.paused_at).total_seconds()))

    ticket.status = new_status
    if new_status == "resolved":
        ticket.resolved_at = resolved_at or now
    if new_status == "closed":
        ticket.closed_at = closed_at or now
    db.session.commit()

    # Notify requester and assignee of status change
    from app_db.notifications import create_notifications_for_users, get_ticket_involved_user_ids

    involved_users = get_ticket_involved_user_ids(ticket, for_internal_comment=False)
    if involved_users:
        create_notifications_for_users(
            involved_users,
            notification_type="status_change_ticket",
            title=f"Ticket status updated: SD-{ticket.id}",
            body=f"{old_status} → {new_status}",
            link_url=f"/service-desk/{ticket.id}",
            source_type="service_desk_ticket",
            source_id=ticket.id,
            exclude_user_id=performed_by_id,
        )

    return ticket


def list_attachments(ticket_id: int) -> list[ServiceDeskAttachment]:
    return (
        ServiceDeskAttachment.query.filter_by(ticket_id=ticket_id)
        .order_by(ServiceDeskAttachment.created_at.desc())
        .all()
    )


def add_attachments(
    ticket_id: int, files: list[dict[str, str | None]]
) -> list[ServiceDeskAttachment]:
    created = []
    for data in files:
        stored = data.get("stored_filename")
        if not stored:
            continue
        attachment = ServiceDeskAttachment(
            ticket_id=ticket_id,
            stored_filename=stored,
            original_filename=data.get("original_filename"),
        )
        db.session.add(attachment)
        created.append(attachment)
    if created:
        db.session.commit()
    return created


def add_comment_attachments(
    comment_id: int, files: list[dict[str, str | None]]
) -> list[ServiceDeskCommentAttachment]:
    created = []
    for data in files:
        stored = data.get("stored_filename")
        if not stored:
            continue
        attachment = ServiceDeskCommentAttachment(
            comment_id=comment_id,
            stored_filename=stored,
            original_filename=data.get("original_filename"),
        )
        db.session.add(attachment)
        created.append(attachment)
    if created:
        db.session.commit()
    return created


def list_comment_attachments(
    comment_id: int,
) -> list[ServiceDeskCommentAttachment]:
    return (
        ServiceDeskCommentAttachment.query.filter_by(comment_id=comment_id)
        .order_by(ServiceDeskCommentAttachment.created_at.desc())
        .all()
    )


def list_comment_attachments_for_ticket(
    ticket_id: int,
) -> list[ServiceDeskCommentAttachment]:
    """Return all comment attachments for comments on this ticket (for building view context)."""
    return (
        ServiceDeskCommentAttachment.query.join(ServiceDeskComment)
        .filter(ServiceDeskComment.ticket_id == ticket_id)
        .order_by(
            ServiceDeskCommentAttachment.comment_id, ServiceDeskCommentAttachment.created_at.desc()
        )
        .all()
    )


def get_comment_by_id(comment_id: int) -> ServiceDeskComment | None:
    return db.session.get(ServiceDeskComment, comment_id)


def delete_comment(comment_id: int, user_id: int) -> bool:
    """Delete a comment if the user is the author. Removes DB rows and physical files."""
    comment = get_comment_by_id(comment_id)
    if not comment or comment.user_id != user_id:
        return False
    stored_filenames = [a.stored_filename for a in comment.attachments]
    db.session.delete(comment)
    db.session.commit()
    dir_path = get_service_desk_attachments_dir()
    for name in stored_filenames:
        path = dir_path / name
        if path.exists():
            path.unlink(missing_ok=True)
    return True


def collect_attachment_filenames() -> list[str]:
    filenames = [
        fn
        for (fn,) in ServiceDeskTicket.query.with_entities(
            ServiceDeskTicket.attachment_filename
        ).all()
        if fn
    ]
    filenames.extend(
        fn
        for (fn,) in ServiceDeskAttachment.query.with_entities(
            ServiceDeskAttachment.stored_filename
        ).all()
        if fn
    )
    filenames.extend(
        fn
        for (fn,) in ServiceDeskCommentAttachment.query.with_entities(
            ServiceDeskCommentAttachment.stored_filename
        ).all()
        if fn
    )
    return filenames


def find_orphaned_attachments() -> dict[str, list[str]]:
    referenced = set(collect_attachment_filenames())
    attachments = get_service_desk_attachments_dir()
    orphaned = []
    existing = []
    for file_path in attachments.iterdir():
        if file_path.name.startswith("."):
            continue
        existing.append(file_path.name)
        if file_path.name not in referenced:
            orphaned.append(file_path.name)
    return {
        "referenced": sorted(referenced),
        "existing": sorted(existing),
        "orphaned": sorted(orphaned),
    }


def cleanup_orphaned_attachments(
    *, apply_changes: bool, delete_permanently: bool, min_age_minutes: int
) -> dict[str, list[str]]:
    referenced = set(collect_attachment_filenames())
    scan_dir = get_service_desk_attachments_dir()
    trash_dir = get_service_desk_trash_dir()
    now = time.time()
    min_age_seconds = max(0, min_age_minutes) * 60
    moved = []
    deleted = []
    skipped_recent = []
    orphaned = []

    for file_path in scan_dir.iterdir():
        if file_path.name.startswith("."):
            continue
        if file_path.name in referenced:
            continue
        age = now - file_path.stat().st_mtime
        if age < min_age_seconds:
            skipped_recent.append(file_path.name)
            continue
        orphaned.append(file_path.name)
        if not apply_changes:
            continue
        if delete_permanently:
            file_path.unlink(missing_ok=True)
            deleted.append(file_path.name)
        else:
            dest = trash_dir / file_path.name
            counter = 2
            while dest.exists():
                dest = trash_dir / f"{file_path.stem}_{counter}{file_path.suffix}"
                counter += 1
            shutil.move(str(file_path), str(dest))
            moved.append(file_path.name)

    return {
        "referenced": sorted(referenced),
        "orphaned": sorted(orphaned),
        "moved": sorted(moved),
        "deleted": sorted(deleted),
        "skipped_recent": sorted(skipped_recent),
        "apply_changes": apply_changes,
        "delete_permanently": delete_permanently,
        "min_age_minutes": min_age_minutes,
    }
