"""User notifications routes: list, count, mark as read, and index page."""

import re
from datetime import datetime

from flask import Blueprint, jsonify, make_response, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app_db import (
    NOTIFICATION_ICONS,
    NOTIFICATION_TYPE_LABELS,
    can_approve_change_stage1,
    can_approve_change_stage2,
    count_unread,
    get_notification,
    is_service_desk_staff,
    list_notifications,
    mark_all_as_read,
    mark_as_read,
)
from app_db.models import ServiceDeskTicket

bp = Blueprint("notifications", __name__, url_prefix="/notifications")

PER_PAGE = 25
PANEL_LIST_LIMIT = 8


def _format_notification_dates(notifications):
    """Add created_at_formatted to each notification for display."""
    for notif in notifications:
        _dt = notif.get("created_at")
        if hasattr(_dt, "strftime"):
            notif["created_at_formatted"] = _dt.strftime("%b %d, %Y at %I:%M %p")
        else:
            try:
                dt = datetime.fromisoformat(str(_dt).replace("Z", "+00:00"))
                notif["created_at_formatted"] = dt.strftime("%b %d, %Y at %I:%M %p")
            except (ValueError, TypeError):
                notif["created_at_formatted"] = str(_dt)[:16] if _dt else ""


_CR_DISPLAY_RE = re.compile(r"\bCR-(\d+)\b", re.IGNORECASE)
_SD_DISPLAY_RE = re.compile(r"\bSD-(\d+)\b", re.IGNORECASE)


def _extract_cr_display_id(text: str | None) -> str | None:
    if not text:
        return None
    m = _CR_DISPLAY_RE.search(text)
    if not m:
        return None
    try:
        n = int(m.group(1))
    except (TypeError, ValueError):
        return None
    return f"CR-{n:03d}"


def _extract_sd_display_id(text: str | None) -> str | None:
    if not text:
        return None
    m = _SD_DISPLAY_RE.search(text)
    if not m:
        return None
    try:
        n = int(m.group(1))
    except (TypeError, ValueError):
        return None
    return f"SD-{n:04d}"


