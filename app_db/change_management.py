import re
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import or_, text

from app_db.base import db
from app_db.engine import get_sql_engine
from app_db.models import ChangeRequest, ChangeRequestActivity, Organization
from app_db.organizations import get_internal_org_id


def get_project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def get_change_management_attachments_dir() -> Path:
    target = get_project_root() / "uploads" / "change_management"
    target.mkdir(parents=True, exist_ok=True)
    return target


def get_change_management_trash_dir() -> Path:
    target = get_project_root() / "uploads" / "change_management" / ".trash"
    target.mkdir(parents=True, exist_ok=True)
    return target


def _list_files(dir_path: Path) -> list[Path]:
    if not dir_path.exists():
        return []
    return [p for p in dir_path.iterdir() if p.is_file()]


def collect_referenced_filenames() -> set[str]:
    refs = set()
    rows = ChangeRequest.query.with_entities(ChangeRequest.attachment_filename).all()
    for (fn,) in rows:
        if fn:
            refs.add(fn)
    # New: multiple attachments
    from app_db.models import ChangeRequestAttachment, ChangeRequestCommentAttachment

    rows_multi = ChangeRequestAttachment.query.with_entities(
        ChangeRequestAttachment.stored_filename
    ).all()
    for (fn,) in rows_multi:
        if fn:
            refs.add(fn)
    # Comment attachments
    rows_comment_att = ChangeRequestCommentAttachment.query.with_entities(
        ChangeRequestCommentAttachment.stored_filename
    ).all()
    for (fn,) in rows_comment_att:
        if fn:
            refs.add(fn)
    return refs


def find_orphaned_files() -> dict[str, list[str]]:
    referenced = collect_referenced_filenames()
    scan_dir = get_change_management_attachments_dir()
    orphaned = []
    existing = []
    for file_path in _list_files(scan_dir):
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


def cleanup_orphaned_files(
    *,
    apply_changes: bool,
    delete_permanently: bool,
    min_age_minutes: int,
) -> dict[str, object]:
    referenced = collect_referenced_filenames()
    scan_dir = get_change_management_attachments_dir()
    trash_dir = get_change_management_trash_dir()
    now = time.time()
    min_age_seconds = max(0, min_age_minutes) * 60

    moved = []
    deleted = []
    skipped_recent = []
    orphaned = []

    for file_path in _list_files(scan_dir):
        if file_path.name.startswith("."):
            continue
        if file_path.name in referenced:
            continue

        age_seconds = now - file_path.stat().st_mtime
        if age_seconds < min_age_seconds:
            skipped_recent.append(file_path.name)
            continue

        orphaned.append(file_path.name)

        if not apply_changes:
            continue

        if delete_permanently:
            file_path.unlink(missing_ok=True)
            deleted.append(file_path.name)
        else:
            destination = trash_dir / file_path.name
            counter = 2
            while destination.exists():
                destination = trash_dir / f"{file_path.stem}_{counter}{file_path.suffix}"
                counter += 1
            shutil.move(str(file_path), str(destination))
            moved.append(file_path.name)

    return {
        "apply_changes": apply_changes,
        "delete_permanently": delete_permanently,
        "min_age_minutes": min_age_minutes,
        "referenced_count": len(referenced),
        "orphaned_count": len(orphaned),
        "orphaned": sorted(orphaned),
        "moved": sorted(moved),
        "deleted": sorted(deleted),
        "skipped_recent": sorted(skipped_recent),
    }


