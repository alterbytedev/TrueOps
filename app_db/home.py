from datetime import datetime, timezone

from app_db.models import ChangeRequest, Organization, ServiceDeskTicket
from app_db.service_desk import ACTIVE_STATUSES
from app_db.user_roles import (
    can_approve_change_stage1,
    can_approve_change_stage2,
    is_admin,
)


def _customer_scope_org_id(user) -> str | None:
    """Return external customer org_id, or None for staff/unscoped viewing."""
    if not user or not getattr(user, "is_authenticated", False):
        return None
    org_id = getattr(user, "organization_id", None)
    if not org_id:
        return None
    org = Organization.query.get(org_id)
    if org and org.org_type == "external":
        return org_id
    return None


def get_upcoming_events(limit: int = 10, *, viewer_user=None) -> list[dict]:
    """
    Returns merged upcoming events from Change Management and Service Desk.
    Each dict: date_str, title, meta, id, source_type ('change' | 'service_request'), date
    """
    now = datetime.now(timezone.utc)

    scope_org_id = _customer_scope_org_id(viewer_user)

    viewer_role = getattr(viewer_user, "role", None) or "viewer"
    viewer_can_stage1 = can_approve_change_stage1(viewer_role)
    viewer_can_stage2 = can_approve_change_stage2(viewer_role)

    # 1. Change Requests
    # Filters: execute_at >= now, status in ('open', 'approved_first_approval', 'approved_second_approval')
    changes_q = ChangeRequest.query.filter(
        ChangeRequest.execute_at >= now,
        ChangeRequest.status.in_(["open", "approved_first_approval", "approved_second_approval"]),
    )
    if scope_org_id:
        changes_q = changes_q.filter(
            ChangeRequest.organization_id == scope_org_id,
            ChangeRequest.is_customer_visible.is_(True),
        )
    changes = changes_q.order_by(ChangeRequest.execute_at.asc()).limit(limit).all()

    # 2. Service Desk Requests
    # Filters: type == 'request', due_at >= now, status not in ('closed', 'resolved')
    requests_q = ServiceDeskTicket.query.filter(
        ServiceDeskTicket.type == "request",
        ServiceDeskTicket.due_at >= now,
        ~ServiceDeskTicket.status.in_(["closed", "resolved"]),
    )
    if scope_org_id:
        requests_q = requests_q.filter(
            ServiceDeskTicket.organization_id == scope_org_id,
            ServiceDeskTicket.is_customer_visible.is_(True),
        )
    requests = requests_q.order_by(ServiceDeskTicket.due_at.asc()).limit(limit).all()

    events = []

    for cr in changes:
        # Human-friendly approval wording for the dashboard.
        if cr.status == "open":
            stage = 1
            needs_your = viewer_can_stage1
            approval_phrase = (
                f"The ticket {cr.display_id} needs your approval (Stage {stage})"
                if needs_your
                else f"The ticket {cr.display_id} needs approval (Stage {stage})"
            )
        elif cr.status == "approved_first_approval":
            stage = 2
            needs_your = viewer_can_stage2
            approval_phrase = (
                f"The ticket {cr.display_id} needs your approval (Stage {stage})"
                if needs_your
                else f"The ticket {cr.display_id} needs approval (Stage {stage})"
            )
        else:
            # approved_second_approval: approvals done; awaiting completion/close.
            approval_phrase = (
                f"The ticket {cr.display_id} approvals are complete; awaiting completion"
            )

        events.append(
            {
                "date": cr.execute_at,
                "date_str": cr.execute_at.strftime("%b %d"),
                "time_str": cr.execute_at.strftime("%H:%M"),
                "title": cr.title,
                "meta": f"{cr.execute_at.strftime('%H:%M')} · {approval_phrase}",
                "id": cr.id,
                "source_type": "change",
            }
        )

    for sd in requests:
        events.append(
            {
                "date": sd.due_at,
                "date_str": sd.due_at.strftime("%b %d"),
                "time_str": sd.due_at.strftime("%H:%M"),
                "title": sd.title,
                "meta": f"{sd.due_at.strftime('%H:%M')} · {sd.category or 'Service Request'}",
                "id": sd.id,
                "source_type": "service_request",
            }
        )

    # Merge and sort by date
    events.sort(key=lambda x: x["date"])

    result = events[:limit]

    return result


