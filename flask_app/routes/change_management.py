import base64
import contextlib
import hashlib
import hmac
import os
import time
import uuid
from datetime import datetime
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from flask_login import current_user, login_required
from werkzeug.utils import secure_filename

from app_db import (
    Organization,
    User,
    can_change_full_crud,
    can_mark_change_complete,
    get_internal_org_id,
    is_admin,
)
from app_db.change_management import (
    STATUS_DISPLAY_LABELS,
    VALID_STATUSES,
    add_change_request_attachments,
    add_comment,
    add_comment_attachments,
    cleanup_orphaned_files,
    close_change_request,
    create_change_request,
    delete_change_request,
    delete_change_request_attachment,
    delete_comment,
    find_orphaned_files,
    get_change_management_attachments_dir,
    get_change_request_by_id,
    get_comment_by_id,
    list_change_request_activity,
    list_change_requests,
    list_comment_attachments_for_request,
    list_comments,
    mark_change_request_complete,
    set_change_request_status,
    update_change_request,
)
from app_db.change_management import (
    approve1 as db_approve1,
)
from app_db.change_management import (
    approve2 as db_approve2,
)
from app_db.change_management import (
    reject1 as db_reject1,
)
from app_db.change_management import (
    reject2 as db_reject2,
)
from flask_app.routes.permissions import admin_required, role_required

bp = Blueprint("change_management", __name__)

ALLOWED_ATTACHMENT_EXTENSIONS = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".md", ".txt"}
MAX_ATTACHMENT_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB
ATTACHMENT_MIME_TYPES = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".md": "text/markdown",
    ".txt": "text/plain",
}
SEVERITY_CHOICES = ("low", "medium", "high")


def _can_edit(cr, user) -> bool:
    """Admin/approval1/approval2 can always edit. Owner can edit only when status is open."""
    if not user or not user.is_authenticated:
        return False
    role = getattr(user, "role", "viewer")
    if can_change_full_crud(role):
        return True
    return cr.created_by == user.id and cr.status == "open"


def _can_mark_complete(cr, user) -> bool:
    """Creator, admin, operator, editor, approval1, or approval2 can mark approved change requests as resolved."""
    if not user or not user.is_authenticated or cr.status != "approved_second_approval":
        return False
    if cr.created_by == user.id:
        return True
    return can_mark_change_complete(getattr(user, "role", "viewer"))


def _can_close(cr, user) -> bool:
    """Creator, admin, operator, editor, approval1, or approval2 can close resolved requests."""
    if not user or not user.is_authenticated or cr.status != "resolved":
        return False
    if cr.created_by == user.id:
        return True
    return can_mark_change_complete(getattr(user, "role", "viewer"))


def _parse_execute_at(raw: str | None):
    if not raw or not raw.strip():
        return None
    try:
        return datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def _handle_attachment_uploads():
    """Process uploaded attachments (PDF, Word, Excel, Markdown, TXT). Returns list of dicts."""
    files = request.files.getlist("attachment")
    results = []
    for f in files:
        if not f or not f.filename:
            continue
        ext = Path(secure_filename(f.filename)).suffix.lower()
        if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
            continue
        if request.content_length and request.content_length > MAX_ATTACHMENT_UPLOAD_BYTES:
            continue
        stored_name = f"{uuid.uuid4().hex}{ext}"
        dest = get_change_management_attachments_dir() / stored_name
        f.save(dest)
        results.append({"stored_filename": stored_name, "original_filename": f.filename})
    return results