def _parse_cursor_datetime(raw: str | None) -> datetime | None:
    """Parse ISO datetime string for cursor. Returns None if invalid."""
    if not raw or not raw.strip():
        return None
    try:
        return datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def list_change_requests(
    search: str | None = None,
    severity: str | None = None,
    status: str | None = None,
    created_by: int | None = None,
    *,
    viewer_user=None,
    per_page: int = 24,
    after_id: int | None = None,
    after_updated_at: str | None = None,
    before_id: int | None = None,
    before_updated_at: str | None = None,
):
    q = ChangeRequest.query
    if search:
        search_clean = search.strip()
        # Match #CR-006, CR-006, cr006, etc. (case-insensitive)
        id_match = re.match(r"^#?cr-?(\d+)$", search_clean, re.IGNORECASE)
        if id_match:
            cr_id = int(id_match.group(1))
            q = q.filter(ChangeRequest.id == cr_id)
        else:
            term = f"%{search_clean.lower()}%"
            q = q.filter(
                or_(
                    db.func.lower(ChangeRequest.title).like(term),
                    db.func.lower(ChangeRequest.background).like(term),
                    db.func.lower(ChangeRequest.current_state).like(term),
                    db.func.lower(ChangeRequest.planned_changes).like(term),
                )
            )
    if severity and severity.strip():
        q = q.filter(ChangeRequest.severity == severity.strip().lower())
    if status and status.strip():
        q = q.filter(ChangeRequest.status == status.strip().lower())
    if created_by is not None:
        q = q.filter(ChangeRequest.created_by == created_by)

    # Visibility boundary:
    # - Staff sees everything (internal org or NULL org).
    # - External customers can only see records in their org that are marked visible.
    org_id = getattr(viewer_user, "organization_id", None) if viewer_user else None
    if org_id:
        org = Organization.query.get(org_id)
        if org and org.org_type == "external":
            q = q.filter(
                ChangeRequest.organization_id == org_id,
                ChangeRequest.is_customer_visible.is_(True),
            )

    safe_per_page = max(1, min(100, int(per_page or 24)))
    base_q = q

    # Cursor-based pagination: next page (older items)
    if after_id is not None and after_updated_at:
        after_dt = _parse_cursor_datetime(after_updated_at)
        if after_dt is not None:
            # (updated_at, id) < (after_updated_at, after_id) for DESC order
            q = q.filter(
                db.or_(
                    ChangeRequest.updated_at < after_dt,
                    db.and_(
                        ChangeRequest.updated_at == after_dt,
                        ChangeRequest.id < after_id,
                    ),
                )
            )
            items = (
                q.order_by(ChangeRequest.updated_at.desc(), ChangeRequest.id.desc())
                .limit(safe_per_page + 1)
                .all()
            )
            has_next = len(items) > safe_per_page
            items = items[:safe_per_page]
            has_prev = True  # We came from a previous page
            if items:
                next_cursor = (items[-1].updated_at.isoformat(), items[-1].id)
                prev_cursor = (items[0].updated_at.isoformat(), items[0].id)
            else:
                next_cursor = prev_cursor = None
        else:
            items = []
            has_next = has_prev = False
            next_cursor = prev_cursor = None
    # Previous page (newer items)
    elif before_id is not None and before_updated_at:
        before_dt = _parse_cursor_datetime(before_updated_at)
        if before_dt is not None:
            # (updated_at, id) > (before_updated_at, before_id) for ASC order, then reverse
            q = q.filter(
                db.or_(
                    ChangeRequest.updated_at > before_dt,
                    db.and_(
                        ChangeRequest.updated_at == before_dt,
                        ChangeRequest.id > before_id,
                    ),
                )
            )
            items = (
                q.order_by(ChangeRequest.updated_at.asc(), ChangeRequest.id.asc())
                .limit(safe_per_page + 1)
                .all()
            )
            has_prev = len(items) > safe_per_page
            items = items[:safe_per_page]
            items = list(reversed(items))  # Display in DESC order
            has_next = True
            if items:
                next_cursor = (items[-1].updated_at.isoformat(), items[-1].id)
                prev_cursor = (items[0].updated_at.isoformat(), items[0].id)
            else:
                next_cursor = prev_cursor = None
        else:
            items = []
            has_next = has_prev = False
            next_cursor = prev_cursor = None
    # First page
    else:
        items = (
            q.order_by(ChangeRequest.updated_at.desc(), ChangeRequest.id.desc())
            .limit(safe_per_page + 1)
            .all()
        )
        has_next = len(items) > safe_per_page
        items = items[:safe_per_page]
        has_prev = False
        if items:
            next_cursor = (items[-1].updated_at.isoformat(), items[-1].id)
            prev_cursor = (items[0].updated_at.isoformat(), items[0].id)
        else:
            next_cursor = prev_cursor = None

    total = base_q.count()

    return {
        "items": items,
        "total": total,
        "per_page": safe_per_page,
        "has_next": has_next,
        "has_prev": has_prev,
        "next_cursor": next_cursor,
        "prev_cursor": prev_cursor,
    }


