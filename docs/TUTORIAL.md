# Tutorial — Add Your First Feature

This tutorial walks you through building a real, working feature from scratch. By the end you will have added:

1. A simple protected Flask page
2. A full CRUD feature with a database table
3. A Streamlit dashboard page
4. Tests for the new code

No prior Flask or Streamlit experience required. Every code block is copy-paste ready.

**Estimated time:** 30–60 minutes.

---

## Prerequisites

- The app is running locally (see [README.md Quick Start](../README.md#quick-start-development)).
- You can log in and see the home page.
- You have a terminal open in the project root.

---

## Part 1 — A Simple Protected Flask Page

We will add a `/notes` page visible to all logged-in users.

### What you will create

| File | Purpose |
|------|---------|
| `flask_app/routes/notes.py` | Blueprint with the route |
| `templates/notes/index.html` | HTML page |
| `flask_app/__init__.py` | Register the blueprint (edit) |
| `templates/base.html` | Add nav link (edit) |

### Step 1 — Create the blueprint

Create a new file `flask_app/routes/notes.py`:

```python
from flask import Blueprint, render_template
from flask_login import login_required

bp = Blueprint("notes", __name__)


@bp.route("/notes")
@login_required
def notes_page():
    return render_template("notes/index.html")
```

**Why `@login_required`?** It redirects unauthenticated visitors to `/login` automatically.

### Step 2 — Create the template

Create the folder and file `templates/notes/index.html`:

```html
{% extends "base.html" %}

{% block title %}Notes{% endblock %}
{% block body_class %}content-top{% endblock %}

{% block content %}
<div class="container page-content-full">
    <div class="crud-header">
        <h1>Notes</h1>
        <p class="subtitle">A place for your notes.</p>
    </div>
    <div class="crud-panel">
        <p>Hello, <strong>{{ current_user.username }}</strong>! This is your notes page.</p>
    </div>
</div>
{% endblock %}
```

**What `{% extends "base.html" %}` does:** Wraps your content in the standard page layout (navbar, flash messages, footer).

### Step 3 — Register the blueprint

Edit `flask_app/__init__.py`. Add **two** things:

**3a) Import** (with the other blueprint imports near the top):

```python
from flask_app.routes.notes import bp as notes_bp
```

**3b) Register** (inside `create_app()`, with the other `register_blueprint` calls):

```python
app.register_blueprint(notes_bp)
```

> **Common mistake:** If you only add `register_blueprint` but forget the import, you'll get `NameError: name 'notes_bp' is not defined`.

### Step 4 — Add a nav link

Edit `templates/base.html`. Find the `{% if current_user.is_authenticated %}` block and add your link:

```html
<a href="{{ url_for('notes.notes_page') }}">Notes</a>
```

### Step 5 — Test it

1. Restart the app: `python3 run.py`
2. Log in and click **Notes** in the nav bar
3. You should see your new page

---

## Part 2 — A Full CRUD Feature

We will build a "Notes" feature where users can create, edit, and delete text notes stored in PostgreSQL.

### What you will create

| File | Purpose |
|------|---------|
| `app_db/notes.py` | DB table creation + queries |
| `flask_app/routes/notes.py` | Extended blueprint with CRUD routes |
| `templates/notes/index.html` | Updated template with table + form |

### Step 1 — Create the database helper

Create `app_db/notes.py`:

```python
"""Database helpers for the notes feature."""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app_db.engine import get_sql_engine


def ensure_notes_table() -> None:
    """Create the notes table if it does not already exist."""
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    id          SERIAL PRIMARY KEY,
                    title       VARCHAR(200) NOT NULL,
                    content     TEXT,
                    created_by  INTEGER NOT NULL,
                    created_at  TIMESTAMPTZ DEFAULT NOW()
                )
                """
            )
        )


def list_notes(user_id: int) -> list:
    """Return all notes for a given user."""
    with get_sql_engine().connect() as conn:
        return conn.execute(
            text(
                "SELECT id, title, content, created_at "
                "FROM notes WHERE created_by = :uid ORDER BY id DESC"
            ),
            {"uid": user_id},
        ).mappings().all()


def create_note(user_id: int, title: str, content: str) -> None:
    """Insert a new note."""
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                "INSERT INTO notes (title, content, created_by) "
                "VALUES (:title, :content, :uid)"
            ),
            {"title": title, "content": content, "uid": user_id},
        )


def update_note(note_id: int, user_id: int, title: str, content: str) -> bool:
    """Update a note. Returns True if a row was updated."""
    with get_sql_engine().begin() as conn:
        result = conn.execute(
            text(
                "UPDATE notes SET title = :title, content = :content "
                "WHERE id = :id AND created_by = :uid"
            ),
            {"title": title, "content": content, "id": note_id, "uid": user_id},
        )
        return result.rowcount > 0


def delete_note(note_id: int, user_id: int) -> bool:
    """Delete a note owned by user_id. Returns True if deleted."""
    with get_sql_engine().begin() as conn:
        result = conn.execute(
            text("DELETE FROM notes WHERE id = :id AND created_by = :uid"),
            {"id": note_id, "uid": user_id},
        )
        return result.rowcount > 0
```

