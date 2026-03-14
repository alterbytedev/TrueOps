# Streamlit Gatekeeper

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/flask-3.1-green)](https://flask.palletsprojects.com/)
[![Streamlit](https://img.shields.io/badge/streamlit-1.53-red)](https://streamlit.io/)
[![PostgreSQL](https://img.shields.io/badge/postgres-14%2B-blue)](https://www.postgresql.org/)
[![Ruff](https://img.shields.io/badge/linter-ruff-purple)](https://docs.astral.sh/ruff/)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow)](LICENSE)

Flask authentication gateway for Streamlit dashboards, with PostgreSQL-backed users, role-based access control, audit logging, and enterprise-grade defaults.

---

## Features

- **Auth gateway** — Protect any Streamlit dashboard behind Flask login/session
- **Role-based access** — Five roles out of the box: `viewer`, `editor`, `approval1`, `approval2`, `admin`
- **Admin panel** — Add/edit/delete users, toggle self-service signup, view audit log
- **Audit logging** — Immutable record of all security events (login, user changes, settings)
- **Rate limiting** — Brute-force protection on auth endpoints (Flask-Limiter)
- **Security headers** — `X-Content-Type-Options`, `X-Frame-Options`, `Strict-Transport-Security`, CSP
- **Database migrations** — Flask-Migrate (Alembic) for safe schema evolution
- **Change management** — Two-stage approval workflow built-in
- **Documentation system** — Markdown-based docs with editor, tags, and file attachments
- **CRUD templates** — Copy-paste patterns for raw SQL and ORM feature tables
- **Health check** — `/health` endpoint for monitoring and systemd probes
- **Custom error pages** — Styled 404 and 500 pages
- **Developer tools** — Makefile, Ruff linting/formatting, pre-commit hooks, `.env.example`
- **Beginner-friendly** — Tutorial, prompting guide, and detailed framework reference

---

## Architecture

```mermaid
flowchart TB
    subgraph entry["Entry point"]
        RUN["run.py"]
    end

    RUN --> FLASK["Flask :5001\n(auth, pages, API)"]
    RUN --> STREAMLIT["Streamlit :8501\n(dashboards)"]

    FLASK --> DB[(PostgreSQL)]
    FLASK -->|"iframe (auth-gated)"| STREAMLIT

    subgraph flask_internals["Flask internals"]
        AUTH["Auth / Login"]
        ROLES["Role checks"]
        CSRF["CSRF protect"]
        LIMITER["Rate limiter"]
        AUDIT["Audit log"]
    end

    FLASK --- flask_internals
```

`run.py` starts two processes. Users hit Flask first; the Streamlit dashboard is embedded inside an iframe protected by `@login_required`. In production, Nginx proxies `/streamlit/` to the Streamlit process.

---

## Quick Start (Development)

### 1. Clone and enter the project

```bash
git clone https://github.com/ramadlana/streamlit-starter
cd streamlit-starter
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate          # Linux / macOS
# .venv\Scripts\activate.bat       # Windows CMD
# .venv\Scripts\Activate.ps1       # Windows PowerShell
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
# or:  make install
```

For development (linting, tests, pre-commit):

```bash
pip install -r requirements-dev.txt
# or:  make install-dev
```

### 4. Set environment variables

Copy the template and fill in your values:

```bash
cp .env.example .env
# Edit .env with your DATABASE_URL and SECRET_KEY
```

Then load them (Linux/macOS):

```bash
export $(cat .env | grep -v '^#' | xargs)
```

**Option A — Single `DATABASE_URL`:**

```bash
export DATABASE_URL=postgresql+psycopg2://appuser:strongpassword@127.0.0.1:5432/appdb
export SECRET_KEY=change-this-secret-key-in-dev
```

**Option B — Individual DB variables:**

```bash
export DB_USER=appuser
export DB_PASSWORD=strongpassword
export DB_HOST=127.0.0.1
export DB_PORT=5432
export DB_NAME=appdb
export SECRET_KEY=change-this-secret-key-in-dev
```

### 5. Start PostgreSQL

```bash
docker run -d \
  --name postgres-appdb \
  -p 5432:5432 \
  -e POSTGRES_USER=appuser \
  -e POSTGRES_PASSWORD=strongpassword \
  -e POSTGRES_DB=appdb \
  -v postgres_data:/var/lib/postgresql/data \
  postgres:16
```

### 6. Create the first admin user

```bash
python3 scripts/manage_admin.py create admin admin@example.com Admin1pass
```

> **Password rules (new in v1.1):** Passwords require at least 8 characters, one uppercase letter, one lowercase letter, and one digit.

### 7. Run the app

```bash
python3 run.py
# or:  make run
```

- **Flask:** [http://localhost:5001](http://localhost:5001)
- **Streamlit:** reached via the home page after login (iframe to port 8501)
- **Health check:** [http://localhost:5001/health](http://localhost:5001/health)

**Development checklist:**

| Step | Action |
|------|--------|
| 1 | Clone repo, `cd` into project |
| 2 | Create venv and activate |
| 3 | `pip install -r requirements.txt` |
| 4 | Set `DATABASE_URL` + `SECRET_KEY` |
| 5 | Start PostgreSQL |
| 6 | `python3 scripts/manage_admin.py create admin admin@example.com Admin1pass` |
| 7 | `python3 run.py` → open [http://localhost:5001](http://localhost:5001) |

**Production deployment:** see **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**.

### Docker & Wizard Deployment (Production)

For a fast, production-ready setup, we recommend using Docker or the interactive installation wizard.

**Option A — Docker Compose**
1. Copy the environment template: `cp .env.example .env`
2. Generate a `SECRET_KEY` and set your `POSTGRES_PASSWORD` in `.env`.
3. Run the stack: `docker compose up -d`
   *For built-in Nginx, use:* `docker compose -f docker-compose.yml -f docker-compose.nginx.yml up -d`
4. Create the first admin: `docker compose exec app python3 scripts/manage_admin.py create admin admin@example.com YourPassword`
5. See **[docs/DEPLOYMENT.md#4-docker-production-deployment](docs/DEPLOYMENT.md#4-docker-production-deployment)** for detailed Nginx and SSL setup.

**Option B — Installation Wizard (Bare-metal)**
For Ubuntu or RHEL-based systems, run the single-file wizard:
```bash
sudo ./scripts/install_wizard.sh
```
Follow the interactive prompts to configure your database, admin user, and Nginx with SSL. See **[docs/DEPLOYMENT.md#5-one-line--wizard-install](docs/DEPLOYMENT.md#5-one-line--wizard-install)**.

---

## Adding Your First Feature

New to the codebase? Read the step-by-step tutorial:

**[docs/TUTORIAL.md](docs/TUTORIAL.md)** — builds a complete feature from scratch:
- Part 1: Protected Flask page
- Part 2: Full CRUD with database table
- Part 3: Streamlit dashboard page
- Part 4: Tests

For quick reference, use the **[docs/PROMPTING_GUIDE.md](docs/PROMPTING_GUIDE.md)** prompt templates when asking an AI assistant to add features.

---

## Common Commands

| Command | Purpose |
|---------|---------|
| `make run` | Start app (development) |
| `make run-prod` | Start with Gunicorn (production wiring) |
| `make test` | Run all tests with coverage |
| `make lint` | Check code style (Ruff) |
| `make format` | Format code (Ruff) |
| `make migrate` | Apply DB migrations (`flask db upgrade`) |
| `make admin USERNAME=x EMAIL=x PASSWORD=x` | Create admin user |
| `make hooks` | Install pre-commit git hooks |
| `make help` | Show all Makefile targets |

Or directly:

| Command | Purpose |
|---------|---------|
| `python3 run.py` | Run app (development) |
| `python3 run.py --prod` | Run with Gunicorn + Streamlit (expects Nginx) |
| `python3 scripts/manage_admin.py create <user> <email> <pass>` | Create/promote admin |
| `python3 scripts/manage_admin.py list` | List users |
| `python3 scripts/kill_ports.py` | Free Flask/Streamlit ports (Linux/macOS) |
| `pip install -r requirements-dev.txt && pytest` | Run tests |
| `flask db upgrade` | Apply pending DB migrations |

---

## Environment Variables

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `DATABASE_URL` | Yes* | — | Full PostgreSQL connection string |
| `DB_USER` | Yes* | — | PostgreSQL user (alternative to `DATABASE_URL`) |
| `DB_PASSWORD` | Yes* | — | PostgreSQL password |
| `DB_HOST` | Yes* | — | PostgreSQL host |
| `DB_PORT` | Yes* | — | PostgreSQL port |
| `DB_NAME` | Yes* | — | PostgreSQL database name |
| `SECRET_KEY` | Prod | `dev-only-...` | Flask secret key (required in production) |
| `FLASK_PORT` | No | `5001` | Flask server port |
| `STREAMLIT_PORT` | No | `8501` | Streamlit server port |
| `GUNICORN_WORKERS` | No | `4` | Worker count (production) |
| `EXAMPLE_API_BASE_URL` | No | JSONPlaceholder | Base URL for example API form |
| `EXAMPLE_API_SECRET_KEY` | No | — | Bearer token for authenticated external APIs |
| `TEST_DATABASE_URL` | No | → `DATABASE_URL` | Dedicated test database |
| `LOG_DIR` | No | `logs/` | Directory for rotating log files (production) |

Provide either `DATABASE_URL` **or** all five `DB_*` variables. See `.env.example` for a template.

---

## Project Layout

```
run.py              # Starts Flask + Streamlit (Gunicorn in prod)
flask_server.py     # Flask dev server entrypoint
wsgi.py             # WSGI entrypoint for Gunicorn
streamlit_app.py    # Streamlit entrypoint
flask_app/          # App factory, blueprints (routes/), extensions
app_db/             # DB config, models, engine, helpers, audit
lib/                # REST clients, utilities (rest_client.py)
templates/          # Jinja HTML (extend base.html)
static/css/         # Modular stylesheets (base.css imports all)
streamlit_pages/    # Streamlit pages
scripts/            # manage_admin, kill_ports, docs_attachments_housekeeping
tests/              # Unit and integration tests
docs/               # Reference, tutorial, deployment, specs
Makefile            # Common developer commands
```

---

## Routes (Summary)

- **Auth:** `/login`, `/signup`, `/logout`, `/change-password`, `/auth-check`
- **Home:** `/` (protected; shows portal)
- **Admin:** `/admin`, `/admin/settings` (admin only)
- **CRUD examples:** `/example-crud`, `/example-api-form`
- **Docs:** `/docs`, `/docs/<slug>`, `/docs/editor/<id>`, etc.
- **Streamlit iframe:** `/iframe-app-streamlit`
- **Change management:** `/change-management` and related routes
- **Health:** `/health` (unauthenticated; JSON)

Full route list and blueprints: **[docs/FRAMEWORK_REFERENCE.md](docs/FRAMEWORK_REFERENCE.md)**.

---

## Database Notes

- **User** and **documentation_pages** are ORM-managed; `db.create_all()` runs at startup.
- **Schema migrations** via Flask-Migrate: `flask db migrate -m "desc"` → `flask db upgrade`.
- **Roles:** viewer, editor, approval1, approval2, admin; role column ensured at startup.
- **app_settings:** key-value (e.g. `allow_signup`); created at startup.
- **audit_logs:** written by `log_audit()` on every security event.
- PostgreSQL only; no SQLite. Do not hardcode credentials.

---

## Documentation (Where to Go for More)

| Document | Purpose |
|----------|---------|
| **[docs/TUTORIAL.md](docs/TUTORIAL.md)** | End-to-end beginner walkthrough: add a page, CRUD, Streamlit page, tests |
| **[CONTRIBUTING.md](CONTRIBUTING.md)** | Dev setup, code style, PR process, common mistakes |
| **[docs/PROMPTING_GUIDE.md](docs/PROMPTING_GUIDE.md)** | Prompt templates for adding features with AI |
| **[docs/FRAMEWORK_REFERENCE.md](docs/FRAMEWORK_REFERENCE.md)** | Architecture, design system, auth, roles, adding pages, CRUD, DB patterns |
| **[docs/AGENTS.md](docs/AGENTS.md)** | Repo map, route inventory, playbooks, security rules (for contributors and AI agents) |
| **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)** | Production server setup: systemd, Nginx, env, troubleshooting |
| **[docs/TESTING.md](docs/TESTING.md)** | How to run and write tests |
| **[docs/CLEAN_FRAMEWORK.md](docs/CLEAN_FRAMEWORK.md)** | Remove demo features for a minimal starting point |
| **[docs/SPECS.md](docs/SPECS.md)** | Spec-driven workflow for non-trivial changes |
| **[CHANGELOG.md](CHANGELOG.md)** | Version history and what changed in each release |

---

## Troubleshooting (Development)

- **Missing PostgreSQL configuration** — Set `DATABASE_URL` or all `DB_*` vars; ensure the DB and user exist.
- **Port in use** — Run `make kill-ports` (Linux/macOS) or use different `FLASK_PORT`/`STREAMLIT_PORT`.
- **Session / CSRF issues** — Use a stable `SECRET_KEY`; every POST form needs the CSRF token.
- **404 or BuildError** — Check blueprint registration in `flask_app/__init__.py` and `url_for("blueprint.endpoint")` names.
- **Rate limit hit in development** — The default in-memory limiter resets on restart; use different IPs or increase limits in `flask_app/extensions.py`.
- **Audit log not persisting** — Ensure `AuditLog` table is created (`db.create_all()` runs at startup).

Production issues: **[docs/DEPLOYMENT.md#troubleshooting](docs/DEPLOYMENT.md#4-troubleshooting)**.

---

## Contributing

See **[CONTRIBUTING.md](CONTRIBUTING.md)** for the full guide.

Quick start for contributors:
```bash
make install-dev   # install all dev deps
make hooks         # install pre-commit hooks
make test          # run tests
make lint          # check code style
```
