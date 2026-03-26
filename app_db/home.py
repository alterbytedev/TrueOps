from datetime import datetime, timezone
from sqlalchemy import or_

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


def get_upcoming_events(limit: int = 15, *, viewer_user=None) -> dict[str, list[dict]]:
    """
    Returns categorized events from Change Management and Service Desk.
    'work': Ready to execute (Fully approved CRs, active SD tickets).
    'pending': Awaiting action (Pending approval CRs).
    """
    now = datetime.now(timezone.utc)
    scope_org_id = _customer_scope_org_id(viewer_user)
    viewer_role = getattr(viewer_user, "role", None) or "viewer"
    viewer_can_stage1 = can_approve_change_stage1(viewer_role)
    viewer_can_stage2 = can_approve_change_stage2(viewer_role)

    # 1. Change Requests
    # status in ('open', 'approved_first_approval', 'approved_second_approval')
    changes_q = ChangeRequest.query.filter(
        ChangeRequest.status.in_(["open", "approved_first_approval", "approved_second_approval"])
    )
    if scope_org_id:
        changes_q = changes_q.filter(
            ChangeRequest.organization_id == scope_org_id,
            ChangeRequest.is_customer_visible.is_(True),
        )
    changes = changes_q.order_by(ChangeRequest.execute_at.asc()).limit(20).all()

    # 2. Service Desk Tickets (Requests only, not closed/resolved)
    requests_q = ServiceDeskTicket.query.filter(
        ServiceDeskTicket.type == "request",
        ~ServiceDeskTicket.status.in_(["closed", "resolved"]),
    )
    if scope_org_id:
        requests_q = requests_q.filter(
            ServiceDeskTicket.organization_id == scope_org_id,
            ServiceDeskTicket.is_customer_visible.is_(True),
        )
    requests = requests_q.order_by(ServiceDeskTicket.due_at.asc()).limit(20).all()

    work_events = []
    pending_events = []

    for cr in changes:
        if cr.status == "open":
            stage = 1
            needs_your = viewer_can_stage1
            phrase = f"Needs Stage {stage} approval"
            if needs_your:
                phrase = f"Awaiting your Stage {stage} approval"
            category = "pending"
        elif cr.status == "approved_first_approval":
            stage = 2
            needs_your = viewer_can_stage2
            phrase = f"Needs Stage {stage} approval"
            if needs_your:
                phrase = f"Awaiting your Stage {stage} approval"
            category = "pending"
        else:
            # approved_second_approval
            phrase = "Approvals done; implement now"
            category = "work"

        exec_dt = cr.execute_at
        e = {
            "date": exec_dt or now,
            "date_str": exec_dt.strftime("%b %d") if exec_dt else "TBD",
            "time_str": exec_dt.strftime("%H:%M") if exec_dt else "",
            "title": f"{cr.display_id}: {cr.title}",
            "meta": phrase,
            "id": cr.id,
            "source_type": "change",
        }
        if category == "work":
            work_events.append(e)
        else:
            pending_events.append(e)

    for sd in requests:
        due_dt = sd.due_at
        work_events.append(
            {
                "date": due_dt or now,
                "date_str": due_dt.strftime("%b %d") if due_dt else "TBD",
                "time_str": due_dt.strftime("%H:%M") if due_dt else "",
                "title": f"{sd.display_number}: {sd.title}",
                "meta": f"Status: {sd.status}",
                "id": sd.id,
                "source_type": "ticket",
            }
        )

    # Sort each list by date
    work_events.sort(key=lambda x: x["date"])
    pending_events.sort(key=lambda x: x["date"])

    return {
        "work": work_events[:limit],
        "pending": pending_events[:limit],
    }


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
        ChangeRequest.status.in_(["open", "approved_first_approval", "approved_second_approval"]),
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
