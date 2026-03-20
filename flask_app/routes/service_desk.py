"""Service Desk incidents, requests & tickets blueprint."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import hmac
import os
import time
import uuid
from datetime import datetime, timezone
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
    get_internal_org_id,
    get_role_display_name,
    is_admin,
    is_requestor,
    is_service_desk_staff,
    normalize_role,
)
from app_db.service_desk import (
    ALLOWED_ATTACHMENT_EXTENSIONS,
    ATTACHMENT_MIME_TYPES,
    MAX_ATTACHMENT_UPLOAD_BYTES,
    VALID_PRIORITIES,
    VALID_SLA_FILTERS,
    VALID_STATUSES,
    VALID_TYPES,
    add_attachments,
    add_comment,
    add_comment_attachments,
    assign_ticket,
    compute_current_active_seconds,
    compute_current_paused_seconds,
    compute_sla_state,
    create_ticket,
    delete_ticket,
    get_all_categories,
    get_comment_by_id,
    get_pending_logs,
    get_service_desk_attachments_dir,
    get_ticket_by_id,
    list_attachments,
    list_comment_attachments_for_ticket,
    list_comments,
    list_ticket_activity,
    list_tickets,
    mark_escalated_if_needed,
    set_ticket_status,
    update_ticket,
)
from app_db.service_desk import (
    delete_comment as delete_comment_sd,
)

bp = Blueprint("service_desk", __name__)


def _role(user):
    return normalize_role(getattr(user, "role", None)) if user else normalize_role(None)


def _is_staff(user):
    return user and is_service_desk_staff(_role(user))


ASSIGNMENT_ROLES = {"admin", "change_approver_1", "change_approver_2"}


def _can_assign(user):
    return user and _role(user) in ASSIGNMENT_ROLES


def _is_operator_role(user):
    return user and _role(user) == "operator"


def _can_resolve(user):
    return user and is_service_desk_staff(_role(user))


def _can_close(user):
    return user and is_service_desk_staff(_role(user))


def _is_requestor(user):
    return user and is_requestor(_role(user))


def _can_edit(ticket, user):
    if not user or not user.is_authenticated:
        return False
    if ticket.status != "open":
        return False
    if _is_requestor(user):
        return False
    if _is_staff(user):
        return True
    if ticket.requester_id == user.id:
        return True
    return ticket.assignee_id == user.id


def _can_delete(ticket, user):
    if not user or not user.is_authenticated:
        return False
    if _is_requestor(user):
        return False
    if is_admin(_role(user)):
        return True
    return ticket.requester_id == user.id and ticket.status in {"open", "pending"}


def _parse_datetime(raw: str | None):
    if not raw or not raw.strip():
        return None
    try:
        return datetime.fromisoformat(raw.strip())
    except ValueError:
        return None


def _handle_attachment_upload(field_name: str = "attachments"):
    attachments = []
    files = request.files.getlist(field_name) or (
        request.files.getlist("attachment") if field_name == "attachments" else []
    )
    for file in files:
        if not file or not file.filename:
            continue
        original_name = secure_filename(file.filename)
        ext = Path(original_name).suffix.lower()
        if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
            continue
        size = file.content_length
        with contextlib.suppress(AttributeError, OSError):
            file.stream.seek(0, os.SEEK_END)
            size = file.stream.tell()
        with contextlib.suppress(AttributeError, OSError):
            file.stream.seek(0)
        if size is not None and size > MAX_ATTACHMENT_UPLOAD_BYTES:
            continue
        stored_name = f"{uuid.uuid4().hex}{ext}"
        dest = get_service_desk_attachments_dir() / stored_name
        file.save(dest)
        attachments.append({"stored_filename": stored_name, "original_filename": original_name})
    return attachments


def _get_attachment_dir_and_path(filename: str):
    safe_name = os.path.basename(filename)
    if not safe_name:
        return None, False
    dir_path = get_service_desk_attachments_dir()
    path = dir_path / safe_name
    return path, path.exists()


def _generate_attachment_token(filename: str, expires_in_sec: int = 600) -> str:
    expires = int(time.time()) + expires_in_sec
    payload = f"{filename}:{expires}"
    secret = current_app.config.get("SECRET_KEY", "").encode("utf-8")
    sig = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    raw = f"{expires}:{sig}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")


def _verify_attachment_token(filename: str, token: str) -> bool:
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
    mime = ATTACHMENT_MIME_TYPES.get(Path(filename).suffix.lower(), "application/octet-stream")
    response = send_from_directory(
        dir_path.parent,
        dir_path.name,
        mimetype=mime,
        as_attachment=True,
    )
    if Path(filename).suffix.lower() == ".pdf":
        response.headers["Content-Disposition"] = "inline"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def _service_desk_list_context():
    """Parse request args and build list context (result, users, sla_states, filter vars). Used by index and fragment_list."""
    search = (request.args.get("q") or "").strip() or None
    ticket_type = (request.args.get("type") or "").strip().lower()
    priority = (request.args.get("priority") or "").strip().lower()
    status = (request.args.get("status") or "").strip().lower()
    sla = (request.args.get("sla") or "").strip().lower()
    if sla not in VALID_SLA_FILTERS:
        sla = ""
    assignee_id = request.args.get("assignee_id", type=int)
    unassigned = request.args.get("unassigned", type=int) == 1
    page = request.args.get("page", type=int, default=1)
    per_page = request.args.get("per_page", type=int, default=12)

    if _is_requestor(current_user):
        assignee_id = None
        unassigned = False

    requester_filter = current_user.id if _is_requestor(current_user) else None
    result = list_tickets(
        search=search,
        ticket_type=ticket_type,
        priority=priority,
        status=status,
        assignee_id=assignee_id,
        unassigned=unassigned,
        requester_id=requester_filter,
        sla=sla or None,
        viewer_user=current_user,
        per_page=per_page,
        page=page,
    )

    user_ids = {
        ticket.requester_id for ticket in result["items"] if ticket.requester_id is not None
    } | {ticket.assignee_id for ticket in result["items"] if ticket.assignee_id}
    users = (
        {user.id: user.username for user in User.query.filter(User.id.in_(user_ids)).all()}
        if user_ids
        else {}
    )

    org_ids = {
        ticket.organization_id
        for ticket in result["items"]
        if getattr(ticket, "organization_id", None)
    }
    orgs = (
        {org.id: org for org in Organization.query.filter(Organization.id.in_(org_ids)).all()}
        if org_ids
        else {}
    )
    sla_states = {}
    for ticket in result["items"]:
        state = compute_sla_state(ticket)
        mark_escalated_if_needed(ticket, state)
        state["escalated"] = ticket.escalated_at is not None
        sla_states[ticket.id] = state

    # Build pagination window for page number links (ints and None for ellipsis)
    total_pages = result["total_pages"]
    current = result["page"]
    pagination_display = []
    if total_pages <= 9:
        pagination_display = list(range(1, total_pages + 1))
    else:
        pagination_display.append(1)
        if current > 3:
            pagination_display.append(None)
        for p in range(max(2, current - 1), min(total_pages, current + 1) + 1):
            if p not in pagination_display:
                pagination_display.append(p)
        if current < total_pages - 2:
            pagination_display.append(None)
        if total_pages not in pagination_display:
            pagination_display.append(total_pages)

    return {
        "result": result,
        "search": search or "",
        "ticket_type": ticket_type if ticket_type in VALID_TYPES else "",
        "priority": priority if priority in VALID_PRIORITIES else "",
        "status": status if (status in VALID_STATUSES or status == "active") else "",
        "sla": sla,
        "assignee_id": assignee_id,
        "unassigned": unassigned,
        "users": users,
        "orgs": orgs,
        "sla_states": sla_states,
        "is_requestor_portal": _is_requestor(current_user),
        "pagination_display": pagination_display,
        "per_page_options": (12, 24, 48, 96),
    }


@bp.route("/service-desk")
@login_required
def index():
    ctx = _service_desk_list_context()
    ctx["types"] = VALID_TYPES
    ctx["priorities"] = VALID_PRIORITIES
    ctx["statuses"] = VALID_STATUSES
    return render_template("service_desk/index.html", **ctx)


@bp.route("/service-desk/fragments/list", methods=["GET"])
@login_required
def fragment_list():
    """Returns HTML partial (table + pagination) for HTMX swap. Same query params as index.
    When loaded directly (e.g. reload or open in new tab), redirect to index with same params
    so the full page (layout, filters, navbar) is shown."""
    if not request.headers.get("HX-Request"):
        return redirect(
            url_for(
                "service_desk.index",
                q=request.args.get("q", ""),
                type=request.args.get("type", ""),
                priority=request.args.get("priority", ""),
                status=request.args.get("status", ""),
                sla=request.args.get("sla", ""),
                per_page=request.args.get("per_page"),
                page=request.args.get("page"),
                assignee_id=request.args.get("assignee_id"),
                unassigned=request.args.get("unassigned"),
            )
        )
    ctx = _service_desk_list_context()
    return render_template("service_desk/_list_fragment.html", **ctx)


@bp.route("/service-desk/create", methods=["GET", "POST"])
@login_required
def create():
    if request.method == "POST":
        title = (request.form.get("title") or "").strip()
        description = (request.form.get("description") or "").strip()
        if not title or not description:
            flash("Title and description are required.")
            return redirect(url_for("service_desk.create"))

        ticket_type = (request.form.get("type") or "incident").lower()
        priority = (request.form.get("priority") or "medium").lower()
        category = (request.form.get("category") or "").strip() or None
        # Only parse due_at if it's a request
        due_at = _parse_datetime(request.form.get("due_at")) if ticket_type == "request" else None
        organization_id: str | None = None
        if _is_staff(current_user):
            organization_id = (request.form.get("organization_id") or "").strip() or None
        attachments_payload = _handle_attachment_upload()

        ticket = create_ticket(
            ticket_type=ticket_type,
            title=title,
            description=description,
            priority=priority,
            requester_id=current_user.id,
            category=category,
            due_at=due_at,
            organization_id=organization_id,
        )
        if attachments_payload:
            add_attachments(ticket.id, attachments_payload)
        flash("Service Desk ticket created.")
        return redirect(url_for("service_desk.index"))

    # Support pre-selecting type from query param
    preselected_type = (request.args.get("type") or "incident").lower()
    if preselected_type not in VALID_TYPES:
        preselected_type = "incident"

    return render_template(
        "service_desk/create.html",
        types=VALID_TYPES,
        priorities=VALID_PRIORITIES,
        available_categories=get_all_categories(),
        preselected_type=preselected_type,
        internal_org_id=get_internal_org_id(),
        organizations=Organization.query.order_by(
            Organization.org_type.asc(), Organization.org_id_display.asc()
        ).all(),
    )


@bp.route("/service-desk/<int:ticket_id>")
@login_required
def view(ticket_id: int):
    ticket = get_ticket_by_id(ticket_id)
    if not ticket:
        abort(404)
    if _is_requestor(current_user) and ticket.requester_id != current_user.id:
        abort(404)
    comments = list_comments(ticket_id)
    if _is_requestor(current_user):
        comments = [c for c in comments if not c.is_internal]
    attachments_data = []
    seen_stored = set()
    for attachment in list_attachments(ticket_id):
        token = _generate_attachment_token(attachment.stored_filename)
        attachments_data.append(
            {
                "url": url_for(
                    "service_desk.attachment",
                    filename=attachment.stored_filename,
                    token=token,
                ),
                "label": attachment.original_filename or attachment.stored_filename,
                "created_at": attachment.created_at,
            }
        )
        seen_stored.add(attachment.stored_filename)
    if ticket.attachment_filename and ticket.attachment_filename not in seen_stored:
        token = _generate_attachment_token(ticket.attachment_filename)
        attachments_data.append(
            {
                "url": url_for(
                    "service_desk.attachment",
                    filename=ticket.attachment_filename,
                    token=token,
                ),
                "label": ticket.attachment_filename,
                "created_at": ticket.updated_at or ticket.created_at,
            }
        )
    # For the assignee dropdown, only show active users
    staff_users = User.query.filter(User.is_active).order_by(User.username).all()
    current_assignee = next(
        (user for user in staff_users if user.id == ticket.assignee_id),
        None,
    )
    user_map = {user.id: user.username for user in staff_users}
    pending_logs = get_pending_logs(ticket_id)
    activity_log = list_ticket_activity(ticket_id)

    # Build unified timeline events starting with creation
    timeline_events = [
        {
            "event_type": "creation",
            "created_at": ticket.created_at,
            "performed_by_id": ticket.requester_id,
        }
    ]
    for entry in activity_log:
        timeline_events.append(
            {
                "event_type": entry.event_type,
                "created_at": entry.created_at,
                "performed_by_id": entry.performed_by_id,
                "old_assignee_id": entry.old_assignee_id,
                "new_assignee_id": entry.new_assignee_id,
                "old_status": entry.old_status,
                "new_status": entry.new_status,
                "extra": entry.extra,
            }
        )
    timeline_events.sort(key=lambda x: x["created_at"])

    active_seconds = compute_current_active_seconds(ticket)
    paused_seconds = compute_current_paused_seconds(ticket)
    timer_started_at_iso = ticket.timer_started_at.isoformat() if ticket.timer_started_at else None
    timer_paused_at_iso = ticket.timer_paused_at.isoformat() if ticket.timer_paused_at else None
    sla_state = compute_sla_state(ticket)
    mark_escalated_if_needed(ticket, sla_state)
    sla_state["escalated"] = ticket.escalated_at is not None
    comment_attachments = {}
    for att in list_comment_attachments_for_ticket(ticket_id):
        token = _generate_attachment_token(att.stored_filename)
        comment_attachments.setdefault(att.comment_id, []).append(
            {
                "url": url_for(
                    "service_desk.attachment",
                    filename=att.stored_filename,
                    token=token,
                ),
                "label": att.original_filename or att.stored_filename,
                "created_at": att.created_at,
            }
        )
    now = datetime.now(timezone.utc)
    return render_template(
        "service_desk/view.html",
        ticket=ticket,
        comments=comments,
        attachments=attachments_data,
        comment_attachments=comment_attachments,
        types=VALID_TYPES,
        priorities=VALID_PRIORITIES,
        statuses=VALID_STATUSES,
        can_edit=_can_edit(ticket, current_user),
        can_delete=_can_delete(ticket, current_user),
        is_staff=_is_staff(current_user),
        is_requestor_portal=_is_requestor(current_user),
        can_assign=_can_assign(current_user),
        can_resolve=_can_resolve(current_user),
        can_close=_can_close(current_user),
        users=staff_users,
        current_assignee=current_assignee,
        user_map=user_map,
        pending_logs=pending_logs,
        activity_log=activity_log,
        timeline_events=timeline_events,
        active_seconds=active_seconds,
        paused_seconds=paused_seconds,
        timer_started_at_iso=timer_started_at_iso,
        timer_paused_at_iso=timer_paused_at_iso,
        sla_state=sla_state,
        now=now,
        role_display_name=get_role_display_name,
        is_operator_role=_is_operator_role(current_user),
    )


@bp.route("/service-desk/edit/<int:ticket_id>", methods=["GET", "POST"])
@login_required
def edit(ticket_id: int):
    ticket = get_ticket_by_id(ticket_id)
    if not ticket:
        abort(404)
    if not _can_edit(ticket, current_user):
        flash("You do not have permission to edit this ticket.")
        return redirect(url_for("service_desk.view", ticket_id=ticket_id))

    if request.method == "POST":
        title = (request.form.get("title") or "").strip()
        description = (request.form.get("description") or "").strip()
        if not title or not description:
            flash("Title and description are required.")
            return redirect(url_for("service_desk.edit", ticket_id=ticket_id))

        ticket_type = (request.form.get("type") or ticket.type).lower()
        priority = (request.form.get("priority") or ticket.priority).lower()
        category = (request.form.get("category") or "").strip() or None
        due_at = _parse_datetime(request.form.get("due_at"))
        organization_id: str | None = None
        if _is_staff(current_user):
            organization_id = (request.form.get("organization_id") or "").strip() or None
        update_ticket(
            ticket_id,
            title=title,
            description=description,
            category=category,
            priority=priority,
            due_at=due_at,
            ticket_type=ticket_type,
            organization_id=organization_id,
        )
        attachments_payload = _handle_attachment_upload()
        if attachments_payload:
            add_attachments(ticket_id, attachments_payload)
        flash("Service Desk ticket updated.")
        return redirect(url_for("service_desk.view", ticket_id=ticket_id))

    return render_template(
        "service_desk/edit.html",
        ticket=ticket,
        types=VALID_TYPES,
        priorities=VALID_PRIORITIES,
        statuses=VALID_STATUSES,
        available_categories=get_all_categories(),
        internal_org_id=get_internal_org_id(),
        organizations=Organization.query.order_by(
            Organization.org_type.asc(), Organization.org_id_display.asc()
        ).all(),
    )


@bp.route("/service-desk/delete/<int:ticket_id>", methods=["POST"])
@login_required
def delete(ticket_id: int):
    ticket = get_ticket_by_id(ticket_id)
    if not ticket:
        flash("Ticket not found.")
        return redirect(url_for("service_desk.index"))
    if not _can_delete(ticket, current_user):
        flash("You do not have permission to delete this ticket.")
        return redirect(url_for("service_desk.view", ticket_id=ticket_id))
    delete_ticket(ticket_id)
    flash("Ticket deleted.")
    return redirect(url_for("service_desk.index"))


@bp.route("/service-desk/assign/<int:ticket_id>", methods=["POST"])
@login_required
def assign(ticket_id: int):
    ticket = get_ticket_by_id(ticket_id)
    if not ticket:
        flash("Ticket not found.")
        return redirect(url_for("service_desk.index"))
    requested_assignee_id = request.form.get("assignee_id", type=int)
    if _is_operator_role(current_user):
        assignee_id = current_user.id
    else:
        if not _can_assign(current_user):
            flash("You do not have permission to assign tickets.")
            return redirect(url_for("service_desk.view", ticket_id=ticket_id))
        if requested_assignee_id is None:
            flash("Please pick a staff member to assign.")
            return redirect(url_for("service_desk.view", ticket_id=ticket_id))
        assignee_id = requested_assignee_id
    assign_ticket(ticket_id, assignee_id, performed_by_id=current_user.id)
    if _is_operator_role(current_user) and ticket.status in ("open", "pending"):
        set_ticket_status(
            ticket_id,
            "in_progress",
            performed_by_id=current_user.id,
        )
    flash("Ticket assignment updated.")
    return redirect(url_for("service_desk.view", ticket_id=ticket_id))


@bp.route("/service-desk/comment/<int:ticket_id>", methods=["POST"])
@login_required
def comment(ticket_id: int):
    ticket = get_ticket_by_id(ticket_id)
    if not ticket:
        flash("Ticket not found.")
        return redirect(url_for("service_desk.index"))
    body = (request.form.get("comment_body") or "").strip()
    if not body:
        flash("Comment body is required.")
        return redirect(url_for("service_desk.view", ticket_id=ticket_id))
    is_internal = request.form.get("is_internal") == "1"
    if is_internal and not _is_staff(current_user):
        flash("Internal notes are reserved for staff.")
        return redirect(url_for("service_desk.view", ticket_id=ticket_id))
    new_comment = add_comment(ticket_id, current_user.id, body, is_internal=is_internal)
    if new_comment:
        comment_files = _handle_attachment_upload("comment_attachments")
        if comment_files:
            add_comment_attachments(new_comment.id, comment_files)
        from app_db.base import db

        ticket.updated_at = datetime.now(timezone.utc)
        db.session.commit()
    flash("Comment added.")
    return redirect(url_for("service_desk.view", ticket_id=ticket_id))


@bp.route("/service-desk/<int:ticket_id>/comment/<int:comment_id>/delete", methods=["POST"])
@login_required
def delete_comment(ticket_id: int, comment_id: int):
    ticket = get_ticket_by_id(ticket_id)
    if not ticket:
        flash("Ticket not found.")
        return redirect(url_for("service_desk.index"))
    comment = get_comment_by_id(comment_id)
    if not comment or comment.ticket_id != ticket_id or comment.user_id != current_user.id:
        flash("Comment not found or you cannot delete it.")
        return redirect(url_for("service_desk.view", ticket_id=ticket_id))
    delete_comment_sd(comment_id, current_user.id)
    flash("Comment removed.")
    return redirect(url_for("service_desk.view", ticket_id=ticket_id))


@bp.route("/service-desk/set-status/<int:ticket_id>", methods=["POST"])
@login_required
def set_status(ticket_id: int):
    ticket = get_ticket_by_id(ticket_id)
    if not ticket:
        flash("Ticket not found.")
        return redirect(url_for("service_desk.index"))
    if ticket.status == "closed":
        flash("Closed tickets cannot be changed. Please raise a new ticket.")
        return redirect(url_for("service_desk.view", ticket_id=ticket_id))
    if not _can_edit(ticket, current_user) and not _is_staff(current_user):
        flash("You do not have permission to change the status.")
        return redirect(url_for("service_desk.view", ticket_id=ticket_id))
    new_status = (request.form.get("status") or "").strip().lower()
    if not new_status or new_status not in VALID_STATUSES:
        flash("Invalid status.")
        return redirect(url_for("service_desk.view", ticket_id=ticket_id))
    if new_status == "open" and _is_operator_role(current_user):
        flash("Operators cannot set ticket status back to Open.")
        return redirect(url_for("service_desk.view", ticket_id=ticket_id))
    if new_status == "resolved" and not _can_resolve(current_user):
        flash("You do not have permission to resolve tickets.")
        return redirect(url_for("service_desk.view", ticket_id=ticket_id))
    if new_status == "closed" and not _can_close(current_user):
        flash("You do not have permission to close tickets.")
        return redirect(url_for("service_desk.view", ticket_id=ticket_id))
    pending_reason = (request.form.get("pending_reason") or "").strip()
    if new_status == "pending" and not pending_reason:
        flash("A reason is required when setting status to Pending. The SLA timer will be paused.")
        return redirect(url_for("service_desk.view", ticket_id=ticket_id))
    set_ticket_status(
        ticket_id,
        new_status,
        pending_reason=pending_reason or None,
        performed_by_id=current_user.id,
    )
    flash("Status updated.")
    return redirect(url_for("service_desk.view", ticket_id=ticket_id))


@bp.route("/service-desk/attachments/<path:filename>")
def attachment(filename: str):
    token = request.args.get("token")
    if token and _verify_attachment_token(filename, token):
        return _serve_attachment(filename)
    if not current_user.is_authenticated:
        return redirect(url_for("auth.login", next=request.url))
    return _serve_attachment(filename)
