"""User notifications routes: list, count, mark as read, and index page."""

from datetime import datetime

from flask import Blueprint, jsonify, make_response, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app_db import (
    count_unread,
    get_notification,
    list_notifications,
    mark_all_as_read,
    mark_as_read,
    NOTIFICATION_ICONS,
    NOTIFICATION_TYPE_LABELS,
)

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
    notifications = list_notifications(current_user.id, limit=limit, offset=offset, unread_only=unread_only)
    for notif in notifications:
        notif["icon"] = NOTIFICATION_ICONS.get(notif["notification_type"], "bell")
        notif["type_label"] = NOTIFICATION_TYPE_LABELS.get(
            notif["notification_type"], notif["notification_type"]
        )
    _format_notification_dates(notifications)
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
    
    notifications = list_notifications(current_user.id, limit=limit, offset=offset, unread_only=unread_only)
    
    # Enrich with icon and type label
    for notif in notifications:
        notif["icon"] = NOTIFICATION_ICONS.get(notif["notification_type"], "bell")
        notif["type_label"] = NOTIFICATION_TYPE_LABELS.get(notif["notification_type"], notif["notification_type"])
    
    unread_count = count_unread(current_user.id)
    
    return jsonify({
        "notifications": notifications,
        "total_unread": unread_count,
    })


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
    unread_count = count_unread(current_user.id)
    return render_template(
        "notifications/index.html",
        notifications=notifications,
        page=page,
        has_next=has_next,
        has_prev=has_prev,
        unread_count=unread_count,
    )