def get_change_request_by_id(request_id: int):
    return ChangeRequest.query.get(request_id)


def create_change_request(
    *,
    title: str,
    created_by: int,
    background: str | None = None,
    current_state: str | None = None,
    planned_changes: str | None = None,
    rollback_plan: str | None = None,
    execute_at=None,
    severity: str = "medium",
    attachment_filename: str | None = None,
    organization_id: str | None = None,
    is_customer_visible: bool | None = None,
) -> ChangeRequest:
    if not organization_id:
        organization_id = get_internal_org_id()

    if is_customer_visible is None:
        org = Organization.query.get(organization_id)
        is_customer_visible = bool(org and org.org_type == "external")

    cr = ChangeRequest(
        title=title,
        background=background,
        current_state=current_state,
        planned_changes=planned_changes,
        rollback_plan=rollback_plan,
        execute_at=execute_at,
        severity=severity,
        attachment_filename=attachment_filename,
        organization_id=organization_id,
        is_customer_visible=is_customer_visible,
        status="open",
        created_by=created_by,
    )
    from app_db.base import db

    db.session.add(cr)
    db.session.flush()
    log_change_request_activity(
        cr_id=cr.id,
        event_type="creation",
        performed_by_id=created_by,
        new_status="open",
    )
    db.session.commit()

    # Notify stage 1 approvers (exclude creator if they are also an approver)
    from app_db.notifications import create_notifications_for_users, get_approver_user_ids

    approver_ids = get_approver_user_ids(stage=1)
    if approver_ids:
        create_notifications_for_users(
            approver_ids,
            notification_type="approval_request_stage1",
            title=f"New change request: {cr.display_id}",
            body=cr.title,
            link_url=f"/change-management/{cr.id}",
            source_type="change_request",
            source_id=cr.id,
            exclude_user_id=created_by,
        )

    return cr


def update_change_request(
    request_id: int,
    *,
    title: str,
    background: str | None = None,
    current_state: str | None = None,
    planned_changes: str | None = None,
    rollback_plan: str | None = None,
    execute_at=None,
    severity: str = "medium",
    attachment_filename: str | None = None,
    organization_id: str | None = None,
    is_customer_visible: bool | None = None,
    performed_by_id: int | None = None,
) -> ChangeRequest | None:
    cr = get_change_request_by_id(request_id)
    if not cr:
        return None
    cr.title = title
    cr.background = background
    cr.current_state = current_state
    cr.planned_changes = planned_changes
    cr.rollback_plan = rollback_plan
    cr.execute_at = execute_at
    cr.severity = severity
    if attachment_filename is not None:
        cr.attachment_filename = attachment_filename

    if organization_id:
        cr.organization_id = organization_id
        if is_customer_visible is None:
            org = Organization.query.get(organization_id)
            is_customer_visible = bool(org and org.org_type == "external")
    if is_customer_visible is not None:
        cr.is_customer_visible = is_customer_visible

    log_change_request_activity(
        cr_id=request_id,
        event_type="edit",
        performed_by_id=performed_by_id,
    )
    from app_db.base import db

    db.session.commit()
    return cr


