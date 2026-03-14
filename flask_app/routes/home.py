from flask import Blueprint, render_template
from flask_login import current_user, login_required
from app_db import (
    get_upcoming_events,
    count_open_tickets_assigned_to,
    count_pending_approvals_for,
    get_next_scheduled_change,
    count_my_change_requests,
    count_my_open_tickets,
    count_unassigned_open_tickets,
)

bp = Blueprint("home", __name__)


@bp.route("/")
@login_required
def index():
    upcoming_events = get_upcoming_events(limit=10)
    
    # Dashboard stats for the current user
    my_open_tickets = count_open_tickets_assigned_to(current_user.id)
    pending_approvals_count, pending_approvals_link_status = count_pending_approvals_for(current_user)
    next_scheduled_change = get_next_scheduled_change()
    my_change_requests_count = count_my_change_requests(current_user.id)
    unassigned_open_tickets = count_unassigned_open_tickets()
    
    # For requestors (who might not be staff)
    my_requested_tickets = count_my_open_tickets(current_user.id)

    return render_template(
        "home.html", 
        upcoming_events=upcoming_events,
        my_open_tickets=my_open_tickets,
        pending_approvals_count=pending_approvals_count,
        pending_approvals_link_status=pending_approvals_link_status,
        next_scheduled_change=next_scheduled_change,
        my_change_requests_count=my_change_requests_count,
        my_requested_tickets=my_requested_tickets,
        unassigned_open_tickets=unassigned_open_tickets,
    )
