# Skill: Migration Safety

## Goal
Safely add, evolve, or constrain database schema columns without causing downtime, data loss, or breaking running instances.

## When to Use
- Adding a new column to an existing model.
- Making a nullable column required.
- Adding a foreign key relationship.
- Removing a column (soft-delete approach required first).
- Changing a column's type.

## Governing Principle
**Additive only, never destructive in one step.** Every migration must be safe for the currently-running application instance. Forward and backward compatibility must be considered.

## Prerequisites
- `.venv` activated: `source .venv/bin/activate`.
- Confirm the database is reachable: `flask shell` → `db.engine.connect()`.
- Understand TrueOps schema propagation: `db.create_all()` runs at factory startup, automatically handling additive changes.

## Exact Workflow Steps

### 1. Determine the Change Type

| Change Type | Safe? | Strategy |
|-------------|-------|---------|
| Add nullable column | ✅ Safe | Add to model — `db.create_all()` handles it |
| Add column with server default | ✅ Safe | Add to model with `server_default=` |
| Add NOT NULL column | ⚠️ Needs plan | Add nullable first, populate, then constrain |
| Add foreign key | ✅ Safe (nullable) | Add as nullable FK column first |
| Remove column | ❌ Two-step | Soft-delete then drop in next release |
| Rename column | ❌ Two-step | Add new column, migrate data, remove old |
| Change column type | ❌ Risky | Requires explicit migration script |

### 2. Adding a New Nullable Column (Standard Case)

**Step 1: Add to `app_db/models.py`**
```python
class ChangeRequest(db.Model):
    # Existing columns
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    
    # New column — nullable is REQUIRED for safe additive migration
    priority = db.Column(db.String(50), nullable=True)
```

**Step 2: Add helper logic in `app_db/<feature>.py`**
```python
def create_change_request(title, priority=None, ...):
    cr = ChangeRequest(title=title, priority=priority, ...)
    db.session.add(cr)
    db.session.commit()
    return cr
```

**Step 3: Update the route in `flask_app/routes/<feature>.py`**
```python
priority = request.form.get("priority", "").strip() or None
create_change_request(title=title, priority=priority, ...)
```

**Step 4: Update templates if needed**
```html
<select name="priority">
  <option value="">-- No Priority --</option>
  <option value="low">Low</option>
  <option value="high">High</option>
</select>
```

**Step 5: Restart the app** — `db.create_all()` at startup adds the column automatically.

### 3. Adding a NOT NULL Column (Two-Step)

**Phase 1 — Add as nullable, deploy:**
```python
new_field = db.Column(db.String(100), nullable=True)  # Phase 1
```

**Phase 2 — After populating all existing rows:**
```python
new_field = db.Column(db.String(100), nullable=False)  # Phase 2
```
Do NOT combine into one step. `db.create_all()` does not modify existing constraints.

### 4. Removing a Column (Soft-Delete Approach)

TrueOps does NOT use Alembic by default for DDL. Column removal requires:

**Phase 1 — Deprecate in code (deploy):**
- Remove all reads/writes to the column in routes and helpers.
- Leave the column in the model with a deprecation comment.
- Redeploy.

**Phase 2 — Remove from model (future release):**
- Remove the column from `app_db/models.py`.
- Write a migration script in `migration/` to `ALTER TABLE DROP COLUMN`.
- Execute the script manually against production after full deployment of Phase 1.

### 5. Adding a Foreign Key Column

```python
# Safe: nullable FK column
organization_id = db.Column(db.Integer, db.ForeignKey("organizations.id"), nullable=True)
organization = db.relationship("Organization", backref="my_entities", lazy="select")
```

**For enforced FK (every row must have a value):**
1. Add as nullable FK first.
2. Populate all existing rows.
3. Enforce NOT NULL in Phase 2.

### 6. Test After Schema Change

```python
def test_new_column_is_accessible():
    """Model column can be set, persisted, and retrieved."""
    # Uses in-memory or test DB fixture
    cr = ChangeRequest(title="Test", priority="high")
    # Verify the model accepts the new field without error
    assert cr.priority == "high"
```

Verify the app starts without error:
```bash
python3 -m compileall -q app_db flask_app flask_server.py scripts
pytest tests/ -v
```

### 7. Verify Schema Propagation

After restarting the app:
```python
# Flask shell
from flask_app import create_app
from flask_app.extensions import db
app = create_app()
with app.app_context():
    from sqlalchemy import inspect
    inspector = inspect(db.engine)
    cols = [c["name"] for c in inspector.get_columns("your_table")]
    print(cols)  # New column should appear
```

## Repository-Specific Notes

- `db.create_all()` runs in `create_app()` via `flask_app/__init__.py`.
- Adding a nullable column to `app_db/models.py` is the **only** step needed for the column to be created on next startup.
- There is no Alembic migration runner unless explicitly set up. Schema changes are additive and automatic.
- `organizations` table has a NOT NULL constraint enforced via `enforce_organization_not_null()` at startup. All new user-related tables should respect this.

## Safe Schema Change Checklist

- [ ] New column is nullable (unless explicit plan for NOT NULL).
- [ ] Model updated in `app_db/models.py`.
- [ ] Helper function updated in `app_db/<feature>.py`.
- [ ] Route updated in `flask_app/routes/<feature>.py`.
- [ ] Template updated if user-facing.
- [ ] No existing tests broken.
- [ ] App starts without error.
- [ ] New column visible in DB schema after restart.

## Done Criteria

- [ ] Change is additive — no existing data can be corrupted.
- [ ] Model is updated.
- [ ] Helper and route are updated.
- [ ] `pytest tests/ -v` passes.
- [ ] App starts and `db.create_all()` succeeds without error.
- [ ] No hardcoded SQL with column names outside parameterized helpers.