COMMENT_ATTACHMENT_EXTENSIONS = {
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


def _handle_comment_attachment_upload():
    """Process comment attachments (broader file types). Returns list of dicts."""
    files = request.files.getlist("comment_attachments")
    results = []
    for f in files:
        if not f or not f.filename:
            continue
        ext = Path(secure_filename(f.filename)).suffix.lower()
        if ext not in COMMENT_ATTACHMENT_EXTENSIONS:
            continue
        size = f.content_length
        with contextlib.suppress(AttributeError, OSError):
            f.stream.seek(0, os.SEEK_END)
            size = f.stream.tell()
        with contextlib.suppress(AttributeError, OSError):
            f.stream.seek(0)
        if size is not None and size > MAX_ATTACHMENT_UPLOAD_BYTES:
            continue
        stored_name = f"{uuid.uuid4().hex}{ext}"
        dest = get_change_management_attachments_dir() / stored_name
        f.save(dest)
        results.append({"stored_filename": stored_name, "original_filename": f.filename})
    return results


def _change_mgmt_list_context():
    """Parse request args and build list context (result, creators, filter vars). Used by index and fragment_list."""
    search = request.args.get("q", "").strip() or None
    severity = request.args.get("severity", "").strip() or None
    status = request.args.get("status", "").strip() or None
    created_by = request.args.get("created_by", type=int)
    per_page = request.args.get("per_page", type=int, default=12)
    after_id = request.args.get("after_id", type=int)
    after_updated_at = request.args.get("after_updated_at", "").strip() or None
    before_id = request.args.get("before_id", type=int)
    before_updated_at = request.args.get("before_updated_at", "").strip() or None

    result = list_change_requests(
        search=search,
        severity=severity,
        status=status,
        created_by=created_by,
        viewer_user=current_user,
        per_page=per_page,
        after_id=after_id,
        after_updated_at=after_updated_at,
        before_id=before_id,
        before_updated_at=before_updated_at,
    )
    n = len(result["items"])
    if not result["has_prev"] and n > 0:
        result["page_start"] = 1
        result["page_end"] = n
    else:
        result["page_start"] = None
        result["page_end"] = n
    creator_ids = {cr.created_by for cr in result["items"]}
    creators = (
        {u.id: u.username for u in User.query.filter(User.id.in_(creator_ids)).all()}
        if creator_ids
        else {}
    )

    org_ids = {cr.organization_id for cr in result["items"] if getattr(cr, "organization_id", None)}
    orgs = (
        {org.id: org for org in Organization.query.filter(Organization.id.in_(org_ids)).all()}
        if org_ids
        else {}
    )
    return {
        "result": result,
        "creators": creators,
        "orgs": orgs,
        "search": search or "",
        "severity": severity or "",
        "status": status or "",
        "valid_statuses": VALID_STATUSES,
        "status_labels": STATUS_DISPLAY_LABELS,
        "created_by": created_by,
        "per_page_options": (12, 24, 48, 96),
        "current_user": current_user,
        "can_edit_fn": _can_edit,
        "can_mark_complete_fn": _can_mark_complete,
    }


@bp.route("/change-management")
@login_required
def index():
    ctx = _change_mgmt_list_context()
    ctx["current_user_is_admin"] = is_admin(getattr(current_user, "role", "viewer"))
    return render_template("change_management/index.html", **ctx)


@bp.route("/change-management/fragments/list")
@login_required
def fragment_list():
    """Returns HTML partial (table + pagination) for HTMX swap. Same query params as index."""
    if not request.headers.get("HX-Request"):
        return redirect(
            url_for(
                "change_management.index",
                q=request.args.get("q", ""),
                severity=request.args.get("severity", ""),
                status=request.args.get("status", ""),
                created_by=request.args.get("created_by"),
                per_page=request.args.get("per_page"),
                after_id=request.args.get("after_id"),
                after_updated_at=request.args.get("after_updated_at"),
                before_id=request.args.get("before_id"),
                before_updated_at=request.args.get("before_updated_at"),
            )
        )
    ctx = _change_mgmt_list_context()
    return render_template("change_management/_list_fragment.html", **ctx)


@bp.route("/change-management/create", methods=["GET", "POST"])
@login_required
def create():
    if request.method == "POST":
        user_role = getattr(current_user, "role", "viewer")
        is_staff = can_change_full_crud(user_role) or is_admin(user_role)

        title = (request.form.get("title") or "").strip()
        if not title:
            flash("Title is required.")
            return redirect(url_for("change_management.create"))

        severity = (request.form.get("severity") or "medium").strip().lower()
        if severity not in SEVERITY_CHOICES:
            severity = "medium"

        new_attachments = _handle_attachment_uploads()
        # For backward compatibility with single attachment_filename field,
        # we store the first file's name there too if any.
        first_filename = new_attachments[0]["stored_filename"] if new_attachments else None

        organization_id = (
            (request.form.get("organization_id") or "").strip() or None if is_staff else None
        )
        cr = create_change_request(
            title=title,
            background=(request.form.get("background") or "").strip() or None,
            current_state=(request.form.get("current_state") or "").strip() or None,
            planned_changes=(request.form.get("planned_changes") or "").strip() or None,
            rollback_plan=(request.form.get("rollback_plan") or "").strip() or None,
            execute_at=_parse_execute_at(request.form.get("execute_at")),
            severity=severity,
            attachment_filename=first_filename,
            created_by=current_user.id,
            organization_id=organization_id,
        )
        if new_attachments:
            add_change_request_attachments(cr.id, new_attachments)
        flash("Change request created.")
        return redirect(url_for("change_management.index"))

    return render_template(
        "change_management/create.html",
        internal_org_id=get_internal_org_id(),
        organizations=Organization.query.order_by(
            Organization.org_type.asc(), Organization.org_id_display.asc()
        ).all(),
    )


@bp.route("/change-management/<int:request_id>")
@login_required
def view(request_id: int):
    cr = get_change_request_by_id(request_id)
    if not cr:
        abort(404)
    creator = User.query.get(cr.created_by)
    approver1 = User.query.get(cr.approved_by_1) if cr.approved_by_1 else None
    approver2 = User.query.get(cr.approved_by_2) if cr.approved_by_2 else None
    rejector = User.query.get(cr.rejected_by) if cr.rejected_by else None

    attachments_data = []
    # Multifile attachments
    for att in cr.attachments:
        token = _generate_attachment_token(att.stored_filename)
        attachments_data.append(
            {
                "id": att.id,
                "filename": att.stored_filename,
                "label": att.original_filename or att.stored_filename,
                "url": url_for(
                    "change_management.attachment", filename=att.stored_filename, token=token
                ),
                "is_pdf": att.stored_filename.lower().endswith(".pdf"),
            }
        )

    # Backward compatibility: only use legacy attachment_filename when there are no
    # rows in change_request_attachments (old CRs). Otherwise we'd show the same file
    # twice (once with original filename from the table, once with stored name from legacy).
    if not attachments_data and cr.attachment_filename:
        token = _generate_attachment_token(cr.attachment_filename)
        attachments_data.append(
            {
                "id": None,
                "filename": cr.attachment_filename,
                "label": cr.attachment_filename,
                "url": url_for(
                    "change_management.attachment", filename=cr.attachment_filename, token=token
                ),
                "is_pdf": cr.attachment_filename.lower().endswith(".pdf"),
            }
        )

    # For inline preview, we pick the first PDF if any
    preview_attachment = next((a for a in attachments_data if a["is_pdf"]), None)
    if not preview_attachment and attachments_data:
        preview_attachment = attachments_data[0]

    activity_log = list_change_request_activity(request_id)
    if not activity_log:
        timeline_events = [
            {
                "event_type": "creation",
                "created_at": cr.created_at,
                "performed_by_id": cr.created_by,
                "new_status": "open",
            }
        ]
    else:
        timeline_events = []
        for entry in activity_log:
            timeline_events.append(
                {
                    "event_type": entry.event_type,
                    "created_at": entry.created_at,
                    "performed_by_id": entry.performed_by_id,
                    "old_status": entry.old_status,
                    "new_status": entry.new_status,
                    "extra": entry.extra,
                }
            )

    # Fetch comments
    comments = list_comments(request_id)
    user_role = getattr(current_user, "role", "viewer")
    is_change_mgmt_staff = can_change_full_crud(user_role) or is_admin(user_role)
    if not is_change_mgmt_staff:
        comments = [c for c in comments if not c.is_internal]

    # Build comment attachments dict
    comment_attachments = {}
    for att in list_comment_attachments_for_request(request_id):
        token = _generate_attachment_token(att.stored_filename)
        comment_attachments.setdefault(att.comment_id, []).append(
            {
                "url": url_for(
                    "change_management.attachment", filename=att.stored_filename, token=token
                ),
                "label": att.original_filename or att.stored_filename,
                "created_at": att.created_at,
            }
        )

    # Collect all user IDs involved for user_map
    user_ids = {cr.created_by, cr.approved_by_1, cr.approved_by_2, cr.rejected_by}
    for e in timeline_events:
        if e["performed_by_id"]:
            user_ids.add(e["performed_by_id"])
    for c in comments:
        user_ids.add(c.user_id)

    users = User.query.filter(User.id.in_(filter(None, user_ids))).all()
    user_map = {u.id: u.username for u in users}

    return render_template(
        "change_management/view.html",
        cr=cr,
        creator_name=creator.username if creator else "Unknown",
        approver1_name=approver1.username if approver1 else None,
        approver2_name=approver2.username if approver2 else None,
        rejector_name=rejector.username if rejector else None,
        can_edit=_can_edit(cr, current_user),
        can_mark_complete=_can_mark_complete(cr, current_user),
        can_close=_can_close(cr, current_user),
        is_admin=is_admin(user_role),
        is_change_mgmt_staff=is_change_mgmt_staff,
        valid_statuses=VALID_STATUSES,
        status_labels=STATUS_DISPLAY_LABELS,
        attachments=attachments_data,
        preview_attachment=preview_attachment,
        timeline_events=timeline_events,
        comments=comments,
        comment_attachments=comment_attachments,
        user_map=user_map,
    )


@bp.route("/change-management/edit/<int:request_id>", methods=["GET", "POST"])
@login_required
def edit(request_id: int):
    cr = get_change_request_by_id(request_id)
    if not cr:
        abort(404)
    if not _can_edit(cr, current_user):
        flash("Access denied. Once approved, only approvers or admin can edit.")
        return redirect(url_for("change_management.index"))

    if request.method == "POST":
        user_role = getattr(current_user, "role", "viewer")
        is_staff = can_change_full_crud(user_role) or is_admin(user_role)

        title = (request.form.get("title") or "").strip()
        if not title:
            flash("Title is required.")
            return redirect(url_for("change_management.edit", request_id=request_id))

        severity = (request.form.get("severity") or "medium").strip().lower()
        if severity not in SEVERITY_CHOICES:
            severity = "medium"

        new_attachments = _handle_attachment_uploads()

        # Determine current attachment_filename for backward compatibility
        attachment_filename = cr.attachment_filename
        if new_attachments:
            attachment_filename = new_attachments[0]["stored_filename"]

        update_change_request(
            request_id,
            title=title,
            background=(request.form.get("background") or "").strip() or None,
            current_state=(request.form.get("current_state") or "").strip() or None,
            planned_changes=(request.form.get("planned_changes") or "").strip() or None,
            rollback_plan=(request.form.get("rollback_plan") or "").strip() or None,
            execute_at=_parse_execute_at(request.form.get("execute_at")),
            severity=severity,
            attachment_filename=attachment_filename,
            performed_by_id=current_user.id,
            organization_id=(
                (request.form.get("organization_id") or "").strip() or None if is_staff else None
            ),
        )

        if new_attachments:
            add_change_request_attachments(cr.id, new_attachments)

        flash("Change request updated.")
        return redirect(url_for("change_management.view", request_id=request_id))

    return render_template(
        "change_management/edit.html",
        cr=cr,
        internal_org_id=get_internal_org_id(),
        organizations=Organization.query.order_by(
            Organization.org_type.asc(), Organization.org_id_display.asc()
        ).all(),
    )


@bp.route("/change-management/delete/<int:request_id>", methods=["POST"])
@login_required
def delete(request_id: int):
    cr = get_change_request_by_id(request_id)
    if not cr:
        flash("Change request not found.")
        return redirect(url_for("change_management.index"))
    if not _can_edit(cr, current_user):
        flash("Access denied.")
        return redirect(url_for("change_management.index"))
    delete_change_request(request_id)
    flash("Change request deleted.")
    return redirect(url_for("change_management.index"))


@bp.route("/change-management/delete-attachment/<int:attachment_id>", methods=["POST"])
@login_required
def delete_attachment(attachment_id: int):
    from app_db.models import ChangeRequestAttachment

    att = ChangeRequestAttachment.query.get(attachment_id)
    if not att:
        flash("Attachment not found.")
        return redirect(request.referrer or url_for("change_management.index"))

    cr = get_change_request_by_id(att.change_request_id)
    if not cr or not _can_edit(cr, current_user):
        flash("Access denied.")
        return redirect(url_for("change_management.index"))

    request_id = cr.id
    delete_change_request_attachment(attachment_id)
    flash("Attachment removed.")
    return redirect(url_for("change_management.edit", request_id=request_id))


@bp.route("/change-management/comment/<int:request_id>", methods=["POST"])
@login_required
def comment(request_id: int):
    cr = get_change_request_by_id(request_id)
    if not cr:
        flash("Change request not found.")
        return redirect(url_for("change_management.index"))

    body = (request.form.get("comment_body") or "").strip()
    if not body:
        flash("Comment body is required.")
        return redirect(url_for("change_management.view", request_id=request_id))

    user_role = getattr(current_user, "role", "viewer")
    is_change_mgmt_staff = can_change_full_crud(user_role) or is_admin(user_role)
    is_internal = is_change_mgmt_staff and (request.form.get("is_internal") or "") == "1"

    new_comment = add_comment(request_id, current_user.id, body, is_internal=is_internal)
    if new_comment:
        comment_files = _handle_comment_attachment_upload()
        if comment_files:
            add_comment_attachments(new_comment.id, comment_files)

    flash("Comment added.")
    return redirect(url_for("change_management.view", request_id=request_id))


@bp.route("/change-management/<int:request_id>/comment/<int:comment_id>/delete", methods=["POST"])
@login_required
def delete_comment_route(request_id: int, comment_id: int):
    cr = get_change_request_by_id(request_id)
    if not cr:
        flash("Change request not found.")
        return redirect(url_for("change_management.index"))

    comment_obj = get_comment_by_id(comment_id)
    if (
        not comment_obj
        or comment_obj.change_request_id != request_id
        or comment_obj.user_id != current_user.id
    ):
        flash("Comment not found or you cannot delete it.")
        return redirect(url_for("change_management.view", request_id=request_id))

    delete_comment(comment_id, current_user.id)
    flash("Comment removed.")
    return redirect(url_for("change_management.view", request_id=request_id))


@bp.route("/change-management/approve1/<int:request_id>", methods=["POST"])
@login_required
@role_required(
    "change_approver_1",
    "admin",
    message="Access denied: change approver (stage 1) or admin required.",
)
def approve1(request_id: int):
    cr = db_approve1(request_id, current_user.id)
    if not cr:
        flash("Cannot approve: invalid request or wrong status.")
    else:
        flash("First approval recorded.")
    return redirect(url_for("change_management.view", request_id=request_id))


@bp.route("/change-management/approve2/<int:request_id>", methods=["POST"])
@login_required
@role_required(
    "change_approver_2",
    "admin",
    message="Access denied: change approver (stage 2) or admin required.",
)
def approve2(request_id: int):
    cr = db_approve2(request_id, current_user.id)
    if not cr:
        flash("Cannot approve: invalid request or wrong status.")
    else:
        flash("Second approval recorded. Change request is Approved - Second Approval.")
    return redirect(url_for("change_management.view", request_id=request_id))


@bp.route("/change-management/reject1/<int:request_id>", methods=["POST"])
@login_required
@role_required(
    "change_approver_1",
    "admin",
    message="Access denied: change approver (stage 1) or admin required.",
)
def reject1(request_id: int):
    reason = (request.form.get("rejection_reason") or "").strip()
    if not reason:
        flash("Rejection reason is required.")
        return redirect(url_for("change_management.view", request_id=request_id))
    cr = db_reject1(request_id, current_user.id, reason)
    if not cr:
        flash("Cannot reject: invalid request or wrong status.")
    else:
        flash("Change request rejected. Creator can see your feedback and resubmit.")
    return redirect(url_for("change_management.view", request_id=request_id))


@bp.route("/change-management/reject2/<int:request_id>", methods=["POST"])
@login_required
@role_required(
    "change_approver_2",
    "admin",
    message="Access denied: change approver (stage 2) or admin required.",
)
def reject2(request_id: int):
    reason = (request.form.get("rejection_reason") or "").strip()
    if not reason:
        flash("Rejection reason is required.")
        return redirect(url_for("change_management.view", request_id=request_id))
    cr = db_reject2(request_id, current_user.id, reason)
    if not cr:
        flash("Cannot reject: invalid request or wrong status.")
    else:
        flash("Change request rejected and reverted to open.")
    return redirect(url_for("change_management.view", request_id=request_id))


@bp.route("/change-management/mark-complete/<int:request_id>", methods=["POST"])
@login_required
def mark_complete(request_id: int):
    cr = get_change_request_by_id(request_id)
    if not cr:
        flash("Change request not found.")
        return redirect(url_for("change_management.index"))
    if not _can_mark_complete(cr, current_user):
        flash(
            "Access denied: only creator, admin, approval1, or approval2 can mark approved requests as resolved."
        )
        return redirect(url_for("change_management.view", request_id=request_id))
    completion_notes = (request.form.get("completion_notes") or "").strip()
    if not completion_notes:
        flash("Completion notes are required when marking as resolved.")
        return redirect(url_for("change_management.view", request_id=request_id))
    result = mark_change_request_complete(
        request_id, user_id=current_user.id, completion_notes=completion_notes
    )
    if not result:
        flash("Cannot mark resolved: invalid request or status is not Approved - Second Approval.")
    else:
        flash("Change request marked as resolved.")
    return redirect(url_for("change_management.view", request_id=request_id))


@bp.route("/change-management/close/<int:request_id>", methods=["POST"])
@login_required
def close(request_id: int):
    cr = get_change_request_by_id(request_id)
    if not cr:
        flash("Change request not found.")
        return redirect(url_for("change_management.index"))
    if not _can_close(cr, current_user):
        flash(
            "Access denied: only creator, admin, approval1, or approval2 can close resolved requests."
        )
        return redirect(url_for("change_management.view", request_id=request_id))
    result = close_change_request(request_id, user_id=current_user.id)
    if not result:
        flash("Cannot close request: invalid request or status is not Resolved.")
    else:
        flash("Change request closed.")
    return redirect(url_for("change_management.view", request_id=request_id))


@bp.route("/change-management/set-status/<int:request_id>", methods=["POST"])
@login_required
@admin_required()
def set_status(request_id: int):
    new_status = (request.form.get("status") or "").strip().lower()
    cr = set_change_request_status(request_id, new_status, user_id=current_user.id)
    if not cr:
        flash("Cannot change status: invalid request or status.")
    else:
        flash(f"Status changed to {new_status}.")
    return redirect(url_for("change_management.view", request_id=request_id))


def _get_attachment_dir_and_path(filename: str):
    """Return (dir_path, exists) for the given filename."""
    safe_name = os.path.basename(filename)
    if not safe_name:
        return None, False
    dir_path = get_change_management_attachments_dir()
    if (dir_path / safe_name).exists():
        return dir_path, True
    return None, False


def _generate_attachment_token(filename: str, expires_in_sec: int = 600) -> str:
    """Generate a signed token for embedding PDF in iframe (no cookies needed)."""
    expires = int(time.time()) + expires_in_sec
    payload = f"{filename}:{expires}"
    secret = current_app.config.get("SECRET_KEY", "").encode("utf-8")
    sig = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    raw = f"{expires}:{sig}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")


