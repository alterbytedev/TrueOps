# Contributing Guide

Welcome! This project is a Flask authentication gateway for Streamlit dashboards. This guide helps you set up the development environment, follow the code standards, run tests, and add new features.

---

## Table of Contents

1. [Prerequisites](#1-prerequisites)
2. [Development Setup](#2-development-setup)
3. [Project Structure at a Glance](#3-project-structure-at-a-glance)
4. [Code Style](#4-code-style)
5. [Running Tests](#5-running-tests)
6. [Adding a New Feature](#6-adding-a-new-feature)
7. [Pull Request Process](#7-pull-request-process)
8. [Common Mistakes](#8-common-mistakes)

---

## 1. Prerequisites

- **Python 3.10+**
- **PostgreSQL 14+** (no SQLite)
- **Git**
- Optional but recommended: `make` (for the Makefile shortcuts)

---

## 2. Development Setup

Follow these steps to get the app running locally.

### Step 1 — Clone and enter the project

```bash
git clone https://github.com/ramadlana/streamlit-starter
cd streamlit-starter
```

### Step 2 — Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate          # Linux / macOS
# .venv\Scripts\activate.bat       # Windows CMD
# .venv\Scripts\Activate.ps1       # Windows PowerShell
```

### Step 3 — Install development dependencies

```bash
pip install -r requirements-dev.txt
# or:  make install-dev
```

### Step 4 — Set environment variables

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
# Edit .env with your PostgreSQL credentials and SECRET_KEY
```

Then load them (Linux/macOS):

```bash
export $(cat .env | grep -v '^#' | xargs)
```

### Step 5 — Start PostgreSQL

```bash
docker run -d \
  --name postgres-appdb \
  -p 5432:5432 \
  -e POSTGRES_USER=appuser \
  -e POSTGRES_PASSWORD=strongpassword \
  -e POSTGRES_DB=appdb \
  postgres:16
```

### Step 6 — Create the first admin user

```bash
python3 scripts/manage_admin.py create admin admin@example.com Admin1pass
```

### Step 7 — Install git hooks (optional but recommended)

```bash
pre-commit install
# or:  make hooks
```

### Step 8 — Start the app

```bash
python3 run.py
# or:  make run
```

Open [http://localhost:5001](http://localhost:5001) and log in.

---

## 3. Project Structure at a Glance

```
flask_app/          Flask app factory + blueprints (routes/)
app_db/             Database models, helpers, engine
lib/                Stateless utility modules (REST clients, etc.)
templates/          Jinja2 HTML (all extend base.html)
static/css/         Stylesheets (base.css imports all modules)
streamlit_pages/    Streamlit page modules
scripts/            CLI utilities (manage_admin, kill_ports, etc.)
tests/
  unit/             Pure logic tests — no DB required
  integration/      Flask test client + app context tests
docs/               Detailed guides (FRAMEWORK_REFERENCE, TUTORIAL, etc.)
```

Full repo map: [docs/AGENTS.md](docs/AGENTS.md).
Architecture and user guide: [docs/FRAMEWORK_REFERENCE.md](docs/FRAMEWORK_REFERENCE.md).

---

## 4. Code Style

This project uses **Ruff** for linting and formatting (replaces flake8, isort, and black).

### Run the linter

```bash
ruff check .          # report issues
ruff check --fix .    # auto-fix where possible
# or:  make lint / make lint-fix
```

### Format code

```bash
ruff format .
# or:  make format
```

### Rules enforced

- Standard Python style (PEP 8)
- Import sorting (isort style)
- No unused imports or variables
- Prefer modern Python idioms (`UP` rules)

Configuration is in `pyproject.toml` under `[tool.ruff]`.

### Naming conventions

| Thing | Convention | Example |
|-------|-----------|---------|
| Python modules | `snake_case` | `example_crud.py` |
| Classes | `PascalCase` | `class ChangeRequest` |
| Functions / variables | `snake_case` | `def get_sql_engine()` |
| Flask blueprints | `snake_case` | `bp = Blueprint("my_feature", ...)` |
| CSS classes | `kebab-case` | `.crud-panel-title` |
| HTML templates | `snake_case.html` | `my_feature.html` |

---

## 5. Running Tests

```bash
pytest                  # all tests with coverage
pytest --no-cov         # faster, no coverage report
pytest tests/unit/      # unit tests only
pytest tests/integration/  # integration tests only
# or via make:
make test
make test-unit
make test-integration
```

Tests use `tests/conftest.py` fixtures. A real PostgreSQL connection is needed for integration tests (set `TEST_DATABASE_URL` or `DATABASE_URL`).

### Adding tests for a new feature

Create a new file in the appropriate folder:

- `tests/unit/test_<module>.py` — for pure logic (no DB, no HTTP)
- `tests/integration/test_<blueprint>.py` — for route/view tests

See [docs/TESTING.md](docs/TESTING.md) for patterns.

---

## 6. Adding a New Feature

### New Flask page (all logged-in users)

Follow [FRAMEWORK_REFERENCE.md §19](docs/FRAMEWORK_REFERENCE.md#19-adding-a-new-protected-flask-page) — 4 steps:

1. Create blueprint: `flask_app/routes/my_feature.py`
2. Create template: `templates/my_feature/index.html`
3. Register blueprint in `flask_app/__init__.py`
4. Add nav link in `templates/base.html`

### New role-restricted page

Follow [FRAMEWORK_REFERENCE.md §20](docs/FRAMEWORK_REFERENCE.md#20-adding-a-role-restricted-page):

- Add `@role_required("editor", "admin")` after `@login_required`
- Wrap nav link in `{% if current_user.role in ['editor', 'admin'] %}`

### New CRUD feature

Follow [FRAMEWORK_REFERENCE.md §26](docs/FRAMEWORK_REFERENCE.md#26-adding-a-full-crud-feature):

1. Blueprint: `flask_app/routes/<feature>.py`
2. DB helper: `app_db/<feature>.py`
3. Template: `templates/<feature>.html`
4. Register + nav link

### New Streamlit page

Follow [FRAMEWORK_REFERENCE.md §23](docs/FRAMEWORK_REFERENCE.md#23-adding-a-new-streamlit-dashboard-page):

1. Create: `streamlit_pages/my_page.py` with `import streamlit as st`
2. Register in `streamlit_app.py` via `st.Page(...)` and `st.navigation(...)`

### Quick tutorial (end-to-end)

See [docs/TUTORIAL.md](docs/TUTORIAL.md) for a complete beginner walkthrough.

---

## 7. Pull Request Process

1. **Create a branch** from `main`:
   ```bash
   git checkout -b feat/my-feature
   ```

2. **Make your changes** following the conventions above.

3. **Run quality checks** before pushing:
   ```bash
   make check    # lint + format-check + type-check
   make test
   ```

4. **Verify the app compiles**:
   ```bash
   python3 -m compileall -q app_db flask_app flask_server.py scripts
   ```

5. **Open a PR** with:
   - A clear description of what changed and why
   - Screenshots if UI changed
   - Test coverage for new logic

6. **Review checklist:**
   - [ ] All tests pass
   - [ ] No lint errors
   - [ ] New routes use `@login_required` (and `@role_required` if needed)
   - [ ] POST forms include `{{ csrf_token() }}`
   - [ ] No hardcoded secrets or credentials
   - [ ] Docs updated if routes/structure changed

---

## 8. Common Mistakes

| Problem | Fix |
|---------|-----|
| `NameError: 'my_feature_bp' is not defined` | Add the import in `flask_app/__init__.py` |
| 404 on new route | Check `app.register_blueprint(...)` is inside `create_app()` |
| "Session expired" on form submit | Add `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">` |
| New Streamlit page not in sidebar | Add page to `st.navigation({...})` in `streamlit_app.py` |
| `TemplateNotFound` | Path in `render_template(...)` must match the file path under `templates/` |

Full troubleshooting: [README.md#troubleshooting](README.md#troubleshooting-development).