def delete_change_request(request_id: int) -> bool:
    cr = get_change_request_by_id(request_id)
    if not cr:
        return False
    from app_db.base import db

    db.session.delete(cr)
    db.session.commit()
    return True


def delete_change_request_attachment(attachment_id: int) -> bool:
    """Delete a specific attachment record."""
    from app_db.models import ChangeRequestAttachment

    att = ChangeRequestAttachment.query.get(attachment_id)
    if not att:
        return False
    db.session.delete(att)
    db.session.commit()
    return True


def ensure_change_request_completion_notes_column():
    """Add completion_notes column to change_requests if it does not exist."""
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                """
                ALTER TABLE IF EXISTS change_requests
                ADD COLUMN IF NOT EXISTS completion_notes TEXT
                """
            )
        )


def ensure_change_request_status_migration():
    """Migrate legacy status values to new ones."""
    with get_sql_engine().begin() as conn:
        # Update change_requests table
        conn.execute(
            text(
                "UPDATE change_requests SET status = 'approved_first_approval' WHERE status = 'approved_approval1'"
            )
        )
        conn.execute(
            text(
                "UPDATE change_requests SET status = 'approved_second_approval' WHERE status = 'ready'"
            )
        )
        conn.execute(text("UPDATE change_requests SET status = 'open' WHERE status = 'draft'"))
        conn.execute(
            text("UPDATE change_requests SET status = 'resolved' WHERE status = 'complete'")
        )
        # Update change_request_activity table
        conn.execute(
            text(
                "UPDATE change_request_activity SET old_status = 'approved_first_approval' WHERE old_status = 'approved_approval1'"
            )
        )
        conn.execute(
            text(
                "UPDATE change_request_activity SET old_status = 'approved_second_approval' WHERE old_status = 'ready'"
            )
        )
        conn.execute(
            text(
                "UPDATE change_request_activity SET new_status = 'approved_first_approval' WHERE new_status = 'approved_approval1'"
            )
        )
        conn.execute(
            text(
                "UPDATE change_request_activity SET new_status = 'approved_second_approval' WHERE new_status = 'ready'"
            )
        )
        conn.execute(
            text(
                "UPDATE change_request_activity SET old_status = 'open' WHERE old_status = 'draft'"
            )
        )
        conn.execute(
            text(
                "UPDATE change_request_activity SET new_status = 'open' WHERE new_status = 'draft'"
            )
        )
        conn.execute(
            text(
                "UPDATE change_request_activity SET old_status = 'resolved' WHERE old_status = 'complete'"
            )
        )
        conn.execute(
            text(
                "UPDATE change_request_activity SET new_status = 'resolved' WHERE new_status = 'complete'"
            )
        )


def ensure_change_request_pagination_index():
    """Create composite index on (updated_at, id) for efficient cursor pagination."""
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS ix_change_requests_updated_at_id
                ON change_requests (updated_at, id)
                """
            )
        )


def ensure_change_request_rejection_columns():
    """Add rejection columns to change_requests if they do not exist."""
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                """
                ALTER TABLE IF EXISTS change_requests
                ADD COLUMN IF NOT EXISTS rejection_reason TEXT
                """
            )
        )
        conn.execute(
            text(
                """
                ALTER TABLE IF EXISTS change_requests
                ADD COLUMN IF NOT EXISTS rejected_by INTEGER REFERENCES "user"(id)
                """
            )
        )
        conn.execute(
            text(
                """
                ALTER TABLE IF EXISTS change_requests
                ADD COLUMN IF NOT EXISTS rejected_at TIMESTAMP WITH TIME ZONE
                """
            )
        )


def ensure_change_request_activity_table():
    """Create change_request_activity table if it does not exist."""
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS change_request_activity (
                    id SERIAL PRIMARY KEY,
                    change_request_id INTEGER NOT NULL REFERENCES change_requests(id) ON DELETE CASCADE,
                    event_type VARCHAR(32) NOT NULL,
                    performed_by_id INTEGER REFERENCES "user"(id),
                    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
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
                CREATE INDEX IF NOT EXISTS ix_change_request_activity_cr_id_created_at
                ON change_request_activity (change_request_id, created_at)
                """
            )
        )


