import re
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Set

from sqlalchemy import or_, text

from app_db.base import db
from app_db.engine import get_sql_engine
from app_db.models import ChangeRequest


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


def _list_files(dir_path: Path) -> List[Path]:
    if not dir_path.exists():
        return []
    return [p for p in dir_path.iterdir() if p.is_file()]


def collect_referenced_filenames() -> Set[str]:
    refs = set()
    rows = ChangeRequest.query.with_entities(ChangeRequest.attachment_filename).all()
    for (fn,) in rows:
        if fn:
            refs.add(fn)
    return refs


def find_orphaned_files() -> Dict[str, List[str]]:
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
) -> Dict[str, object]:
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


def list_change_requests(
    search: str | None = None,
    severity: str | None = None,
    status: str | None = None,
    *,
    page: int = 1,
    per_page: int = 24,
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

    total = q.count()
    safe_page = max(1, int(page or 1))
    safe_per_page = max(1, min(100, int(per_page or 24)))
    total_pages = max(1, (total + safe_per_page - 1) // safe_per_page)
    safe_page = min(safe_page, total_pages)
    offset = (safe_page - 1) * safe_per_page

    items = (
        q.order_by(ChangeRequest.updated_at.desc())
        .limit(safe_per_page)
        .offset(offset)
        .all()
    )
    return {
        "items": items,
        "total": total,
        "page": safe_page,
        "per_page": safe_per_page,
        "total_pages": total_pages,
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
) -> ChangeRequest:
    cr = ChangeRequest(
        title=title,
        background=background,
        current_state=current_state,
        planned_changes=planned_changes,
        rollback_plan=rollback_plan,
        execute_at=execute_at,
        severity=severity,
        attachment_filename=attachment_filename,
        status="draft",
        created_by=created_by,
    )
    from app_db.base import db
    db.session.add(cr)
    db.session.commit()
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


def approve1(request_id: int, user_id: int) -> ChangeRequest | None:
    cr = get_change_request_by_id(request_id)
    if not cr or cr.status != "draft":
        return None
    cr.status = "approved_approval1"
    cr.approved_by_1 = user_id
    cr.rejection_reason = None
    cr.rejected_by = None
    cr.rejected_at = None
    from app_db.base import db
    db.session.commit()
    return cr


def approve2(request_id: int, user_id: int) -> ChangeRequest | None:
    cr = get_change_request_by_id(request_id)
    if not cr or cr.status != "approved_approval1":
        return None
    cr.status = "ready"
    cr.approved_by_2 = user_id
    cr.rejection_reason = None
    cr.rejected_by = None
    cr.rejected_at = None
    from app_db.base import db
    db.session.commit()
    return cr


def reject1(request_id: int, user_id: int, reason: str) -> ChangeRequest | None:
    """Reject at draft (Approval1). Status stays draft; store reason for feedback."""
    cr = get_change_request_by_id(request_id)
    if not cr or cr.status != "draft":
        return None
    cr.rejection_reason = reason
    cr.rejected_by = user_id
    cr.rejected_at = datetime.now(timezone.utc)
    from app_db.base import db
    db.session.commit()
    return cr


def reject2(request_id: int, user_id: int, reason: str) -> ChangeRequest | None:
    """Reject at approved_approval1 (Approval2). Revert to draft, clear approvers."""
    cr = get_change_request_by_id(request_id)
    if not cr or cr.status != "approved_approval1":
        return None
    cr.status = "draft"
    cr.approved_by_1 = None
    cr.approved_by_2 = None
    cr.rejection_reason = reason
    cr.rejected_by = user_id
    cr.rejected_at = datetime.now(timezone.utc)
    from app_db.base import db
    db.session.commit()
    return cr


VALID_STATUSES = ("draft", "approved_approval1", "ready", "complete")


def mark_change_request_complete(request_id: int) -> ChangeRequest | None:
    """Mark a change request as complete. Caller must verify: status is ready and user is creator/admin/approval1/approval2."""
    cr = get_change_request_by_id(request_id)
    if not cr or cr.status != "ready":
        return None
    cr.status = "complete"
    from app_db.base import db
    db.session.commit()
    return cr


def set_change_request_status(request_id: int, new_status: str) -> ChangeRequest | None:
    """Admin-only: change status (e.g. revert approved_approval1 to draft)."""
    cr = get_change_request_by_id(request_id)
    if not cr or new_status not in VALID_STATUSES:
        return None
    cr.status = new_status
    if new_status == "draft":
        cr.approved_by_1 = None
        cr.approved_by_2 = None
    elif new_status == "approved_approval1":
        cr.approved_by_2 = None
    from app_db.base import db
    db.session.commit()
    return cr