def count_changes_for_status_board(*, viewer_user=None) -> dict:
    """
    Return counts for change statuses used on the home dashboard.
    Returns dict with keys: open, approved_first_approval, approved_second_approval, resolved
    Respects customer org scoping like other helpers.
    """
    scope_org_id = _customer_scope_org_id(viewer_user)

    q = ChangeRequest.query
    if scope_org_id:
        q = q.filter(
            ChangeRequest.organization_id == scope_org_id,
            ChangeRequest.is_customer_visible.is_(True),
        )

    counts = {
        "open": q.filter(ChangeRequest.status == "open").count(),
        "approved_first_approval": q.filter(
            ChangeRequest.status == "approved_first_approval"
        ).count(),
        "approved_second_approval": q.filter(
            ChangeRequest.status == "approved_second_approval"
        ).count(),
        "resolved": q.filter(ChangeRequest.status == "resolved").count(),
    }

    return counts


def count_open_tickets_assigned_to(user_id: int, *, viewer_user=None) -> int:
    """Count open tickets assigned to a specific user."""
    q = ServiceDeskTicket.query.filter(
        ServiceDeskTicket.assignee_id == user_id, ServiceDeskTicket.status.in_(ACTIVE_STATUSES)
    )
    scope_org_id = _customer_scope_org_id(viewer_user)
    if scope_org_id:
        q = q.filter(
            ServiceDeskTicket.organization_id == scope_org_id,
            ServiceDeskTicket.is_customer_visible.is_(True),
        )
    return q.count()


def count_pending_approvals_for(user) -> tuple[int, str | None]:
    """
    Returns (count, link_status) based on user's approval capabilities.
    link_status is the status filter for the change management index.
    """
    if not user or not user.is_authenticated:
        return 0, None

    role = getattr(user, "role", "viewer")
    admin = is_admin(role)
    app1 = can_approve_change_stage1(role)
    app2 = can_approve_change_stage2(role)

    scope_org_id = _customer_scope_org_id(user)

    if admin:
        # Admin sees everything pending
        q = ChangeRequest.query.filter(
            ChangeRequest.status.in_(["open", "approved_first_approval"])
        )
        if scope_org_id:
            q = q.filter(
                ChangeRequest.organization_id == scope_org_id,
                ChangeRequest.is_customer_visible.is_(True),
            )
        count = q.count()
        return count, None

    # If both app1 and app2 roles exist (unlikely in current spec but for safety)
    if app1 and app2:
        q = ChangeRequest.query.filter(
            ChangeRequest.status.in_(["open", "approved_first_approval"])
        )
        if scope_org_id:
            q = q.filter(
                ChangeRequest.organization_id == scope_org_id,
                ChangeRequest.is_customer_visible.is_(True),
            )
        count = q.count()
        return count, None

    if app1:
        q = ChangeRequest.query.filter(ChangeRequest.status == "open")
        if scope_org_id:
            q = q.filter(
                ChangeRequest.organization_id == scope_org_id,
                ChangeRequest.is_customer_visible.is_(True),
            )
        count = q.count()
        return count, "open"

    if app2:
        q = ChangeRequest.query.filter(ChangeRequest.status == "approved_first_approval")
        if scope_org_id:
            q = q.filter(
                ChangeRequest.organization_id == scope_org_id,
                ChangeRequest.is_customer_visible.is_(True),
            )
        count = q.count()
        return count, "approved_first_approval"

    return 0, None


def count_my_change_requests(user_id: int, *, viewer_user=None) -> int:
    """Count in-progress change requests created by the user."""
    q = ChangeRequest.query.filter(
        ChangeRequest.created_by == user_id,
        ChangeRequest.status.in_(["open", "approved_first_approval"]),
    )
    scope_org_id = _customer_scope_org_id(viewer_user)
    if scope_org_id:
        q = q.filter(
            ChangeRequest.organization_id == scope_org_id,
            ChangeRequest.is_customer_visible.is_(True),
        )
    return q.count()


def count_my_open_tickets(user_id: int, *, viewer_user=None) -> int:
    """Count open tickets requested by the user (for requestors)."""
    q = ServiceDeskTicket.query.filter(
        ServiceDeskTicket.requester_id == user_id, ServiceDeskTicket.status.in_(ACTIVE_STATUSES)
    )
    scope_org_id = _customer_scope_org_id(viewer_user)
    if scope_org_id:
        q = q.filter(
            ServiceDeskTicket.organization_id == scope_org_id,
            ServiceDeskTicket.is_customer_visible.is_(True),
        )
    return q.count()


def count_unassigned_open_tickets(*, viewer_user=None) -> int:
    """Count open tickets with no assignee."""
    q = ServiceDeskTicket.query.filter(
        ServiceDeskTicket.assignee_id.is_(None), ServiceDeskTicket.status.in_(ACTIVE_STATUSES)
    )
    scope_org_id = _customer_scope_org_id(viewer_user)
    if scope_org_id:
        q = q.filter(
            ServiceDeskTicket.organization_id == scope_org_id,
            ServiceDeskTicket.is_customer_visible.is_(True),
        )
    return q.count()
