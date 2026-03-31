# Pattern: Data Model Evolution (Safe Schema Change)

## When to Use
When adding new columns, new feature-scoped tables, or evolving an existing ORM model. This pattern covers safe, additive schema changes that do not require downtime.

## Required Files

| File | Role |
|------|------|
| `app_db/models.py` | ORM model column additions |
| `app_db/<feature>.py` | Feature-scoped table creation + `ensure_*` functions |
| `flask_app/__init__.py` | `ensure_*` function registration (for raw SQL tables) |
| `tests/unit/test_models.py` | Model attribute tests (if needed) |

## Safest Insertion Points

- New nullable column on existing ORM model: `app_db/models.py` → picked up by `db.create_all()` on restart.
- New feature-scoped table: `app_db/<feature>.py` `ensure_<feature>_tables()` → call from `flask_app/__init__.py`.
- New index: `CREATE INDEX IF NOT EXISTS` inside the `ensure_*` function.

## The Cardinal Rule

**New columns must ALWAYS be nullable** (`nullable=True`).

`db.create_all()` can only ADD columns, not alter them. PostgreSQL will accept a new nullable column without any migration script. A non-nullable column would require a default value and a migration — avoid unless explicitly planned.

## Step-by-Step: Add a Nullable Column to an Existing ORM Model

### Step 1: Identify the Model

```python
# app_db/models.py
class ServiceDeskTicket(db.Model):
    __tablename__ = "service_desk_tickets"
    id: int = db.Column(db.Integer, primary_key=True)
    title: str = db.Column(db.String(200), nullable=False)
    # ... existing columns
```

### Step 2: Add the Nullable Column

```python
# Add AFTER existing columns — never change their position
class ServiceDeskTicket(db.Model):
    __tablename__ = "service_desk_tickets"
    id: int = db.Column(db.Integer, primary_key=True)
    title: str = db.Column(db.String(200), nullable=False)
    # ... existing columns ...
    # New nullable column — picked up by db.create_all() on next restart
    escalated_notified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    custom_field: str | None = db.Column(db.String(100), nullable=True)
```

### Step 3: Restart the App

`db.create_all()` runs in the factory on startup and adds the column automatically.
No migration script needed.

Verify:
```sql
SELECT column_name FROM information_schema.columns
WHERE table_name = 'service_desk_tickets';
```

## Step-by-Step: Add a New Feature-Scoped Table

For tables that are managed via raw SQL (feature-specific, not in core ORM models):

### Step 1: Create `ensure_<feature>_tables()` in `app_db/<feature>.py`

```python
from sqlalchemy import text
from app_db.engine import get_sql_engine

def ensure_my_feature_tables() -> None:
    """Create feature tables if they do not exist."""
    engine = get_sql_engine()
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS my_feature_items (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
                title VARCHAR(200) NOT NULL,
                status VARCHAR(32) NOT NULL DEFAULT 'draft',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                metadata TEXT
            )
        """))
        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_my_feature_items_user_id
            ON my_feature_items (user_id)
        """))
        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_my_feature_items_status
            ON my_feature_items (status)
        """))
```

### Step 2: Register in `flask_app/__init__.py`

```python
from app_db.<feature> import ensure_my_feature_tables

def create_app() -> Flask:
    # ... factory setup ...
    with app.app_context():
        db.create_all()
        ensure_my_feature_tables()   # <-- add here after other ensure_* calls
        # ...
    return app
```

## Step-by-Step: Add Column via Raw SQL (for Non-ORM Tables)

```python
def ensure_new_column_in_feature_table() -> None:
    """Add new_column to my_feature_items if not present."""
    engine = get_sql_engine()
    with engine.begin() as conn:
        conn.execute(text("""
            ALTER TABLE my_feature_items
            ADD COLUMN IF NOT EXISTS new_column TEXT
        """))
```

Register this function alongside the table creation call in `flask_app/__init__.py`.

## Meaningful Testing Scope

```python
def test_ticket_model_has_escalated_notified_at(app_context):
    """Verify the new nullable column exists on the model."""
    from app_db.models import ServiceDeskTicket
    ticket = ServiceDeskTicket()
    ticket.escalated_notified_at = None
    assert ticket.escalated_notified_at is None
```

For raw SQL tables: verify `ensure_*` is idempotent (can be called multiple times without error).

## Debugging Checkpoints

1. **`column does not exist` error:** Model has the column but `db.create_all()` hasn't run — restart the app.
2. **`NOT NULL constraint` on new column:** Column was added as non-nullable — use `nullable=True`.
3. **ensure function fails:** Check `CREATE TABLE IF NOT EXISTS` and `ADD COLUMN IF NOT EXISTS` syntax.
4. **Foreign key violation:** Check that referenced table and column exist before creating the FK.
5. **Index not created:** Check `CREATE INDEX IF NOT EXISTS` — error might be swallowed silently; check logs.

## Rollback Path

### Nullable ORM Column
- Remove from `models.py`.
- Optionally drop column from DB (it's nullable, so no data integrity risk):
  ```sql
  ALTER TABLE <table> DROP COLUMN IF EXISTS <column>;
  ```

### Feature-Scoped Raw SQL Table
- Drop the table (only if no data to preserve):
  ```sql
  DROP TABLE IF EXISTS my_feature_items;
  ```
- Remove `ensure_*` call from `flask_app/__init__.py`.

### Non-Rollbackable Scenarios
- Non-nullable column with existing data: requires a migration plan. Never introduce this without explicit SPEC and data migration script.
- Renamed column: requires old→new migration, code update, then drop old column. Three steps, each requires a deploy.

## Common Mistakes

- Adding a non-nullable column without a default → `db.create_all()` silently fails or errors on existing rows.
- Forgetting to register `ensure_*` function in `flask_app/__init__.py` → table never created.
- Using `db.create_all()` for raw SQL tables → it only manages ORM-backed tables.
- Creating duplicate `ensure_*` functions for the same table → not harmful but confusing.
- Using `CASCADE DELETE` on references without verifying the business logic allows deletion to propagate.

## Extension Points

- For complex schema migrations with data transformation, use `flask_migrate` (Alembic). This is not currently set up in this repo; if needed, add it via a separate SPEC.
- For column renaming: consider keeping old column as deprecated alias (send reads/writes to new column, eventually drop old).
