"""User notification system: in-app notifications for involvement in change requests and service desk tickets."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import text

from app_db.base import db
from app_db.engine import get_sql_engine
from app_db.models import User

# Notification type constants
NOTIFICATION_TYPES = {
    "comment_change_request",
    "comment_service_desk",
    "status_change_request",
    "status_change_ticket",
    "approval_request_stage1",
    "approval_request_stage2",
    "assignment_ticket",
    "rejection_change_request",
    "ticket_created_service_desk",
}

# Display labels for notification types
NOTIFICATION_TYPE_LABELS = {
    "comment_change_request": "New comment on change request",
    "comment_service_desk": "New comment on ticket",
    "status_change_request": "Change request status updated",
    "status_change_ticket": "Ticket status updated",
    "approval_request_stage1": "Change request needs your approval (Stage 1)",
    "approval_request_stage2": "Change request needs your approval (Stage 2)",
    "assignment_ticket": "You've been assigned to a ticket",
    "rejection_change_request": "Change request rejected",
    "ticket_created_service_desk": "New Service Desk ticket",
}

# Icon mappings for notification types
NOTIFICATION_ICONS = {
    "comment_change_request": "message-circle",
    "comment_service_desk": "message-circle",
    "status_change_request": "arrow-right",
    "status_change_ticket": "arrow-right",
    "approval_request_stage1": "clipboard-check",
    "approval_request_stage2": "clipboard-check",
    "assignment_ticket": "user-check",
    "rejection_change_request": "x-circle",
    "ticket_created_service_desk": "ticket",
}


def ensure_notifications_table():
    """Create the user_notifications table if it does not exist."""
    engine = get_sql_engine()
    with engine.begin() as conn:
        # Create table with CREATE TABLE IF NOT EXISTS (PostgreSQL compatible)
        conn.execute(
            text(
                """
            CREATE TABLE IF NOT EXISTS user_notifications (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
                notification_type VARCHAR(32) NOT NULL,
                title VARCHAR(200) NOT NULL,
                body TEXT,
                link_url VARCHAR(500),
                source_type VARCHAR(20) NOT NULL,
                source_id INTEGER NOT NULL,
                is_read BOOLEAN NOT NULL DEFAULT false,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
            )
        )

        # Create indexes (safe to do multiple times)
        conn.execute(
            text(
                """
            CREATE INDEX IF NOT EXISTS ix_user_notifications_user_created
            ON user_notifications (user_id, created_at DESC)
            """
            )
        )
        conn.execute(
            text(
                """
            CREATE INDEX IF NOT EXISTS ix_user_notifications_user_read
            ON user_notifications (user_id, is_read)
            """
            )
        )