def _humanize_notification_copy(notifications: list[dict], viewer_role: str | None) -> None:
    """
    Transform stored notification data into context-aware, user-friendly copy.

    This function rewrites the generic 'title' and 'type_label' stored in the database
    to provide specific identity hints (e.g., ticket IDs) and use relevant verb-forms
    based on the current user's role and capabilities.

    Notes:
    - Avoids DB mutations; only modifies the in-memory dictionary for display.
    - Uses regular expressions to extract reference IDs (CR-xxx, SD-xxxx) from raw text.
    - Injects 'needs your action' copy for users with specific approval permissions.
    - Handles 'unassigned' ticket status by dynamically checking the latest ticket state.
    """
    if not notifications:
        return

    viewer_role = viewer_role or "viewer"
    viewer_can_stage1 = can_approve_change_stage1(viewer_role)
    viewer_can_stage2 = can_approve_change_stage2(viewer_role)
    viewer_is_service_staff = is_service_desk_staff(viewer_role)

    # Fetch ticket state only for assignment notifications (small N, but we still batch).
    assignment_source_ids = {
        n.get("source_id")
        for n in notifications
        if n.get("notification_type") == "assignment_ticket" and n.get("source_id") is not None
    }
    tickets_by_id: dict[int, ServiceDeskTicket] = {}
    if assignment_source_ids:
        for t in ServiceDeskTicket.query.filter(
            ServiceDeskTicket.id.in_(assignment_source_ids)
        ).all():
            tickets_by_id[t.id] = t

    for notif in notifications:
        ntype = notif.get("notification_type")
        raw_title = notif.get("title") or ""
        raw_body = notif.get("body") or ""

        if ntype in {"approval_request_stage1", "approval_request_stage2"}:
            cr_display = _extract_cr_display_id(raw_title) or _extract_cr_display_id(raw_body)
            stage = 1 if ntype == "approval_request_stage1" else 2
            needs_your = viewer_can_stage1 if stage == 1 else viewer_can_stage2
            if cr_display:
                notif["title"] = (
                    f"The ticket {cr_display} needs your approval (Stage {stage})"
                    if needs_your
                    else f"The ticket {cr_display} needs approval (Stage {stage})"
                )
            else:
                notif["title"] = (
                    f"Change request needs your approval (Stage {stage})"
                    if needs_your
                    else f"Change request needs approval (Stage {stage})"
                )
            # Keep type label short; it is shown on the full notifications page.
            notif["type_label"] = "Approval needed"
            continue

        if ntype == "assignment_ticket":
            sd_display = _extract_sd_display_id(raw_title) or _extract_sd_display_id(raw_body)
            source_id = notif.get("source_id")
            ticket = tickets_by_id.get(source_id) if source_id is not None else None

            if ticket is not None and ticket.assignee_id is None:
                # Unassigned -> staff should take it.
                if viewer_is_service_staff:
                    if sd_display:
                        notif["title"] = (
                            f"The ticket {sd_display} is unassigned, take this ticket for you"
                        )
                    else:
                        notif["title"] = "A ticket is unassigned, take it for you"
                else:
                    notif["title"] = "A ticket is currently unassigned"
                notif["type_label"] = "Unassigned ticket"
            else:
                # Assigned -> assignee gets the "to you" wording.
                if sd_display:
                    notif["title"] = f"The ticket {sd_display} has been assigned to you"
                else:
                    notif["title"] = "A ticket has been assigned to you"
                notif["type_label"] = "Ticket assigned"
            continue

        if ntype == "comment_change_request":
            cr_display = _extract_cr_display_id(raw_title) or _extract_cr_display_id(raw_body)
            comment_preview = (raw_body or "").strip()
            if comment_preview:
                comment_preview = comment_preview[:90]
                notif["title"] = (
                    f"{cr_display or 'The ticket'} got a new comment: {comment_preview}"
                )
            else:
                notif["title"] = f"{cr_display or 'The ticket'} got a new comment"
            notif["type_label"] = "New comment"
            continue

        if ntype == "comment_service_desk":
            sd_display = _extract_sd_display_id(raw_title) or _extract_sd_display_id(raw_body)
            comment_preview = (raw_body or "").strip()
            if comment_preview:
                comment_preview = comment_preview[:90]
                notif["title"] = (
                    f"{sd_display or 'The ticket'} got a new comment: {comment_preview}"
                )
            else:
                notif["title"] = f"{sd_display or 'The ticket'} got a new comment"
            notif["type_label"] = "New comment"
            continue

        if ntype == "status_change_request":
            cr_display = _extract_cr_display_id(raw_title) or _extract_cr_display_id(raw_body)
            lower = raw_title.lower()
            # Infer a coarse status keyword from the stored title.
            keyword = (
                "resolved"
                if "resolved" in lower
                else "closed"
                if "closed" in lower
                else "approved"
                if "approved" in lower
                else "updated"
            )
            notif["title"] = f"The ticket {cr_display or 'change request'} was {keyword}"
            notif["type_label"] = "Change request updated"
            continue

        if ntype == "status_change_ticket":
            sd_display = _extract_sd_display_id(raw_title) or _extract_sd_display_id(raw_body)
            body_preview = (raw_body or "").strip()
            # Stored body is like: "open → in_progress" (old_status → new_status)
            m = re.search(r"→\s*([a-zA-Z0-9_]+)", body_preview)
            new_status = m.group(1) if m else None
            if sd_display and new_status:
                notif["title"] = f"The ticket {sd_display} status changed to {new_status}"
            elif sd_display:
                notif["title"] = f"The ticket {sd_display} status changed"
            else:
                notif["title"] = "Ticket status changed"
            notif["type_label"] = "Ticket status updated"
            continue

        if ntype == "rejection_change_request":
            cr_display = _extract_cr_display_id(raw_title) or _extract_cr_display_id(raw_body)
            lower = raw_title.lower()
            stage = 2 if "stage 2" in lower else 1 if "stage 1" in lower else None
            if stage:
                notif["title"] = (
                    f"The ticket {cr_display or 'change request'} was rejected (Stage {stage})"
                )
            else:
                notif["title"] = f"The ticket {cr_display or 'change request'} was rejected"
            notif["type_label"] = "Change request rejected"
            continue


@bp.route("/fragments/panel-list", methods=["GET"])
@login_required
def get_fragment_panel_list():
    """
    GET /notifications/fragments/panel-list?limit=8&unread_only=false

    Returns HTML partial for the navbar notifications panel list.
    """
    limit = request.args.get("limit", PANEL_LIST_LIMIT, type=int)
    offset = request.args.get("offset", 0, type=int)
    unread_only = request.args.get("unread_only", "false").lower() == "true"
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    notifications = list_notifications(
        current_user.id, limit=limit, offset=offset, unread_only=unread_only
    )
    for notif in notifications:
        notif["icon"] = NOTIFICATION_ICONS.get(notif["notification_type"], "bell")
        notif["type_label"] = NOTIFICATION_TYPE_LABELS.get(
            notif["notification_type"], notif["notification_type"]
        )
    _format_notification_dates(notifications)
    _humanize_notification_copy(notifications, getattr(current_user, "role", None))
    total_unread = count_unread(current_user.id)
    return render_template(
        "notifications/_panel_list.html",
        notifications=notifications,
        total_unread=total_unread,
    )


@bp.route("/fragments/badge", methods=["GET"])
@login_required
def get_fragment_badge():
    """
    GET /notifications/fragments/badge

    Returns HTML partial for the navbar unread badge.
    """
    unread_count = count_unread(current_user.id)
    return render_template("notifications/_badge.html", unread_count=unread_count)


@bp.route("/count", methods=["GET"])
@login_required
def get_unread_count():
    """
    GET /notifications/count

    Returns JSON: { "count": int }
    """
    count = count_unread(current_user.id)
    return jsonify({"count": count})