def ensure_change_request_attachments_table():
    """Create change_request_attachments table if it does not exist."""
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS change_request_attachments (
                    id SERIAL PRIMARY KEY,
                    change_request_id INTEGER NOT NULL REFERENCES change_requests(id) ON DELETE CASCADE,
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
                CREATE INDEX IF NOT EXISTS ix_change_request_attachments_cr_id
                ON change_request_attachments (change_request_id)
                """
            )
        )


def ensure_change_request_comments_tables():
    """Create change_request_comments and change_request_comment_attachments tables if they do not exist."""
    conn = get_sql_engine().connect()
    try:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS change_request_comments (
                    id SERIAL PRIMARY KEY,
                    change_request_id INTEGER NOT NULL REFERENCES change_requests(id) ON DELETE CASCADE,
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
                CREATE INDEX IF NOT EXISTS ix_change_request_comments_cr_id_created_at
                ON change_request_comments (change_request_id, created_at)
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS change_request_comment_attachments (
                    id SERIAL PRIMARY KEY,
                    comment_id INTEGER NOT NULL REFERENCES change_request_comments(id) ON DELETE CASCADE,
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
                CREATE INDEX IF NOT EXISTS ix_change_request_comment_attachments_comment_id
                ON change_request_comment_attachments (comment_id)
                """
            )
        )
        conn.commit()
    finally:
        conn.close()


def add_change_request_attachments(cr_id: int, attachments: list[dict[str, str]]):
    """Add multiple attachments to a change request."""
    from app_db.models import ChangeRequestAttachment

    for att_data in attachments:
        att = ChangeRequestAttachment(
            change_request_id=cr_id,
            stored_filename=att_data["stored_filename"],
            original_filename=att_data.get("original_filename"),
        )
        db.session.add(att)
    db.session.commit()


def log_change_request_activity(
    cr_id: int,
    event_type: str,
    performed_by_id: int | None = None,
    old_status: str | None = None,
    new_status: str | None = None,
    extra: str | None = None,
) -> None:
    """Log an event for a change request lifecycle."""
    activity = ChangeRequestActivity(
        change_request_id=cr_id,
        event_type=event_type,
        performed_by_id=performed_by_id,
        old_status=old_status,
        new_status=new_status,
        extra=extra,
    )
    db.session.add(activity)
    # Note: caller is responsible for committing the session or letting it commit later


def list_change_request_activity(request_id: int) -> list[ChangeRequestActivity]:
    """Return activity logs for a change request, oldest first."""
    return (
        ChangeRequestActivity.query.filter_by(change_request_id=request_id)
        .order_by(ChangeRequestActivity.created_at.asc())
        .all()
    )


def _clear_approval_notifications(request_id: int, *, stage: int) -> None:
    """Mark stale approval notifications as read for a change request stage."""
    from app_db.notifications import (
        get_approver_user_ids,
        mark_notifications_as_read_for_source,
    )

    approver_ids = get_approver_user_ids(stage=stage)
    if not approver_ids:
        return

    mark_notifications_as_read_for_source(
        user_ids=approver_ids,
        notification_type=f"approval_request_stage{stage}",
        source_type="change_request",
        source_id=request_id,
    )


