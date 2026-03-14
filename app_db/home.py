from datetime import datetime, timezone
from sqlalchemy import or_
from app_db.base import db
from app_db.models import ChangeRequest, ServiceDeskTicket
from app_db.user_roles import (
    can_approve_change_stage1,
    can_approve_change_stage2,
    is_admin,
)

def get_upcoming_events(limit: int = 10) -> list[dict]:
    """
    Returns merged upcoming events from Change Management and Service Desk.
    Each dict: date_str, title, meta, id, source_type ('change' | 'service_request'), date
    """
    now = datetime.now(timezone.utc)
    
    # 1. Change Requests
    # Filters: execute_at >= now, status in ('draft', 'approved_approval1', 'ready')
    changes = ChangeRequest.query.filter(
        ChangeRequest.execute_at >= now,
        ChangeRequest.status.in_(['draft', 'approved_approval1', 'ready'])
    ).order_by(ChangeRequest.execute_at.asc()).limit(limit).all()
    
    # 2. Service Desk Requests
    # Filters: type == 'request', due_at >= now, status not in ('closed', 'resolved')
    requests = ServiceDeskTicket.query.filter(
        ServiceDeskTicket.type == 'request',
        ServiceDeskTicket.due_at >= now,
        ~ServiceDeskTicket.status.in_(['closed', 'resolved'])
    ).order_by(ServiceDeskTicket.due_at.asc()).limit(limit).all()
    
    events = []
    
    for cr in changes:
        events.append({
            'date': cr.execute_at,
            'date_str': cr.execute_at.strftime('%b %d'),
            'time_str': cr.execute_at.strftime('%H:%M'),
            'title': cr.title,
            'meta': f"{cr.execute_at.strftime('%H:%M')} · Change approvals",
            'id': cr.id,
            'source_type': 'change'
        })
        
    for sd in requests:
        events.append({
            'date': sd.due_at,
            'date_str': sd.due_at.strftime('%b %d'),
            'time_str': sd.due_at.strftime('%H:%M'),
            'title': sd.title,
            'meta': f"{sd.due_at.strftime('%H:%M')} · {sd.category or 'Service Request'}",
            'id': sd.id,
            'source_type': 'service_request'
        })
    
    # Merge and sort by date
    events.sort(key=lambda x: x['date'])
    
    return events[:limit]

def count_open_tickets_assigned_to(user_id: int) -> int:
    """Count open tickets assigned to a specific user."""
    return ServiceDeskTicket.query.filter(
        ServiceDeskTicket.assignee_id == user_id,
        ServiceDeskTicket.status.in_(['open', 'in_progress', 'pending'])
    ).count()

def count_pending_approvals_for(user) -> tuple[int, str | None]:
    """
    Returns (count, link_status) based on user's approval capabilities.
    link_status is the status filter for the change management index.
    """
    if not user or not user.is_authenticated:
        return 0, None
        
    role = getattr(user, 'role', 'viewer')
    admin = is_admin(role)
    app1 = can_approve_change_stage1(role)
    app2 = can_approve_change_stage2(role)
    
    if admin:
        # Admin sees everything pending
        count = ChangeRequest.query.filter(
            ChangeRequest.status.in_(['draft', 'approved_approval1'])
        ).count()
        return count, None
        
    # If both app1 and app2 roles exist (unlikely in current spec but for safety)
    if app1 and app2:
        count = ChangeRequest.query.filter(
            ChangeRequest.status.in_(['draft', 'approved_approval1'])
        ).count()
        return count, None
        
    if app1:
        count = ChangeRequest.query.filter(ChangeRequest.status == 'draft').count()
        return count, 'draft'
        
    if app2:
        count = ChangeRequest.query.filter(ChangeRequest.status == 'approved_approval1').count()
        return count, 'approved_approval1'
        
    return 0, None

def get_next_scheduled_change() -> dict | None:
    """Get the next scheduled change from upcoming events."""
    events = get_upcoming_events(limit=10)
    for event in events:
        if event['source_type'] == 'change':
            return event
    return None

def count_my_change_requests(user_id: int) -> int:
    """Count in-progress change requests created by the user."""
    return ChangeRequest.query.filter(
        ChangeRequest.created_by == user_id,
        ChangeRequest.status.in_(['draft', 'approved_approval1'])
    ).count()

def count_my_open_tickets(user_id: int) -> int:
    """Count open tickets requested by the user (for requestors)."""
    return ServiceDeskTicket.query.filter(
        ServiceDeskTicket.requester_id == user_id,
        ServiceDeskTicket.status.in_(['open', 'in_progress', 'pending'])
    ).count()

def count_unassigned_open_tickets() -> int:
    """Count open tickets with no assignee."""
    return ServiceDeskTicket.query.filter(
        ServiceDeskTicket.assignee_id.is_(None),
        ServiceDeskTicket.status.in_(['open', 'in_progress', 'pending'])
    ).count()
