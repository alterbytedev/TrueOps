# Skill: Performance Hotspot

## Goal
Diagnose and fix slow routes or queries in TrueOps using systematic profiling, N+1 query detection, and targeted optimization — without breaking existing behavior.

## When to Use
- A route is noticeably slow (>500ms) in development or production.
- A list or index page slows down as data grows.
- DB query count balloons for a single request.
- A Streamlit analytics page takes too long to load.

## Governing Principle
**Measure before optimizing.** Never assume where the bottleneck is. Instrument first, optimize second, verify third.

## Prerequisites
- `.venv` activated: `source .venv/bin/activate`.
- Access to Flask development logs (DEBUG level).
- Ability to run the slow endpoint locally.

## Step 1: Instrument the Slow Route

Add timing instrumentation temporarily:

```python
import time

@bp.route("/service-desk")
@login_required
def index():
    t0 = time.perf_counter()
    tickets = get_all_tickets(...)
    t1 = time.perf_counter()
    current_app.logger.debug("get_all_tickets: %.3fs", t1 - t0)
    return render_template("service_desk/list.html", tickets=tickets)
```

Identify which helper call is slow. Then go deeper into that helper.

## Step 2: Detect N+1 Queries

An N+1 occurs when a query fetches N rows, then makes 1 additional query per row (e.g., loading a related object in a loop).

**Symptom:**
```python
# BAD — N+1 query pattern
tickets = db.session.query(Ticket).all()
for ticket in tickets:
    print(ticket.assignee.name)  # Fires a separate SELECT per ticket
```

**Fix — Eager load the relationship:**
```python
# GOOD — single JOIN query
from sqlalchemy.orm import joinedload

tickets = (
    db.session.query(Ticket)
    .options(joinedload(Ticket.assignee))
    .all()
)
```

**Alternative fix — Use `selectinload` for large result sets:**
```python
from sqlalchemy.orm import selectinload

tickets = (
    db.session.query(Ticket)
    .options(selectinload(Ticket.comments))
    .all()
)
```

## Step 3: Replace ORM Query with Raw SQL for Heavy Aggregations

When ORM is too slow for reporting or aggregation:

```python
# GOOD — raw SQL via app_db/engine.py for complex aggregation
from app_db.engine import get_sql_engine

def get_ticket_stats_by_status():
    engine = get_sql_engine()
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT status, COUNT(*) as count
            FROM service_desk_tickets
            GROUP BY status
            ORDER BY count DESC
        """))
        return [{"status": row.status, "count": row.count} for row in result]
```

Only use raw SQL for:
- Complex aggregations (GROUP BY, window functions).
- Cross-table reporting queries.
- Queries where ORM generates inefficient SQL (verify with `str(query)`).

Always use parameterized queries — never f-string SQL.

## Step 4: Add a Database Index

For slow lookups on filtered columns:

```python
# In app_db/models.py — add index to a frequently-filtered column
class ServiceDeskTicket(db.Model):
    __tablename__ = "service_desk_tickets"
    
    id = db.Column(db.Integer, primary_key=True)
    status = db.Column(db.String(50), nullable=False, index=True)  # Add index=True
    assigned_to = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
```

`index=True` creates a B-tree index. `db.create_all()` will add the index on next startup if it doesn't exist.

**When to add an index:**
- A column is used in WHERE clauses frequently.
- A foreign key column used for joins.
- A timestamp column used for ordering.

## Step 5: Check Query Count in Flask Shell

Before optimizing, count queries for a specific operation:

```python
# Flask shell
from flask_app import create_app
from flask_app.extensions import db
from sqlalchemy import event

app = create_app()
query_count = [0]

@event.listens_for(db.engine, "before_cursor_execute")
def count_queries(conn, cursor, statement, parameters, context, executemany):
    query_count[0] += 1

with app.app_context():
    from app_db.service_desk import get_all_tickets
    tickets = get_all_tickets()
    print(f"Query count: {query_count[0]}")
```

Acceptable: 1-5 queries for a list page. Concern: >20 queries for a single request.

## Step 6: Streamlit Page Optimization

For slow Streamlit analytics pages in `streamlit_pages/`:

```python
# Use @st.cache_data to cache heavy DB queries
import streamlit as st

@st.cache_data(ttl=300)  # Cache for 5 minutes
def load_ticket_summary():
    from app_db.service_desk import get_ticket_stats_by_status
    return get_ticket_stats_by_status()

data = load_ticket_summary()
```

Only cache read-only, non-sensitive aggregations. Do not cache user-specific data with a shared cache key.

## Step 7: Verify No Behavior Change

```bash
pytest tests/ -v
ruff check .
ruff format . --check
python3 -m compileall -q app_db flask_app flask_server.py scripts
```

Remove all temporary timing instrumentation (`time.perf_counter()`, temporary debug log lines) before finalizing.

## Repository Performance Hotspot Map

| Area | Known Slow Pattern |
|------|------------------|
| Service desk list page | Eager load `assignee` and `organization` |
| Change management list | Eager load `created_by`, `approvals`, `comments` count |
| Admin user list | Eager load `organization` |
| Notifications panel | HTMX fragment — limit to 20 recent notifications |
| Streamlit analytics | Use `@st.cache_data` with TTL |
| Shift scheduler stats | Use raw SQL aggregation, not ORM loop |

## Done Criteria

- [ ] Bottleneck identified by measurement, not assumption.
- [ ] N+1 queries eliminated with eager loading or raw SQL.
- [ ] Index added if filtering/joining on unindexed columns.
- [ ] Temporary instrumentation removed.
- [ ] `pytest tests/ -v` passes — no behavior change.
- [ ] Route response time is measurably improved.
- [ ] No raw f-string SQL introduced (all parameterized).
