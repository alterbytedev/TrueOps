# Skill: Logging Improvement

## Goal
Add, improve, or correct logging in a specific module to make future debugging faster, without adding noise or breaking behavior.

## When to Use
- A module is hard to debug because it produces no useful log output.
- A critical state transition (ticket status change, user role change, approval) is not logged.
- An exception is being swallowed silently.
- Security-sensitive operations lack audit trails.
- A performance bottleneck produces no timing information.

## Governing Principle
**Log intent and outcomes, not code structure.** Logs should help the on-call engineer understand what happened and why, not recite what the code does line by line.

## Prerequisites
- `.venv` activated: `source .venv/bin/activate`.
- Understand the logging hierarchy: `app.logger` in routes/app context, `logging.getLogger(__name__)` in `app_db/` modules.
- Logging is configured in `flask_app/logging_config.py`.

## Log Level Decision Matrix

| Level | When to Use |
|-------|------------|
| `DEBUG` | Diagnostic data: input values, intermediate results, query parameters. Never in production by default. |
| `INFO` | Significant state transitions: entity created, status changed, user authenticated, assignment made. |
| `WARNING` | Unexpected but handled state: user tried action they're not authorized for, fallback triggered, deprecated path used. |
| `ERROR` | Caught exception with stack trace, operation failed and caller must be notified. |
| `CRITICAL` | Application-breaking failure (DB unreachable, config missing). Rare. |

## Logger Selection

**Inside Flask routes (`flask_app/routes/`):**
```python
from flask import current_app
current_app.logger.info("...")
```
Or import at module level:
```python
import logging
logger = logging.getLogger(__name__)
```

**Inside `app_db/` helpers (outside Flask context):**
```python
import logging
logger = logging.getLogger(__name__)
```

**Never use `print()`.**

## What to Log (Required Log Points)

### 1. Security-Sensitive Mutations
```python
# User created, deleted, role changed
logger.info("User %d role changed from %s to %s by admin %d", user_id, old_role, new_role, admin_id)

# Login / logout
logger.info("User %d logged in from %s", user.id, request.remote_addr)
logger.warning("Failed login attempt for email=%r from %s", email, request.remote_addr)
```

### 2. State Transitions in Business Workflows
```python
# Change Request status change
logger.info("ChangeRequest %d status: %s → %s (by user %d)", cr_id, old_status, new_status, user_id)

# Ticket assignment
logger.info("Ticket %d assigned to user %d by %d", ticket_id, assignee_id, assigner_id)
```

### 3. Caught Exceptions
```python
try:
    result = do_risky_operation(x)
except Exception as exc:
    logger.error("do_risky_operation failed for x=%r: %s", x, exc, exc_info=True)
    raise  # or return error response
```

### 4. Fallback / Degraded Paths
```python
if attachment_path is None:
    logger.warning("Attachment %d has no file path, using legacy fallback", attachment_id)
    attachment_path = _legacy_path(attachment_id)
```

## What NOT to Log

```python
# BAD — describes code, not business state
logger.debug("Entering create_change_request()")
logger.debug("Setting title to: %s", title)
logger.debug("Calling db.session.add()")
logger.debug("Returning cr object")

# BAD — exposes sensitive data
logger.info("User password reset token: %s", token)
logger.info("API key used: %s", api_key)

# BAD — print instead of logger
print(f"ERROR: {e}")
```

## Exact Workflow Steps

### 1. Identify the Logging Gap

Ask: *If this module silently failed, what would I be missing in the logs?*

- Look for `except: pass` or bare `except Exception:` blocks.
- Look for state transitions with no log output.
- Look for security mutations that aren't in the audit log AND application log.

### 2. Add Logger at Module Level

**For `app_db/<feature>.py`:**
```python
import logging

logger = logging.getLogger(__name__)
```

**For `flask_app/routes/<feature>.py`:**
```python
import logging

logger = logging.getLogger(__name__)
```

### 3. Add Log Calls at the Right Points

Follow the level matrix above. Use `%s` style formatting (not f-strings) for deferred evaluation:

```python
# GOOD — uses % formatting
logger.info("Ticket %d created by user %d", ticket.id, current_user.id)

# ACCEPTABLE — f-string (slightly less efficient but fine for INFO+)
logger.info(f"Ticket {ticket.id} created by user {current_user.id}")

# AVOID — % formatting with wrong arg count can raise at runtime
logger.info("Ticket %d created", ticket.id, extra_arg)  # Bad: extra arg
```

### 4. Check for Missing Audit Logging

For security-relevant mutations (user create/update/delete, role change, password change, settings change), verify `log_audit()` is called:

```python
from app_db.audit import log_audit

log_audit(
    action="user_role_changed",
    performed_by=current_user.id,
    target_type="user",
    target_id=user.id,
    detail=f"role changed from {old_role} to {new_role}"
)
```

If `log_audit()` is already called, that covers audit trail. Application-level `logger.info()` is still useful for operational monitoring.

### 5. Verify No Behavior Change

Logging changes are purely additive. Verify:

```bash
pytest tests/ -v
ruff check .
ruff format . --check
python3 -m compileall -q app_db flask_app flask_server.py scripts
```

## Repository-Specific Logging Points

| Area | Should Have |
|------|------------|
| `auth.py` routes | Login success, login failure, password change |
| `change_management.py` | CR created, status changed, approved/rejected, comment added |
| `service_desk.py` | Ticket created, status changed, assigned, resolved |
| `admin.py` | User created, deleted, role changed |
| `app_db/shift_scheduler.py` | Auto-assign triggered, conflict detected |
| `app_db/notifications.py` | Notification dispatch failure |

## Done Criteria

- [ ] Logger instance is defined at module level (not `print()`, not inline `logging.getLogger()`).
- [ ] State transitions and security events log at INFO.
- [ ] Unexpected / fallback conditions log at WARNING.
- [ ] Caught exceptions log at ERROR with `exc_info=True`.
- [ ] No sensitive data (passwords, tokens, secrets) appears in log lines.
- [ ] `pytest tests/ -v` passes (log changes don't break anything).
- [ ] `ruff check .` passes (no `print()` statements remaining).
