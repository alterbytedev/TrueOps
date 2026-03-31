# Pattern: HTMX Partial Update (Fragment) Workflow

## When to Use
When a user action should update only a portion of the page without a full reload. Examples: refreshing a list after adding an item, updating a badge count after reading notifications, loading a side panel without navigating.

## Required Files

| File | Role |
|------|------|
| `flask_app/routes/<feature>.py` | Fragment route handler |
| `templates/<feature>/_fragment_<name>.html` | Partial template (no `extends`) |
| `templates/<feature>/page.html` | Parent template with HTMX trigger |
| `static/css/<feature>.css` | Fragment styles (same namespace) |

## Key Principle

HTMX fragment routes return **partial HTML** — no `{% extends "base.html" %}`, no `<html>`, no `<body>`. They're HTML snippets injected into a target element by HTMX.

Fragment routes **must still have `@login_required`** — they are full HTTP endpoints.

## Step-by-Step Implementation

### Step 1: Add the Fragment Route

```python
# flask_app/routes/<feature>.py

@bp.route("/<feature>/fragments/list")
@login_required
@role_required("viewer", "operator", "editor", "admin")
def list_fragment():
    """HTMX fragment: returns the item list as partial HTML."""
    items = list_items()
    return render_template("<feature>/_fragment_list.html", items=items)
```

### Step 2: Write the Fragment Template

`templates/<feature>/_fragment_list.html` (no `extends`):

```html
{# Fragment: item list — rendered into #<feature>-list-target by HTMX #}
{% if items %}
  {% for item in items %}
  <div class="<feature>-item">
    <a href="{{ url_for('<feature>.view', item_id=item.id) }}">
      {{ item.title }}
    </a>
    <span class="badge badge-{{ item.status }}">{{ item.status }}</span>
  </div>
  {% endfor %}
{% else %}
  <p class="crud-panel-empty">No items yet.</p>
{% endif %}
```

### Step 3: Trigger the Fragment from the Parent Template

```html
<!-- Parent template: templates/<feature>/index.html -->

<!-- Container that HTMX will swap into -->
<div id="<feature>-list-target"
     hx-get="{{ url_for('<feature>.list_fragment') }}"
     hx-trigger="load"
     hx-swap="innerHTML"
     hx-indicator="#<feature>-list-spinner">
  <!-- Initial content (rendered server-side on first load) -->
  {% include "<feature>/_fragment_list.html" %}
</div>

<!-- Loading indicator (optional) -->
<div id="<feature>-list-spinner" class="htmx-indicator">
  <i data-lucide="loader" aria-hidden="true"></i> Loading...
</div>

<!-- Trigger refresh after form submit -->
<form hx-post="{{ url_for('<feature>.create') }}"
      hx-target="#<feature>-list-target"
      hx-swap="innerHTML"
      hx-on::after-request="this.reset()">
  <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
  <input type="text" name="title" class="form-control" required>
  <button type="submit" class="btn btn-primary">Add</button>
</form>
```

### Step 4: OOB Swap (Update Two Regions at Once)

When one action should update multiple disconnected UI regions:

```python
@bp.route("/<feature>/create", methods=["POST"])
@login_required
@role_required("editor", "admin")
def create():
    title = request.form.get("title", "").strip()
    if not title:
        return "Title required", 400
    item = create_item(title=title, user_id=current_user.id)
    # Return main list + OOB count badge
    items = list_items()
    count = len(items)
    return render_template("<feature>/_fragment_create_response.html",
                           items=items, count=count)
```

`templates/<feature>/_fragment_create_response.html`:
```html
{# Main target content #}
{% for item in items %}
<div class="<feature>-item">{{ item.title }}</div>
{% endfor %}

{# OOB swap: update count badge in navbar/header #}
<span id="<feature>-count-badge" hx-swap-oob="true">{{ count }}</span>
```

### Step 5: Alpine.js + HTMX Coordination

When Alpine state needs to reset after an HTMX swap:

```html
<div x-data="{ selected: null }"
     @htmx:after-request.camel="selected = null">
  <!-- HTMX-powered list -->
  <div hx-get="{{ url_for('<feature>.list_fragment') }}"
       hx-trigger="load"
       hx-target="this">
  </div>
</div>
```

## Meaningful Testing Scope

```python
def test_fragment_route_requires_login(client):
    response = client.get("/feature/fragments/list")
    assert response.status_code == 302

def test_fragment_route_returns_partial_html(logged_in_admin_client):
    response = logged_in_admin_client.get("/feature/fragments/list")
    assert response.status_code == 200
    # Fragment should NOT contain full page shell
    assert b"<!DOCTYPE html>" not in response.data
    assert b"<html" not in response.data
```

## Debugging Checkpoints

1. **Fragment returns full page:** Template uses `{% extends "base.html" %}` — fragment templates must NOT extend.
2. **Target not updated:** Check `hx-target` CSS selector matches the element's `id`.
3. **HTMX request not firing:** Check browser network tab for the HTMX request; verify `hx-trigger` value.
4. **CSRF 400 on hx-post:** Add `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">` to the form.
5. **OOB swap not working:** Verify `hx-swap-oob="true"` on the OOB element id matches exactly.
6. **Alpine state not resetting:** Check `@htmx:after-request.camel` listener is on the correct x-data root.

## Rollback Path

All HTMX fragments are additive. Rollback:
1. Remove the fragment route from the blueprint.
2. Replace the `hx-get` trigger in the parent template with a static server-rendered include.
3. No DB changes required.

## Common Mistakes

- Fragment template using `{% extends "base.html" %}` → returns full page instead of partial.
- Missing CSRF token on `hx-post` forms → 400 error.
- Fragment route missing `@login_required` → unauthenticated access to partial data.
- OOB element `id` not matching the `hx-swap-oob` target → silent no-op.
- Using `hx-swap="outerHTML"` when `innerHTML` is intended → replaces the container element.

## Extension Points

- Use `hx-boost` on navigation links for SPA-like page transitions.
- Use `hx-push-url` on fragment loads to update the browser URL without a full reload.
- Use `hx-indicator` for loading spinners on slow fragment loads.
- Use `hx-trigger="every 30s"` for auto-refreshing status panels.
