# Testing Guide — How to Implement Tests for New Features

A beginner-friendly guide to understanding and writing tests in this project.

---

## 1. What Is Testing and Why Do We Need It?

**What is a test?**  
A test is code that runs your application code and checks that it behaves correctly. For example: "When I call `normalize_role("ADMIN")`, it should return `"admin"`."

**Why do we need tests?**

1. **Catch bugs early** — Before users see them.
2. **Safe refactoring** — Change code confidently; tests tell you if something breaks.
3. **Documentation** — Tests show how code is supposed to work.
4. **Confidence** — Deploy knowing core features still work.

**Two main types:**


| Type                 | What it tests                                                           | Example                                                  |
| -------------------- | ----------------------------------------------------------------------- | -------------------------------------------------------- |
| **Unit test**        | One function or module in isolation                                     | `normalize_role("admin")` returns `"admin"`              |
| **Integration test** | Multiple parts working together (e.g. HTTP request → route → decorator) | GET `/admin` as admin returns 200, as viewer returns 302 |


---

## 2. Test Structure and Flow

**How tests are organized:**

```
tests/
├── conftest.py              # Shared setup (fixtures) — runs before tests
├── unit/                    # Unit tests — isolated logic, no DB
│   ├── test_config.py
│   ├── test_user_roles.py
│   └── test_rest_client.py
└── integration/             # Integration tests — HTTP + Flask + DB
    └── test_permissions.py
```

**Test flow (high level):**

1. **pytest** discovers all `test_*.py` files.
2. **conftest.py** runs first (session fixture sets `DATABASE_URL`).
3. For each test:
  - pytest injects any needed **fixtures** (e.g. `client`, `logged_in_admin_client`).
  - The test runs.
  - Assertions pass or fail.

**Flow diagram:**

```
pytest starts
    │
    ▼
_ensure_test_db_env (session) ──► DATABASE_URL set
    │
    ▼
For each test that needs app/client:
    │
    ├── app fixture ──► create_app() ──► mock user_loader
    │
    ├── client fixture ──► app.test_client()
    │
    └── logged_in_admin_client ──► client + session["_user_id"] = "1"
    │
    ▼
Test runs (e.g. client.get("/admin"))
    │
    ▼
Assert (e.g. assert response.status_code == 200)
```

**Test stack:**


| Tool             | Purpose                                |
| ---------------- | -------------------------------------- |
| **pytest**       | Test runner (discovers and runs tests) |
| **pytest-flask** | Flask app and client fixtures          |
| **pytest-cov**   | Coverage reporting                     |
| **responses**    | Mock HTTP requests (no real API calls) |


**Coverage:** Tests focus on core auth/config/permissions. Demo features (docs, example CRUD/API form) are not covered. Coverage is scoped to core modules and runs automatically via `pytest.ini`.

---

## 3. conftest.py — How Configuration and Fixtures Work

`conftest.py` is a special file pytest loads automatically. It defines **fixtures** — reusable setup that tests can request by name.

### 3.1 Session fixture: `_ensure_test_db_env`

```python
@pytest.fixture(scope="session", autouse=True)
def _ensure_test_db_env():
    db_url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not db_url:
        db_url = "postgresql+psycopg2://postgres:postgres@localhost:5432/streamlit_starter_test"
    os.environ["DATABASE_URL"] = db_url
```

- **Runs once** per test session (`scope="session"`).
- **Runs automatically** (`autouse=True`).
- **Purpose:** Ensures `DATABASE_URL` is set so the Flask app can connect to a DB when integration tests run.

### 3.2 App fixture: `app`

```python
@pytest.fixture
def app():
    try:
        from flask_app import create_app
        app = create_app()
    except Exception as e:
        pytest.skip(f"Could not create app (DB not available?): {e}")

    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False  # Easier form testing

    # Mock user loader — avoids needing real users in DB
    _mock_users = {1: _MockUser(1, "admin"), 2: _MockUser(2, "viewer")}
    def mock_user_loader(user_id):
        return _mock_users.get(int(user_id))
    app.login_manager.user_loader(mock_user_loader)
    return app
```

- **Purpose:** Creates a real Flask app for tests.
- **If DB not available:** Skips the test instead of failing.
- **Mock user loader:** `user_id=1` → admin, `user_id=2` → viewer. No DB lookup needed.

### 3.3 Client fixtures


| Fixture                   | Purpose                                            |
| ------------------------- | -------------------------------------------------- |
| `client`                  | Plain HTTP client. No user logged in.              |
| `logged_in_admin_client`  | Client with admin user in session (`_user_id=1`).  |
| `logged_in_viewer_client` | Client with viewer user in session (`_user_id=2`). |