@bp.route("/list", methods=["GET"])
@login_required
def get_notifications_list():
    """
    GET /notifications/list?limit=10&offset=0&unread_only=false

    Returns JSON: {
      "notifications": [
        {
          "id": int,
          "notification_type": str,
          "title": str,
          "body": str | null,
          "link_url": str | null,
          "source_type": str | null,
          "source_id": int | null,
          "is_read": bool,
          "created_at": str (ISO format),
          "icon": str,
          "type_label": str
        }
      ],
      "total_unread": int
    }
    """
    limit = request.args.get("limit", 10, type=int)
    offset = request.args.get("offset", 0, type=int)
    unread_only = request.args.get("unread_only", "false").lower() == "true"

    # Clamp to reasonable values
    limit = max(1, min(limit, 100))
    offset = max(0, offset)

    notifications = list_notifications(
        current_user.id, limit=limit, offset=offset, unread_only=unread_only
    )

    # Enrich with icon and type label
    for notif in notifications:
        notif["icon"] = NOTIFICATION_ICONS.get(notif["notification_type"], "bell")
        notif["type_label"] = NOTIFICATION_TYPE_LABELS.get(
            notif["notification_type"], notif["notification_type"]
        )

    unread_count = count_unread(current_user.id)
    _humanize_notification_copy(notifications, getattr(current_user, "role", None))

    return jsonify(
        {
            "notifications": notifications,
            "total_unread": unread_count,
        }
    )


@bp.route("/<int:notification_id>/read", methods=["POST"])
@login_required
def mark_notification_read(notification_id: int):
    """
    POST /notifications/<id>/read

    Mark a single notification as read.
    Returns JSON: { "success": bool }
    """
    success = mark_as_read(notification_id, current_user.id)
    return jsonify({"success": success})


@bp.route("/read-all", methods=["POST"])
@login_required
def mark_all_notifications_read():
    """
    POST /notifications/read-all

    Mark all notifications for current user as read.
    Returns JSON: { "count": int } or redirects if form sent "next" (e.g. from index page).
    When HX-Request header is set, returns HTML partial (panel list) for HTMX swap.
    """
    count = mark_all_as_read(current_user.id)
    if request.headers.get("HX-Request"):
        limit = request.args.get("limit", PANEL_LIST_LIMIT, type=int)
        limit = max(1, min(limit, 100))
        notifications = list_notifications(
            current_user.id, limit=limit, offset=0, unread_only=False
        )
        for notif in notifications:
            notif["icon"] = NOTIFICATION_ICONS.get(notif["notification_type"], "bell")
            notif["type_label"] = NOTIFICATION_TYPE_LABELS.get(
                notif["notification_type"], notif["notification_type"]
            )
        _format_notification_dates(notifications)
        _humanize_notification_copy(notifications, getattr(current_user, "role", None))
        total_unread = count_unread(current_user.id)
        html = render_template(
            "notifications/_panel_list.html",
            notifications=notifications,
            total_unread=total_unread,
        )
        response = make_response(html)
        response.headers["HX-Trigger"] = "notificationsMarkAllComplete"
        return response
    next_url = request.form.get("next")
    if next_url and next_url.startswith("/") and not next_url.startswith("//"):
        return redirect(next_url)
    return jsonify({"count": count})


@bp.route("/<int:notification_id>/go", methods=["GET"])
@login_required
def notification_go(notification_id: int):
    """
    GET /notifications/<id>/go

    Mark the notification as read and redirect to its link_url.
    """
    notif = get_notification(notification_id, current_user.id)
    if not notif:
        return redirect(url_for("home.index"))
    mark_as_read(notification_id, current_user.id)
    target = notif.get("link_url") or url_for("home.index")
    return redirect(target)


@bp.route("/", methods=["GET"])
@login_required
def index():
    """
    GET /notifications/

    Full-page list of all notifications with pagination.
    """
    page = request.args.get("page", 1, type=int)
    page = max(1, page)
    offset = (page - 1) * PER_PAGE
    notifications = list_notifications(
        current_user.id, limit=PER_PAGE + 1, offset=offset, unread_only=False
    )
    has_next = len(notifications) > PER_PAGE
    if has_next:
        notifications = notifications[:PER_PAGE]
    has_prev = page > 1
    for notif in notifications:
        notif["icon"] = NOTIFICATION_ICONS.get(notif["notification_type"], "bell")
        notif["type_label"] = NOTIFICATION_TYPE_LABELS.get(
            notif["notification_type"], notif["notification_type"]
        )
        # Format created_at for display (date and time)
        _dt = notif.get("created_at")
        if hasattr(_dt, "strftime"):
            notif["created_at_formatted"] = _dt.strftime("%b %d, %Y at %I:%M %p")
        else:
            try:
                dt = datetime.fromisoformat(str(_dt).replace("Z", "+00:00"))
                notif["created_at_formatted"] = dt.strftime("%b %d, %Y at %I:%M %p")
            except (ValueError, TypeError):
                notif["created_at_formatted"] = str(_dt)[:16] if _dt else ""
    _humanize_notification_copy(notifications, getattr(current_user, "role", None))
    unread_count = count_unread(current_user.id)
    return render_template(
        "notifications/index.html",
        notifications=notifications,
        page=page,
        has_next=has_next,
        has_prev=has_prev,
        unread_count=unread_count,
    )
