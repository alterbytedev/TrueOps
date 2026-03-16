"""User notifications routes: list, count, and mark as read."""

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from app_db import (
    count_unread,
    list_notifications,
    mark_all_as_read,
    mark_as_read,
    NOTIFICATION_ICONS,
    NOTIFICATION_TYPE_LABELS,
)

bp = Blueprint("notifications", __name__, url_prefix="/notifications")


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
    Returns JSON: { "count": int }
    """
    count = mark_all_as_read(current_user.id)
    return jsonify({"count": count})