**How `logged_in_admin_client` works:**

```python
@pytest.fixture
def logged_in_admin_client(app, client):
    with client.session_transaction() as sess:
        sess["_user_id"] = "1"   # Flask-Login stores user ID in session
    return client
```

When a test uses `logged_in_admin_client`, Flask-Login sees `_user_id=1` and loads the mock admin user.

---

## 4. Integration Test Examples

Integration tests hit real HTTP routes and check responses. They use the `client` fixture to make requests.

### Example 1: Admin route allowed for admin

```python
def test_admin_route_allowed_for_admin(logged_in_admin_client):
    """Admin user can access /admin."""
    response = logged_in_admin_client.get("/admin")
    assert response.status_code == 200
```

- **Fixture:** `logged_in_admin_client` — logged in as admin.
- **Request:** GET `/admin`.
- **Assert:** Status 200.

### Example 2: Admin route denied for viewer

```python
def test_admin_route_denied_for_viewer(logged_in_viewer_client):
    """Viewer user is redirected from /admin with flash message."""
    response = logged_in_viewer_client.get("/admin", follow_redirects=False)
    assert response.status_code == 302
    assert response.location and ("home" in response.location or "/" in response.location)
```

- **Fixture:** `logged_in_viewer_client` — logged in as viewer.
- **Request:** GET `/admin` (no redirect).
- **Assert:** 302 redirect to home (because `@admin_required` blocks non-admins).

### Example 3: Unauthenticated user redirected to login

```python
def test_admin_route_redirects_to_login_when_not_authenticated(client):
    """Unauthenticated user is redirected to login."""
    response = client.get("/admin", follow_redirects=False)
    assert response.status_code == 302
    assert "login" in response.location
```

- **Fixture:** `client` — no user logged in.
- **Assert:** 302 redirect to login page.

### Example 4: Protected route redirects when not logged in

```python
def test_home_requires_login(client):
    """GET / redirects to login when not authenticated."""
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 302
    assert "login" in response.location
```

### Example 5: Login page renders

```python
def test_login_page_renders(client):
    """GET /login returns 200 with login form."""
    response = client.get("/login")
    assert response.status_code == 200
    assert b"Login" in response.data or b"login" in response.data.lower()
```

---

## 5. Unit Test Examples

Unit tests call functions directly; no HTTP, no DB.

### Example 1: config — `DATABASE_URL` when set

```python
def test_build_database_uri_uses_database_url_when_set(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://custom:5432/mydb")
    # ... delenv for other vars ...

    result = config.build_database_uri()
    assert result == "postgresql://custom:5432/mydb"
```

- **monkeypatch:** Temporarily change env vars for this test only.
- **Assert:** Correct URI is returned.

### Example 2: user_roles — `normalize_role`

```python
def test_normalize_role_valid_lowercase():
    assert normalize_role("admin") == "admin"
    assert normalize_role("viewer") == "viewer"
```

### Example 3: lib — HTTP with `responses`

```python
@responses.activate
def test_post_to_jsonplaceholder_success():
    responses.add(responses.POST, "https://jsonplaceholder.typicode.com/posts",
                  json={"id": 101, "title": "Test"}, status=200)
    result, error = post_to_jsonplaceholder("Test", "Body")
    assert error is None
    assert result["id"] == 101
```

- **responses:** Mocks HTTP requests so no real API call is made.

---

## 6. Test Placement Rules


| Code location                | Test file                               | Notes                      |
| ---------------------------- | --------------------------------------- | -------------------------- |
| `app_db/*.py` (pure helpers) | `tests/unit/test_<module>.py`           | No DB; mock if needed      |
| `lib/*.py`                   | `tests/unit/test_<module>.py`           | Mock HTTP with `responses` |
| Flask routes / blueprints    | `tests/integration/test_<blueprint>.py` | Use `client` fixture       |
| `@role_required` usage       | `tests/integration/test_permissions.py` | Extend existing file       |


---

## 7. Adding Tests for New Features

### New `app_db/` module

1. Add `tests/unit/test_<module>.py`.
2. **Pure helpers** (validate, normalize, sanitize): Test directly with no mocks.
3. **DB-heavy paths**: Mock `get_sql_engine` or the DB session, or skip until a test DB is configured.

Example:

```python
# tests/unit/test_my_module.py
from app_db.my_module import normalize_thing

def test_normalize_thing():
    assert normalize_thing("  FOO  ") == "foo"
```