def approve1(request_id: int, user_id: int) -> ChangeRequest | None:
    cr = get_change_request_by_id(request_id)
    if not cr or cr.status != "open":
        return None
    old_status = cr.status
    cr.status = "approved_first_approval"
    cr.approved_by_1 = user_id
    cr.rejection_reason = None
    cr.rejected_by = None
    cr.rejected_at = None

    log_change_request_activity(
        cr_id=request_id,
        event_type="approval1",
        performed_by_id=user_id,
        old_status=old_status,
        new_status=cr.status,
    )
    from app_db.base import db

    db.session.commit()

    # Stage 1 is done, so clear stale stage 1 approval notifications before
    # sending the stage 2 queue.
    _clear_approval_notifications(request_id, stage=1)

    # Notify stage 2 approvers (exclude the approver who just approved at stage 1).
    from app_db.notifications import (
        create_notification,
        create_notifications_for_users,
        get_approver_user_ids,
    )

    approver_ids = get_approver_user_ids(stage=2)
    if approver_ids:
        create_notifications_for_users(
            approver_ids,
            notification_type="approval_request_stage2",
            title=f"Change request approved (Stage 1): {cr.display_id}",
            body=cr.title,
            link_url=f"/change-management/{cr.id}",
            source_type="change_request",
            source_id=cr.id,
            exclude_user_id=user_id,
        )

    # Notify creator that their change request passed stage 1 (exclude if they were the approver)
    if cr.created_by and cr.created_by != user_id:
        create_notification(
            cr.created_by,
            notification_type="status_change_request",
            title=f"Change request approved (Stage 1): {cr.display_id}",
            body=cr.title,
            link_url=f"/change-management/{cr.id}",
            source_type="change_request",
            source_id=cr.id,
        )

    return cr


def approve2(request_id: int, user_id: int) -> ChangeRequest | None:
    cr = get_change_request_by_id(request_id)
    if not cr or cr.status != "approved_first_approval":
        return None
    old_status = cr.status
    cr.status = "approved_second_approval"
    cr.approved_by_2 = user_id
    cr.rejection_reason = None
    cr.rejected_by = None
    cr.rejected_at = None

    log_change_request_activity(
        cr_id=request_id,
        event_type="approval2",
        performed_by_id=user_id,
        old_status=old_status,
        new_status=cr.status,
    )
    from app_db.base import db

    db.session.commit()

    # Stage 2 is done, so clear stale stage 2 approval notifications.
    _clear_approval_notifications(request_id, stage=2)

    # Notify requester
    from app_db.notifications import create_notification

    create_notification(
        cr.created_by,
        notification_type="status_change_request",
        title=f"Change request fully approved: {cr.display_id}",
        body=cr.title,
        link_url=f"/change-management/{cr.id}",
        source_type="change_request",
        source_id=cr.id,
    )

    return cr


def reject1(request_id: int, user_id: int, reason: str) -> ChangeRequest | None:
    """Reject at open (Approval1). Status stays open; store reason for feedback."""
    cr = get_change_request_by_id(request_id)
    if not cr or cr.status != "open":
        return None
    cr.rejection_reason = reason
    cr.rejected_by = user_id
    cr.rejected_at = datetime.now(timezone.utc)

    log_change_request_activity(
        cr_id=request_id,
        event_type="rejection",
        performed_by_id=user_id,
        old_status=cr.status,
        new_status=cr.status,
        extra=reason,
    )
    from app_db.base import db

    db.session.commit()

    # Notify requester
    from app_db.notifications import create_notification

    create_notification(
        cr.created_by,
        notification_type="rejection_change_request",
        title=f"Change request rejected: {cr.display_id}",
        body=reason[:200] if reason else None,
        link_url=f"/change-management/{cr.id}",
        source_type="change_request",
        source_id=cr.id,
    )

    return cr


def reject2(request_id: int, user_id: int, reason: str) -> ChangeRequest | None:
    """Reject at approved_first_approval (Approval2). Revert to open, clear approvers."""
    cr = get_change_request_by_id(request_id)
    if not cr or cr.status != "approved_first_approval":
        return None
    old_status = cr.status
    cr.status = "open"
    cr.approved_by_1 = None
    cr.approved_by_2 = None
    cr.rejection_reason = reason
    cr.rejected_by = user_id
    cr.rejected_at = datetime.now(timezone.utc)

    log_change_request_activity(
        cr_id=request_id,
        event_type="rejection",
        performed_by_id=user_id,
        old_status=old_status,
        new_status=cr.status,
        extra=reason,
    )
    from app_db.base import db

    db.session.commit()

    # Notify requester
    from app_db.notifications import create_notification

    create_notification(
        cr.created_by,
        notification_type="rejection_change_request",
        title=f"Change request rejected at Stage 2: {cr.display_id}",
        body=reason[:200] if reason else None,
        link_url=f"/change-management/{cr.id}",
        source_type="change_request",
        source_id=cr.id,
    )

    return cr