def create_notification(
    user_id: int,
    notification_type: str,
    title: str,
    body: str | None = None,
    link_url: str | None = None,
    source_type: str | None = None,
    source_id: int | None = None,
) -> bool:
    """
    Create a single notification for a user.

    Returns True if successful, False otherwise.
    """
    if notification_type not in NOTIFICATION_TYPES:
        return False

    # Verify user exists (use Session.get to avoid SQLAlchemy Query.get legacy warnings)
    user = db.session.get(User, user_id)
    if not user or not user.is_active:
        return False

    engine = get_sql_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
            INSERT INTO user_notifications
            (user_id, notification_type, title, body, link_url, source_type, source_id, is_read, created_at)
            VALUES (:user_id, :notif_type, :title, :body, :link_url, :source_type, :source_id, false, :created_at)
            """
            ),
            {
                "user_id": user_id,
                "notif_type": notification_type,
                "title": title,
                "body": body,
                "link_url": link_url,
                "source_type": source_type,
                "source_id": source_id,
                "created_at": datetime.now(timezone.utc),
            },
        )
    return True


def create_notifications_for_users(
    user_ids: set[int] | list[int],
    notification_type: str,
    title: str,
    body: str | None = None,
    link_url: str | None = None,
    source_type: str | None = None,
    source_id: int | None = None,
    exclude_user_id: int | None = None,
) -> int:
    """
    Create notifications for multiple users at once.

    Returns count of notifications created.
    """
    if notification_type not in NOTIFICATION_TYPES:
        return 0

    # Filter active users and exclude the specified user
    user_list = set(user_ids)
    if exclude_user_id:
        user_list.discard(exclude_user_id)

    if not user_list:
        return 0

    # Verify all users are active
    active_users = {u.id for u in User.query.filter(User.id.in_(user_list), User.is_active).all()}
    active_users = user_list & active_users

    if not active_users:
        return 0

    created_at = datetime.now(timezone.utc)

    engine = get_sql_engine()
    with engine.begin() as conn:
        for user_id in active_users:
            conn.execute(
                text(
                    """
                INSERT INTO user_notifications
                (user_id, notification_type, title, body, link_url, source_type, source_id, is_read, created_at)
                VALUES (:user_id, :notif_type, :title, :body, :link_url, :source_type, :source_id, false, :created_at)
                """
                ),
                {
                    "user_id": user_id,
                    "notif_type": notification_type,
                    "title": title,
                    "body": body,
                    "link_url": link_url,
                    "source_type": source_type,
                    "source_id": source_id,
                    "created_at": created_at,
                },
            )

    return len(active_users)


def list_notifications(
    user_id: int,
    limit: int = 10,
    offset: int = 0,
    unread_only: bool = False,
) -> list[dict]:
    """
    List notifications for a user, newest first.

    Returns list of dicts with notification data.
    """
    where_clause = " WHERE user_id = :user_id"
    if unread_only:
        where_clause += " AND is_read = false"

    query = f"""
        SELECT id, user_id, notification_type, title, body, link_url, source_type, source_id, is_read, created_at
        FROM user_notifications
        {where_clause}
        ORDER BY created_at DESC LIMIT :limit OFFSET :offset
    """

    engine = get_sql_engine()
    with engine.connect() as conn:
        result = conn.execute(
            text(query),
            {
                "user_id": user_id,
                "limit": limit,
                "offset": offset,
            },
        ).fetchall()

    notifications = []
    for row in result:
        notifications.append(
            {
                "id": row[0],
                "user_id": row[1],
                "notification_type": row[2],
                "title": row[3],
                "body": row[4],
                "link_url": row[5],
                "source_type": row[6],
                "source_id": row[7],
                "is_read": bool(row[8]),
                "created_at": row[9].isoformat() if hasattr(row[9], "isoformat") else str(row[9]),
            }
        )

    return notifications


def get_notification(notification_id: int, user_id: int) -> dict | None:
    """Get a single notification by id for the given user. Returns None if not found."""
    engine = get_sql_engine()
    with engine.connect() as conn:
        row = conn.execute(
            text(
                """
            SELECT id, user_id, notification_type, title, body, link_url, source_type, source_id, is_read, created_at
            FROM user_notifications WHERE id = :id AND user_id = :user_id
            """
            ),
            {"id": notification_id, "user_id": user_id},
        ).fetchone()
    if not row:
        return None
    return {
        "id": row[0],
        "user_id": row[1],
        "notification_type": row[2],
        "title": row[3],
        "body": row[4],
        "link_url": row[5],
        "source_type": row[6],
        "source_id": row[7],
        "is_read": bool(row[8]),
        "created_at": row[9].isoformat() if hasattr(row[9], "isoformat") else str(row[9]),
    }


def mark_as_read(notification_id: int, user_id: int) -> bool:
    """Mark a single notification as read. Returns True if successful."""
    engine = get_sql_engine()
    with engine.begin() as conn:
        result = conn.execute(
            text(
                "UPDATE user_notifications SET is_read = true WHERE id = :id AND user_id = :user_id"
            ),
            {"id": notification_id, "user_id": user_id},
        )
    return result.rowcount > 0


def mark_all_as_read(user_id: int) -> int:
    """Mark all notifications for a user as read. Returns count updated."""
    engine = get_sql_engine()
    with engine.begin() as conn:
        result = conn.execute(
            text(
                "UPDATE user_notifications SET is_read = true WHERE user_id = :user_id AND is_read = false"
            ),
            {"user_id": user_id},
        )
    return result.rowcount


def mark_notifications_as_read_for_source(
    *,
    user_ids: set[int] | list[int],
    notification_type: str,
    source_type: str,
    source_id: int,
) -> int:
    """
    Bulk mark notifications as read for specific (type + source) across many users.

    Note: we update row-by-row for portability with SQLAlchemy's simple `text()` binding.
    """
    if not user_ids:
        return 0

    engine = get_sql_engine()
    total = 0
    with engine.begin() as conn:
        for uid in set(user_ids):
            result = conn.execute(
                text(
                    """
                    UPDATE user_notifications
                    SET is_read = true
                    WHERE user_id = :user_id
                      AND notification_type = :notification_type
                      AND source_type = :source_type
                      AND source_id = :source_id
                      AND is_read = false
                    """
                ),
                {
                    "user_id": uid,
                    "notification_type": notification_type,
                    "source_type": source_type,
                    "source_id": source_id,
                },
            )
            total += int(result.rowcount or 0)
    return total


def count_unread(user_id: int) -> int:
    """Count unread notifications for a user."""
    engine = get_sql_engine()
    with engine.connect() as conn:
        result = conn.execute(
            text(
                "SELECT COUNT(*) FROM user_notifications WHERE user_id = :user_id AND is_read = false"
            ),
            {"user_id": user_id},
        ).fetchone()
    return result[0] if result else 0


def get_change_request_involved_user_ids(cr, for_internal_comment: bool = False) -> set[int]:
    """
    Get set of user IDs involved in a change request.

    If for_internal_comment=True, only staff members are included.
    Returns set of user IDs (excluding None values).
    """
    involved = set()

    if cr.created_by:
        involved.add(cr.created_by)
    if cr.approved_by_1:
        involved.add(cr.approved_by_1)
    if cr.approved_by_2:
        involved.add(cr.approved_by_2)
    if cr.rejected_by:
        involved.add(cr.rejected_by)

    # Remove None values
    involved.discard(None)

    return involved


def get_ticket_involved_user_ids(ticket, for_internal_comment: bool = False) -> set[int]:
    """
    Get set of user IDs involved in a service desk ticket.

    If for_internal_comment=True, only assignee is included.
    Returns set of user IDs (excluding None values).
    """
    involved = set()

    if for_internal_comment:
        # Internal comments visible only to assignee
        if ticket.assignee_id:
            involved.add(ticket.assignee_id)
    else:
        # Public comments visible to requester and assignee
        if ticket.requester_id:
            involved.add(ticket.requester_id)
        if ticket.assignee_id:
            involved.add(ticket.assignee_id)

    involved.discard(None)

    return involved


def get_approver_user_ids(stage: int) -> set[int]:
    """
    Get user IDs of all users with approval role for the given stage.

    Stage 1: change_approver_1, admin
    Stage 2: change_approver_2, admin
    """
    if stage == 1:
        role_filter = ("change_approver_1", "admin")
    elif stage == 2:
        role_filter = ("change_approver_2", "admin")
    else:
        return set()

    users = User.query.filter(User.role.in_(role_filter), User.is_active).all()
    return {u.id for u in users if u.id}