### Step 2 — Update the blueprint

Replace `flask_app/routes/notes.py` with the full CRUD version:

```python
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import SQLAlchemyError

from app_db.notes import (
    create_note,
    delete_note,
    ensure_notes_table,
    list_notes,
    update_note,
)

bp = Blueprint("notes", __name__)


@bp.route("/notes")
@login_required
def notes_page():
    ensure_notes_table()
    notes = list_notes(current_user.id)
    return render_template("notes/index.html", notes=notes)


@bp.route("/notes/create", methods=["POST"])
@login_required
def notes_create():
    title = (request.form.get("title") or "").strip()
    content = (request.form.get("content") or "").strip()
    if not title:
        flash("Title is required.")
        return redirect(url_for("notes.notes_page"))
    try:
        create_note(current_user.id, title, content)
        flash("Note created.")
    except SQLAlchemyError as exc:
        flash(f"Error: {exc}")
    return redirect(url_for("notes.notes_page"))


@bp.route("/notes/edit/<int:note_id>", methods=["POST"])
@login_required
def notes_edit(note_id):
    title = (request.form.get("title") or "").strip()
    content = (request.form.get("content") or "").strip()
    if not title:
        flash("Title is required.")
        return redirect(url_for("notes.notes_page"))
    updated = update_note(note_id, current_user.id, title, content)
    flash("Note updated." if updated else "Note not found.")
    return redirect(url_for("notes.notes_page"))


@bp.route("/notes/delete/<int:note_id>", methods=["POST"])
@login_required
def notes_delete(note_id):
    deleted = delete_note(note_id, current_user.id)
    flash("Note deleted." if deleted else "Note not found.")
    return redirect(url_for("notes.notes_page"))
```

### Step 3 — Update the template

Replace `templates/notes/index.html`:

```html
{% extends "base.html" %}
{% block title %}Notes{% endblock %}
{% block body_class %}content-top{% endblock %}

{% block content %}
<div class="container page-content-full">
    <div class="crud-header">
        <div>
            <h1>My Notes</h1>
            <p class="subtitle">Personal notes for {{ current_user.username }}</p>
        </div>
    </div>

    <div class="d-flex gap-4" style="align-items: flex-start; flex-wrap: wrap;">

        <!-- Note list -->
        <div class="crud-panel" style="flex: 2; min-width: 300px;">
            <h3 class="crud-panel-title">Notes</h3>
            <div class="crud-table-wrapper">
                <table class="crud-table">
                    <thead>
                        <tr>
                            <th>Title</th>
                            <th>Content</th>
                            <th>Created</th>
                            <th>Actions</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for note in notes %}
                        <tr>
                            <td>{{ note.title }}</td>
                            <td class="text-muted small">{{ note.content or '—' }}</td>
                            <td class="small text-muted">{{ note.created_at.strftime('%Y-%m-%d') if note.created_at else '' }}</td>
                            <td>
                                <div class="actions">
                                    <button class="action-btn note-edit-btn"
                                        data-id="{{ note.id }}"
                                        data-title="{{ note.title | e }}"
                                        data-content="{{ note.content | e }}">Edit</button>
                                    <form method="POST" action="{{ url_for('notes.notes_delete', note_id=note.id) }}" style="display:inline">
                                        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                                        <button type="submit" class="action-btn btn-delete">Delete</button>
                                    </form>
                                </div>
                            </td>
                        </tr>
                        {% else %}
                        <tr><td colspan="4" class="text-muted text-center">No notes yet.</td></tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>

        <!-- Create / Edit form -->
        <div class="crud-panel form-compact" style="flex: 1; min-width: 260px;">
            <h3 class="crud-panel-title" id="form-heading">New Note</h3>
            <form id="note-form" method="POST" action="{{ url_for('notes.notes_create') }}">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <input type="hidden" name="note_id" id="note-id" value="">
                <div class="form-group">
                    <label class="form-label" for="note-title">Title</label>
                    <input class="form-control" type="text" name="title" id="note-title" required placeholder="Note title">
                </div>
                <div class="form-group">
                    <label class="form-label" for="note-content">Content</label>
                    <textarea class="form-control" name="content" id="note-content" rows="4" placeholder="Write something..."></textarea>
                </div>
                <div class="d-flex gap-2">
                    <button type="submit" class="btn btn-primary">Save</button>
                    <button type="button" class="btn btn-secondary w-auto" id="note-cancel" style="display:none">Cancel</button>
                </div>
            </form>
        </div>
    </div>
</div>

<script>
    document.querySelectorAll('.note-edit-btn').forEach(function(btn) {
        btn.addEventListener('click', function() {
            var id = btn.getAttribute('data-id');
            var title = btn.getAttribute('data-title');
            var content = btn.getAttribute('data-content');

            document.getElementById('note-title').value = title;
            document.getElementById('note-content').value = content;
            document.getElementById('note-id').value = id;
            document.getElementById('note-form').action = '/notes/edit/' + id;
            document.getElementById('form-heading').textContent = 'Edit Note';
            document.getElementById('note-cancel').style.display = '';
        });
    });

    document.getElementById('note-cancel').addEventListener('click', function() {
        document.getElementById('note-form').reset();
        document.getElementById('note-form').action = '{{ url_for("notes.notes_create") }}';
        document.getElementById('form-heading').textContent = 'New Note';
        document.getElementById('note-cancel').style.display = 'none';
    });
</script>
{% endblock %}
```