def _verify_attachment_token(filename: str, token: str) -> bool:
    """Verify token for the given filename. Returns True if valid."""
    if not token:
        return False
    try:
        padded = token + "=" * (4 - len(token) % 4)
        raw = base64.urlsafe_b64decode(padded).decode("utf-8")
        expires_str, sig = raw.split(":", 1)
        expires = int(expires_str)
        if expires < int(time.time()):
            return False
        payload = f"{filename}:{expires}"
        secret = current_app.config.get("SECRET_KEY", "").encode("utf-8")
        expected = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, sig)
    except (ValueError, TypeError):
        return False


def _serve_attachment(filename: str):
    dir_path, exists = _get_attachment_dir_and_path(filename)
    if not exists or not dir_path:
        abort(404)
    safe_name = os.path.basename(filename)
    ext = Path(safe_name).suffix.lower()
    mime = ATTACHMENT_MIME_TYPES.get(ext, "application/octet-stream")
    # PDFs are served inline for browser preview; everything else forces download
    is_pdf = ext == ".pdf"
    response = send_from_directory(
        dir_path,
        safe_name,
        mimetype=mime,
        as_attachment=not is_pdf,
    )
    if is_pdf:
        response.headers["Content-Disposition"] = "inline"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@bp.route("/change-management/attachments/<path:filename>")