VALID_STATUSES = (
    "open",
    "approved_first_approval",
    "approved_second_approval",
    "resolved",
    "closed",
)

STATUS_DISPLAY_LABELS = {
    "open": "Open",
    "approved_first_approval": "Approved - First Approval",
    "approved_second_approval": "Approved - Second Approval",
    "resolved": "Resolved",
    "closed": "Closed",
}


def mark_change_request_complete(
    request_id: int,
    user_id: int,
    completion_notes: str | None = None,
) -> ChangeRequest | None:
    """Mark a change request as resolved. Caller must verify: status is approved_second_approval and user is creator/admin/approval1/approval2."""
    cr = get_change_request_by_id(request_id)
    if not cr or cr.status != "approved_second_approval":
        return None
    old_status = cr.status
    cr.status = "resolved"
    cr.completion_notes = (completion_notes or "").strip() or None

    log_change_request_activity(
        cr_id=request_id,
        event_type="resolved",
        performed_by_id=user_id,
        old_status=old_status,
        new_status=cr.status,
        extra=completion_notes,
    )
    from app_db.base import db

    db.session.commit()

    # Notify involved parties of completion
    from app_db.notifications import (
        create_notifications_for_users,
        get_change_request_involved_user_ids,
    )

    involved_users = get_change_request_involved_user_ids(cr, for_internal_comment=False)
    if involved_users:
        create_notifications_for_users(
            involved_users,
            notification_type="status_change_request",
            title=f"Change request resolved: {cr.display_id}",
            body=cr.title,
            link_url=f"/change-management/{cr.id}",
            source_type="change_request",
            source_id=cr.id,
            exclude_user_id=user_id,
        )

    return cr


def set_change_request_status(
    request_id: int, new_status: str, user_id: int
) -> ChangeRequest | None:
    """Admin-only: change status (e.g. revert approved_first_approval to open)."""
    cr = get_change_request_by_id(request_id)
    if not cr or new_status not in VALID_STATUSES:
        return None
    old_status = cr.status
    cr.status = new_status
    if new_status == "open":
        cr.approved_by_1 = None
        cr.approved_by_2 = None
    elif new_status == "approved_first_approval":
        cr.approved_by_2 = None

    if new_status in {"open", "approved_first_approval", "approved_second_approval"}:
        cr.completion_notes = None

    log_change_request_activity(
        cr_id=request_id,
        event_type="status_change",
        performed_by_id=user_id,
        old_status=old_status,
        new_status=new_status,
    )
    from app_db.base import db

    db.session.commit()

    # Notify involved users of admin status change (exclude admin who performed it)
    from app_db.notifications import (
        create_notifications_for_users,
        get_change_request_involved_user_ids,
    )

    involved_users = get_change_request_involved_user_ids(cr, for_internal_comment=False)
    if involved_users:
        create_notifications_for_users(
            involved_users,
            notification_type="status_change_request",
            title=f"Change request status updated: {cr.display_id}",
            body=cr.title,
            link_url=f"/change-management/{cr.id}",
            source_type="change_request",
            source_id=cr.id,
            exclude_user_id=user_id,
        )

    return cr


