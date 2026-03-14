"""Shared pytest fixtures for Flask app and test client."""

import os

import pytest


# Ensure DATABASE_URL is set before create_app runs (needed for integration tests).
# Prefer TEST_DATABASE_URL for a dedicated test DB; fall back to DATABASE_URL or default.
@pytest.fixture(scope="session", autouse=True)
def _ensure_test_db_env():
    db_url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not db_url:
        db_url = "postgresql+psycopg2://appuser:strongpassword@localhost:5432/appdb"
    os.environ["DATABASE_URL"] = db_url


class _MockUser:
    """Mock user for integration tests (avoids DB)."""

    def __init__(self, id_, role="viewer"):
        self.id = id_
        self.role = role
        self.is_authenticated = True
        self.is_active = True
        self.is_anonymous = False

    def get_id(self):
        return str(self.id)


@pytest.fixture
def app():
    """Create application for testing."""
    try:
        from flask_app import create_app

        app = create_app()
    except Exception as e:
        pytest.skip(f"Could not create app (DB not available?): {e}")

    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False  # Disable CSRF for easier form testing

    # Mock user loader for integration tests (avoids needing real users in DB)
    _mock_users = {
        1: _MockUser(1, "admin"),
        2: _MockUser(2, "viewer"),
        3: _MockUser(3, "operator"),
    }

    def mock_user_loader(user_id):
        try:
            return _mock_users.get(int(user_id))
        except (TypeError, ValueError):
            return None

    app.login_manager.user_loader(mock_user_loader)
    return app


@pytest.fixture
def client(app):
    """Create test client."""
    return app.test_client()


@pytest.fixture
def app_context(app):
    """Application context for tests that need it."""
    with app.app_context():
        yield


@pytest.fixture
def logged_in_admin_client(app, client):
    """Create client with admin user logged in (via session, no DB)."""
    with client.session_transaction() as sess:
        sess["_user_id"] = "1"
    return client


@pytest.fixture
def logged_in_viewer_client(app, client):
    """Create client with viewer user logged in (via session, no DB)."""
    with client.session_transaction() as sess:
        sess["_user_id"] = "2"
    return client


@pytest.fixture
def logged_in_operator_client(app, client):
    """Create client with operator role logged in (via session, no DB)."""
    with client.session_transaction() as sess:
        sess["_user_id"] = "3"
    return client