### New `lib/` module

1. Add `tests/unit/test_<module>.py`.
2. Use `responses` to mock HTTP calls.
3. Use `monkeypatch` to mock `os.environ` for config.

Example:

```python
# tests/unit/test_my_client.py
import responses
from lib.my_client import fetch_data

@responses.activate
def test_fetch_data_success():
    responses.add(responses.GET, "https://api.example.com/data", json={"ok": True})
    result = fetch_data()
    assert result["ok"] is True
```

### New Flask route / blueprint

1. Add `tests/integration/test_<blueprint>.py`.
2. Use `client` fixture for requests.
3. Use `logged_in_admin_client` or `logged_in_viewer_client` for protected routes.
4. Mock external APIs with `responses` or `unittest.mock`.

Example:

```python
# tests/integration/test_my_feature.py
def test_my_route_get(logged_in_admin_client):
    response = logged_in_admin_client.get("/my-feature")
    assert response.status_code == 200
```

### New `@role_required` usage

1. Add or extend `tests/integration/test_permissions.py`.
2. Assert that allowed roles get 200 and denied roles get redirect.

---

## 8. Fixtures Quick Reference


| Fixture                   | Purpose                                           |
| ------------------------- | ------------------------------------------------- |
| `app`                     | Flask application (TESTING=True, CSRF disabled)   |
| `client`                  | Test client for HTTP requests (no user logged in) |
| `logged_in_admin_client`  | Client with admin user in session                 |
| `logged_in_viewer_client` | Client with viewer user in session                |
| `app_context`             | Application context for code that needs it        |


**Custom fixtures:** Add to `conftest.py` or a `conftest.py` in a test subdirectory.

---

## 9. Mocking Patterns


| Target           | Tool                                  | Example                                         |
| ---------------- | ------------------------------------- | ----------------------------------------------- |
| `os.environ`     | `monkeypatch`                         | `monkeypatch.setenv("KEY", "value")`            |
| HTTP calls       | `responses`                           | `responses.add(responses.GET, url, json={...})` |
| `get_sql_engine` | `unittest.mock.patch`                 | `patch("app_db.my_module.get_sql_engine")`      |
| `current_user`   | Override `user_loader` in app fixture | See `conftest.py`                               |


---

## 10. Run Tests

```bash
pip install -r requirements-dev.txt
pytest
pytest tests/ -v
pytest tests/unit/ -v                    # Unit only
pytest tests/integration/ -v             # Integration only
```

---

## 11. Integration Tests and Database

Integration tests need a PostgreSQL database. If the DB is unreachable or missing, those tests are **skipped**.

### Default test database

- **Database name:** `streamlit_starter_test`
- **Default URL:** `postgresql+psycopg2://postgres:postgres@localhost:5432/streamlit_starter_test`
- **Precedence:** `TEST_DATABASE_URL` overrides `DATABASE_URL` when running pytest.

### Setup steps

1. **Create the test database** (PostgreSQL does not auto-create databases):
  ```bash
   psql -U postgres -c "CREATE DATABASE streamlit_starter_test;"
   # Or, if using appuser: psql -U appuser -d appdb -c "CREATE DATABASE streamlit_starter_test;"
  ```
2. **If your PostgreSQL uses different credentials** (e.g. Docker with `appuser` from README), set `TEST_DATABASE_URL` before running tests:
  ```bash
   export TEST_DATABASE_URL=postgresql+psycopg2://appuser:strongpassword@127.0.0.1:5432/streamlit_starter_test
  ```
   Then create the database for that user:
3. **Run integration tests:**
  ```bash
  pytest tests/ -v 
  pytest tests/integration/ -v
  ```

### Debugging skipped tests

If integration tests are skipped, the skip message shows the exception. To see the full traceback:

```bash
python -c "from flask_app import create_app; create_app()"
```

This will reveal the real error (e.g. "database does not exist", "password authentication failed", "connection refused").

---

## 12. Coverage

Coverage is configured in `pytest.ini` and reports on core modules only:

- `app_db.config`, `app_db.user_roles`, `app_db.base`, `app_db.engine`
- `lib.rest_client`
- `flask_app.routes.permissions`

```bash
python -m pytest -v --tb=short
```

Target: 100% coverage on these core modules.

---

## 13. Cross-References

- **AGENTS.md** — Standard commands, change playbooks
- **FRAMEWORK_REFERENCE.md** — Adding new pages, routes, and features

When adding a new feature, add tests as described above and update this guide if you introduce new patterns.