def close_change_request(request_id: int, user_id: int) -> ChangeRequest | None:
    """Close a resolved change request."""
    cr = get_change_request_by_id(request_id)
    if not cr or cr.status != "resolved":
        return None
    old_status = cr.status
    cr.status = "closed"

    log_change_request_activity(
        cr_id=request_id,
        event_type="closed",
        performed_by_id=user_id,
        old_status=old_status,
        new_status=cr.status,
    )
    db.session.commit()

    from app_db.notifications import (
        create_notifications_for_users,
        get_change_request_involved_user_ids,
    )

    involved_users = get_change_request_involved_user_ids(cr, for_internal_comment=False)
    if involved_users:
        create_notifications_for_users(
            involved_users,
            notification_type="status_change_request",
            title=f"Change request closed: {cr.display_id}",
            body=cr.title,
            link_url=f"/change-management/{cr.id}",
            source_type="change_request",
            source_id=cr.id,
            exclude_user_id=user_id,
        )

    return cr


def add_comment(
    change_request_id: int,
    user_id: int,
    body: str,
    *,
    is_internal: bool = False,
):
    """Add a comment to a change request."""
    from app_db.models import ChangeRequestComment
    from app_db.notifications import (
        create_notifications_for_users,
        get_change_request_involved_user_ids,
    )

    cr = get_change_request_by_id(change_request_id)
    if not cr:
        return None
    comment = ChangeRequestComment(
        change_request_id=change_request_id,
        user_id=user_id,
        body=body,
        is_internal=is_internal,
    )
    db.session.add(comment)
    db.session.commit()

    # Create notifications for involved users (exclude author)
    involved_users = get_change_request_involved_user_ids(cr, for_internal_comment=is_internal)
    if involved_users:
        create_notifications_for_users(
            involved_users,
            notification_type="comment_change_request",
            title=f"New comment on {cr.display_id}: {cr.title}",
            body=body[:200] if body else None,
            link_url=f"/change-management/{cr.id}",
            source_type="change_request",
            source_id=cr.id,
            exclude_user_id=user_id,
        )

    return comment


def list_comments(change_request_id: int) -> list:
    """List all comments for a change request, newest first."""
    from app_db.models import ChangeRequestComment

    return (
        ChangeRequestComment.query.filter_by(change_request_id=change_request_id)
        .order_by(ChangeRequestComment.created_at.desc())
        .all()
    )


def get_comment_by_id(comment_id: int):
    """Get a comment by ID."""
    from app_db.models import ChangeRequestComment

    return ChangeRequestComment.query.get(comment_id)


def delete_comment(comment_id: int, user_id: int) -> bool:
    """Delete a comment if the user is the author. Removes DB rows and physical files."""
    comment = get_comment_by_id(comment_id)
    if not comment or comment.user_id != user_id:
        return False
    stored_filenames = [a.stored_filename for a in comment.attachments]
    db.session.delete(comment)
    db.session.commit()
    dir_path = get_change_management_attachments_dir()
    for name in stored_filenames:
        path = dir_path / name
        if path.exists():
            path.unlink(missing_ok=True)
    return True


def add_comment_attachments(comment_id: int, files: list[dict[str, str | None]]) -> list:
    """Add multiple attachments to a comment."""
    from app_db.models import ChangeRequestCommentAttachment

    created = []
    for data in files:
        stored = data.get("stored_filename")
        if not stored:
            continue
        attachment = ChangeRequestCommentAttachment(
            comment_id=comment_id,
            stored_filename=stored,
            original_filename=data.get("original_filename"),
        )
        db.session.add(attachment)
        created.append(attachment)
    if created:
        db.session.commit()
    return created


def list_comment_attachments_for_request(change_request_id: int) -> list:
    """Return all comment attachments for comments on this change request (for building view context)."""
    from app_db.models import ChangeRequestComment, ChangeRequestCommentAttachment

    return (
        ChangeRequestCommentAttachment.query.join(ChangeRequestComment)
        .filter(ChangeRequestComment.change_request_id == change_request_id)
        .order_by(
            ChangeRequestCommentAttachment.comment_id,
            ChangeRequestCommentAttachment.created_at.desc(),
        )
        .all()
    )
