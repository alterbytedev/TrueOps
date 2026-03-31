# GitHub Copilot Instructions — TrueOps

## Context Files to Read First

Before writing any code, always read:
1. `AGENTS.md` — engineering principles, security rules, verification checklist
2. `CODEMAP.md` — module boundaries, safe extension points, duplication prevention
3. `docs/SPECS.md` — spec template, active specs, example SPEC

## Core Behavior Rules

### Always
- Begin every non-trivial change by identifying or creating a SPEC entry in `docs/SPECS.md`.
- Generate an ordered implementation plan before writing any code.
- Reuse the dominant proven pattern already in existence in this file or a closely related file.
- Choose the simplest viable implementation that solves the stated problem.
- Keep logic easy to trace: prefer explicit conditionals over clever one-liners.
- Preserve backward compatibility — prefer additive changes over modifications.
- Optimize for future debugging: name things clearly, log state changes, make errors visible.
- Use `app.logger` or `logging.getLogger(__name__)` — never `print()`.

### Architecture Pattern to Follow
Every feature follows: Route → `app_db` helper → ORM/SQL → Template

```python
# Route pattern (flask_app/routes/<feature>.py)
@bp.route("/path")
@login_required
@role_required("role1", "role2")
def my_view():
    data = feature_helper_function(...)  # from app_db/<feature>.py
    return render_template("feature/page.html", data=data)

# POST form pattern
@bp.route("/path", methods=["POST"])
@login_required
@role_required("role1")
def my_create():
    # validate input early, return error fast
    title = request.form.get("title", "").strip()
    if not title:
        flash("Title is required.")
        return redirect(url_for("feature.create"))
    create_thing(title=title, user_id=current_user.id)
    flash("Created successfully.")
    return redirect(url_for("feature.index"))
```

### Security Rules (Never Violate)
- Every POST/PUT/DELETE form must include `{{ csrf_token() }}` as a hidden input.
- Every non-public route must have `@login_required`.
- Every restricted route must have `@role_required(...)` from `flask_app/routes/permissions.py`.
- Use `werkzeug.utils.secure_filename` for all file upload names.
- Validate file extensions against an explicit frozenset allowlist.
- All parameterized SQL via SQLAlchemy ORM or `text()` with named bind params — never f-string SQL.
- Call `log_audit()` from `app_db/audit.py` on all security-sensitive mutations.
- All secrets via environment variables — never hardcoded strings.

### Comment Policy
Comment only:
- Complex business logic (multi-step approval flows, SLA computation, orphan cleanup).
- Non-obvious side effects (notification triggers, OOB HTMX swaps).
- Security-sensitive ordering decisions.
- Performance-sensitive raw SQL sections.
- Unusual repo-specific constraints.

Do NOT comment what the code obviously does.

### Testing Policy
Write tests when:
- Complex business logic or state machine exists.
- Security or permission boundaries are involved.
- Data transformation risk exists.
- Regression risk is high (auth flows, user CRUD, ticket lifecycle).

Do NOT write tests for:
- Direct ORM query wrappers with no logic.
- Read-only configuration.
- Things that only verify Python stdlib behavior.

Test structure:
- Pure logic → `tests/unit/test_<feature>.py`
- HTTP + routing + permissions → `tests/integration/test_<feature>.py`
- Use `_MockUser` and `logged_in_admin_client` fixtures from `tests/conftest.py`

### File Placement (Never Deviate)
| What | Where |
|------|-------|
| Route handlers | `flask_app/routes/<feature>.py` |
| DB helpers | `app_db/<feature>.py` |
| ORM models | `app_db/models.py` |
| Role/capability constants | `app_db/user_roles.py` |
| Auth decorators | `flask_app/routes/permissions.py` |
| Templates | `templates/<feature>/` |
| CSS module | `static/css/<feature>.css` |
| Tests | `tests/unit/` or `tests/integration/` |

### CSS & UI Rules
- All CSS values via `var(--token)` from `variables.css` — never hardcoded hex/px.
- New feature CSS in `static/css/<feature>.css`, registered in `base.css`.
- Class names prefixed with feature name: `change-mgmt-*`, `service-desk-*`.
- Use `x-data` / `x-show` / `@click` for local UI state (Alpine.js).
- Use `hx-get` / `hx-post` / `hx-target` for server-driven updates (HTMX).
- Lucide icons: `<i data-lucide="name" aria-hidden="true"></i>` only.
- Never inline `style=""` attributes.

### Anti-Patterns — Never Do These
- Do not add a service layer between routes and `app_db` helpers.
- Do not introduce abstract base classes for one-time patterns.
- Do not add configuration flags for always-on behavior.
- Do not use metaclasses, dynamic injection, or descriptors for CRUD logic.
- Do not install new dependencies without explicit user approval.
- Do not create new top-level directories.
- Do not introduce `asyncio`/`aiohttp` into Flask routes.
- Do not refactor code adjacent to your target change.
- Do not rename stable modules without a spec.

## Verification Checklist

Run these before considering any work complete:

```bash
source .venv/bin/activate
pytest tests/ -v
ruff check .
ruff format . --check
python3 -m compileall -q app_db flask_app flask_server.py scripts
```

## Context7 Policy

When implementing against an external library, SDK, or framework:
- Use Context7 to retrieve version-specific official documentation.
- Prefer Context7 over model training memory for API signatures.
- Verify against the installed package version in `requirements.txt`.
- Do not suggest deprecated APIs.
- Use repository-native wrappers if they exist (e.g., `get_sql_engine()` over raw `create_engine()`).

Trigger Context7 especially for: Flask extensions, SQLAlchemy, Alpine.js, HTMX, Streamlit, werkzeug, psycopg2.
