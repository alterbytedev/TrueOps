from datetime import datetime, timezone
from sqlalchemy import or_
from app_db.base import db
from app_db.models import ChangeRequest, ServiceDeskTicket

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
            'title': cr.title,
            'meta': f"{cr.execute_at.strftime('%H:%M')} · Change approvals",
            'id': cr.id,
            'source_type': 'change'
        })
        
    for sd in requests:
        events.append({
            'date': sd.due_at,
            'date_str': sd.due_at.strftime('%b %d'),
            'title': sd.title,
            'meta': f"{sd.due_at.strftime('%H:%M')} · {sd.category or 'Service Request'}",
            'id': sd.id,
            'source_type': 'service_request'
        })
    
    # Merge and sort by date
    events.sort(key=lambda x: x['date'])
    
    return events[:limit]
