# Pattern: Notification Dispatch Workflow

## When to Use
When a user action in one part of the system should create an in-app notification for one or more other users. Examples: ticket assigned, change request approved, comment added, SLA breach detected.

## Required Files

| File | Role |
|------|------|
| `app_db/notifications.py` | `NOTIFICATION_TYPES`, `dispatch_notifications()` |
| `app_db/<feature>.py` | Call site for dispatch |
| `flask_app/routes/<feature>.py` | Route that triggers the event |
| `tests/unit/test_<feature>_notifications.py` | Unit tests for dispatch logic |

## Safest Insertion Points

- Adding a new notification type: extend `NOTIFICATION_TYPES`, `NOTIFICATION_TYPE_LABELS`, `NOTIFICATION_ICONS` in `app_db/notifications.py`.
- Calling dispatch: inside `app_db/<feature>.py` helper function that performs the triggering mutation, or directly in the route handler if the notification is request-context-only.

## Critical Rule: Request Context

Notification dispatch must happen **inside the same Flask request context** that triggers the event. Do NOT dispatch notifications in background threads or deferred tasks — the current architecture is synchronous.

## Step-by-Step Implementation

### Step 1: Define the Notification Type

In `app_db/notifications.py`:

```python
# Add to NOTIFICATION_TYPES set
NOTIFICATION_TYPES = {
    ...,
    "my_feature_event",          # <-- new type
}

# Add to NOTIFICATION_TYPE_LABELS dict
NOTIFICATION_TYPE_LABELS = {
    ...,
    "my_feature_event": "Something happened in <feature>",
}

# Add to NOTIFICATION_ICONS dict
NOTIFICATION_ICONS = {
    ...,
    "my_feature_event": "bell",  # Lucide icon name
}
```

### Step 2: Dispatch Notifications

```python
from app_db.notifications import dispatch_notifications

def assign_ticket(ticket_id: int, assignee_id: int, assigned_by_id: int) -> None:
    """Assign a ticket to an operator and notify them."""
    ticket = get_ticket_by_id(ticket_id)
    if ticket is None:
        return
    ticket.assigned_to = assignee_id
    db.session.commit()

    # Dispatch notification to the assignee
    dispatch_notifications(
        user_ids=[assignee_id],
        notification_type="assignment_ticket",
        title="You've been assigned to a ticket",
        body=f"Ticket #{ticket.id}: {ticket.title}",
        link_url=f"/service-desk/{ticket.id}",
        source_type="ticket",
        source_id=ticket.id,
    )
```

### Step 3: Notify Multiple Recipients

```python
from app_db.models import User

def _get_admin_user_ids() -> list[int]:
    """Return IDs of all active admin users."""
    return [
        u.id for u in User.query.filter_by(role="admin", status="active").all()
    ]

def notify_admins_of_breach(ticket_id: int, ticket_title: str) -> None:
    admin_ids = _get_admin_user_ids()
    if not admin_ids:
        return
    dispatch_notifications(
        user_ids=admin_ids,
        notification_type="sla_breach_ticket",
        title="SLA breach detected",
        body=f"Ticket #{ticket_id}: {ticket_title} has breached its SLA.",
        link_url=f"/service-desk/{ticket_id}",
        source_type="ticket",
        source_id=ticket_id,
    )
```

### Step 4: Guard for Duplicate Dispatch

Prevent the same notification from being dispatched twice (e.g., on every page load):

```python
def mark_escalated_if_needed(ticket) -> None:
    """Mark escalated and dispatch breach notification once."""
    if ticket.escalated:
        return  # already escalated — do not re-dispatch
    sla_state = compute_sla_state(ticket)
    if sla_state != "breached":
        return
    ticket.escalated = True
    db.session.commit()
    # Notify only after confirming the breach and marking escalated
    notify_admins_of_breach(ticket.id, ticket.title)
```

For more precise deduplication, use a `notified_at` nullable timestamp column:
```python
if ticket.escalated_notified_at is not None:
    return  # already notified
ticket.escalated_notified_at = datetime.now(timezone.utc)
db.session.commit()
notify_admins_of_breach(...)
```

## Meaningful Testing Scope

```python
from unittest.mock import patch

def test_assign_ticket_dispatches_notification():
    with patch("app_db.service_desk.dispatch_notifications") as mock_dispatch:
        assign_ticket(ticket_id=1, assignee_id=5, assigned_by_id=1)
        mock_dispatch.assert_called_once()
        call_args = mock_dispatch.call_args
        assert 5 in call_args.kwargs["user_ids"]
        assert call_args.kwargs["notification_type"] == "assignment_ticket"

def test_mark_escalated_does_not_re_dispatch():
    """If already escalated, dispatch should not be called again."""
    ticket = _make_mock_ticket(escalated=True)
    with patch("app_db.service_desk.dispatch_notifications") as mock_dispatch:
        mark_escalated_if_needed(ticket)
        mock_dispatch.assert_not_called()
```

## Debugging Checkpoints

1. **Notification not appearing:** Check `user_notifications` table — was a row inserted?
2. **Dispatch error breaks the route:** Wrap in `try/except` + log: `logger.error(f"Notification dispatch failed: {e}")`.
3. **Duplicate notifications:** Verify the idempotency guard (e.g., `escalated_notified_at`).
4. **Wrong recipients:** Print/log the `user_ids` list before dispatch during debug session.
5. **Notification type not recognized:** Verify the type string is in `NOTIFICATION_TYPES` set.

## Rollback Path

Notification dispatch is additive. To roll back:
1. Remove the `dispatch_notifications()` call from the helper.
2. Remove the new type from `NOTIFICATION_TYPES`, `NOTIFICATION_TYPE_LABELS`, `NOTIFICATION_ICONS`.
3. Existing notifications in the DB remain (no harm — they're historical records).
4. If a guard column was added: leave it (nullable, no harm) or drop it.

## Common Mistakes

- Dispatching notifications outside a Flask request context → `RuntimeError: working outside of application context`.
- Not defining the type in `NOTIFICATION_TYPES` → notification is silently skipped or raises.
- Dispatching to an empty `user_ids` list → graceful no-op (check `dispatch_notifications` for this guard).
- Not testing the idempotency guard → duplicate notifications on every page load.
- Dispatching in a background thread → race condition with DB session.

## Extension Points

- Add email notification as a secondary dispatch channel alongside in-app.
- Add notification preferences table to allow users to opt out of specific types.
- Add `digest` mode that accumulates notifications within a time window before dispatching.