def attachment(filename: str):
    """Serve attachment. Use ?token=xxx for iframe embed (no cookies). Otherwise requires login."""
    token = request.args.get("token")
    if token and _verify_attachment_token(filename, token):
        return _serve_attachment(filename)
    if not current_user.is_authenticated:
        return redirect(url_for("auth.login", next=request.url))
    return _serve_attachment(filename)


@bp.route("/change-management/admin/attachments-housekeeping", methods=["GET", "POST"])
@login_required
@admin_required()
def admin_attachments_housekeeping():
    if request.method == "POST":
        mode = (request.form.get("mode") or "dry-run").strip().lower()
        apply_changes = mode == "apply"
        delete_permanently = (request.form.get("delete_permanently") or "").strip() == "1"
        min_age_minutes_raw = (request.form.get("min_age_minutes") or "0").strip()
        try:
            min_age_minutes = max(0, int(min_age_minutes_raw))
        except ValueError:
            min_age_minutes = 0

        result = cleanup_orphaned_files(
            apply_changes=apply_changes,
            delete_permanently=delete_permanently,
            min_age_minutes=min_age_minutes,
        )

        if apply_changes:
            if delete_permanently:
                flash(
                    f"Housekeeping done. Deleted {len(result['deleted'])} orphan files. "
                    f"Skipped recent: {len(result['skipped_recent'])}."
                )
            else:
                flash(
                    f"Housekeeping done. Moved {len(result['moved'])} orphan files to trash. "
                    f"Skipped recent: {len(result['skipped_recent'])}."
                )
        else:
            flash(
                f"Dry-run: found {result['orphaned_count']} orphan files. "
                f"Skipped recent: {len(result['skipped_recent'])}."
            )
        return redirect(url_for("change_management.admin_attachments_housekeeping"))

    orphan_info = find_orphaned_files()
    return render_template(
        "change_management/housekeeping.html",
        orphan_info=orphan_info,
    )