### Step 4 — Test it

1. Restart: `python3 run.py`
2. Log in, click **Notes** in the nav
3. Create a note, edit it, delete it — all should work

---

## Part 3 — A Streamlit Dashboard Page

We will add a Streamlit page that shows a bar chart of your note count per day.

### Step 1 — Create the page module

Create `streamlit_pages/my_notes_chart.py`:

```python
import pandas as pd
import streamlit as st

from app_db import get_sql_engine
from sqlalchemy import text

st.title("Notes Activity")
st.write("Bar chart showing how many notes you've created per day.")


@st.cache_data(ttl=60)
def load_note_counts():
    try:
        with get_sql_engine().connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT created_at::date AS day, COUNT(*) AS note_count "
                    "FROM notes GROUP BY day ORDER BY day DESC LIMIT 30"
                )
            ).mappings().all()
        return pd.DataFrame(rows)
    except Exception as exc:
        st.error(f"Could not load data: {exc}")
        return pd.DataFrame()


df = load_note_counts()

if df.empty:
    st.info("No notes found. Create some notes in the Flask app first.")
else:
    st.bar_chart(df.set_index("day")["note_count"])
    st.dataframe(df, use_container_width=True)
```

### Step 2 — Register the page in streamlit_app.py

Edit `streamlit_app.py`:

**2a) Add the page definition** (with the other `st.Page(...)` lines):

```python
notes_chart_page = st.Page(
    "streamlit_pages/my_notes_chart.py",
    title="Notes Activity",
    icon=":material/bar_chart:",
)
```

**2b) Add it to the navigation** inside `st.navigation({...})`:

```python
pg = st.navigation(
    {
        "Main Menu": [home_page, notes_chart_page],   # ← added here
        "Example": [...],
    }
)
```

### Step 3 — Verify

1. Restart: `python3 run.py`
2. Log in and open the Streamlit dashboard (home page → Dashboard card)
3. "Notes Activity" should appear in the sidebar under "Main Menu"
4. Create some notes in the Flask app and refresh the chart

---

## Part 4 — Tests for the New Feature

### Unit test for the DB helpers

Create `tests/unit/test_notes.py`:

```python
"""Unit tests for the notes DB helpers (no Flask app needed)."""

import pytest

from app_db.notes import ensure_notes_table


def test_ensure_notes_table_does_not_raise(app_context):
    """Calling ensure_notes_table() twice should be idempotent."""
    ensure_notes_table()
    ensure_notes_table()  # second call is a no-op
```

### Integration test for the routes

Create `tests/integration/test_notes.py`:

```python
"""Integration tests for the notes blueprint."""


def test_notes_page_requires_login(client):
    resp = client.get("/notes", follow_redirects=False)
    assert resp.status_code == 302  # redirected to /login


def test_notes_page_accessible_when_logged_in(logged_in_admin_client):
    resp = logged_in_admin_client.get("/notes")
    assert resp.status_code == 200
    assert b"Notes" in resp.data


def test_create_note_requires_title(logged_in_admin_client):
    resp = logged_in_admin_client.post(
        "/notes/create",
        data={"title": "", "content": "some content"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"required" in resp.data.lower() or b"Title" in resp.data
```

### Run the tests

```bash
pytest tests/unit/test_notes.py tests/integration/test_notes.py -v
```

---

## What's Next?

- **Add role restrictions**: Use `@role_required("editor", "admin")` on any route — see [FRAMEWORK_REFERENCE.md §17](FRAMEWORK_REFERENCE.md#17-using-the-role_required-decorator).
- **Protect the nav link**: Wrap it in `{% if current_user.role in ['editor', 'admin'] %}`.
- **Add audit logging**: Call `log_audit(action="note.create", ...)` in your route after saving.
- **Connect Streamlit to real data**: Move DB helpers to `app_db/` and import them in Streamlit pages.
- **Strip the demo features**: Follow [CLEAN_FRAMEWORK.md](CLEAN_FRAMEWORK.md) to remove the example CRUD, docs, and Streamlit examples.
- **Deploy**: Follow [DEPLOYMENT.md](DEPLOYMENT.md) for production setup.
