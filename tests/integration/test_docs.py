"""Route-rendering tests for the docs blueprint UI."""

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from flask import Blueprint, Flask
from flask_login import LoginManager, current_user

import flask_app.routes.docs as docs_routes

REPO_ROOT = Path(__file__).resolve().parents[2]


class _MockUser:
    """Minimal Flask-Login user for docs UI tests."""

    def __init__(self, user_id: int, username: str, role: str):
        self.id = user_id
        self.username = username
        self.role = role
        self.is_authenticated = True
        self.is_active = True
        self.is_anonymous = False

    def get_id(self):
        return str(self.id)


def _docs_app() -> Flask:
    """Build a small Flask app that can render the real docs templates."""
    app = Flask(
        __name__,
        template_folder=str(REPO_ROOT / "templates"),
        static_folder=str(REPO_ROOT / "static"),
    )
    app.config.update(TESTING=True, SECRET_KEY="docs-test-secret")

    login_manager = LoginManager(app)
    login_manager.login_view = "auth.login"

    users = {
        1: _MockUser(1, "admin", "admin"),
        2: _MockUser(2, "viewer", "viewer"),
        3: _MockUser(3, "operator", "operator"),
    }

    @login_manager.user_loader
    def _load_user(user_id):
        try:
            return users.get(int(user_id))
        except (TypeError, ValueError):
            return None

    def register_stub_blueprint(name: str, routes: list[tuple[str, str]]):
        bp = Blueprint(name, __name__)
        for rule, endpoint in routes:
            bp.add_url_rule(rule, endpoint=endpoint, view_func=lambda endpoint=endpoint: endpoint)
        app.register_blueprint(bp)

    register_stub_blueprint("home", [("/", "index")])
    register_stub_blueprint(
        "auth",
        [
            ("/login", "login"),
            ("/logout", "logout"),
            ("/account", "account"),
            ("/change-password", "change_password"),
            ("/profile", "profile"),
        ],
    )
    register_stub_blueprint("service_desk", [("/service-desk", "index")])
    register_stub_blueprint("change_management", [("/change-management", "index")])
    register_stub_blueprint("organizations", [("/organizations", "organizations_index")])
    register_stub_blueprint("admin", [("/admin", "admin")])
    register_stub_blueprint("admin_rbac", [("/admin/rbac", "rbac_index")])
    register_stub_blueprint("iframe_app_streamlit", [("/analytics", "iframe_app_streamlit")])
    register_stub_blueprint(
        "notifications",
        [
            ("/notifications", "index"),
            ("/notifications/badge", "get_fragment_badge"),
            ("/notifications/panel", "get_fragment_panel_list"),
            ("/notifications/mark-all", "mark_all_notifications_read"),
            ("/notifications/count", "count_notifications"),
        ],
    )
    register_stub_blueprint("shift_scheduler", [("/shift-scheduler", "index")])

    app.register_blueprint(docs_routes.bp)

    @app.context_processor
    def _inject_globals():
        role = getattr(current_user, "role", "viewer")
        return {
            "allow_signup": False,
            "app_version": "test",
            "current_user_is_admin": role == "admin",
            "current_user_is_auditor": False,
            "current_user_is_requestor": False,
            "current_user_can_view_shifts": False,
            "csrf_token": lambda: "test-csrf-token",
        }

    return app


@pytest.fixture
def app():
    return _docs_app()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def logged_in_admin_client(client):
    with client.session_transaction() as sess:
        sess["_user_id"] = "1"
    return client


@pytest.fixture
def logged_in_viewer_client(client):
    with client.session_transaction() as sess:
        sess["_user_id"] = "2"
    return client


@pytest.fixture
def logged_in_operator_client(client):
    with client.session_transaction() as sess:
        sess["_user_id"] = "3"
    return client


def _doc_row(
    *,
    doc_id: int,
    title: str,
    slug: str,
    summary: str,
    content_html: str,
    tags_csv: str,
    created_at: datetime,
    updated_at: datetime,
):
    return {
        "id": doc_id,
        "title": title,
        "slug": slug,
        "summary": summary,
        "content_html": content_html,
        "tags_csv": tags_csv,
        "created_at": created_at,
        "updated_at": updated_at,
    }


class TestDocsIndex:
    def test_docs_index_renders_editorial_hub(self, logged_in_admin_client, monkeypatch):
        """Docs index should render the refreshed hub, search, and cards."""
        created = datetime(2026, 3, 20, 9, 30, tzinfo=timezone.utc)
        updated = datetime(2026, 3, 20, 11, 45, tzinfo=timezone.utc)

        monkeypatch.setattr(
            docs_routes,
            "list_documents",
            lambda **kwargs: {
                "items": [
                    _doc_row(
                        doc_id=1,
                        title="Incident Response Runbook",
                        slug="incident-response-runbook",
                        summary="Steps to triage and resolve a production incident.",
                        content_html="<p>Content</p>",
                        tags_csv="incident,runbook",
                        created_at=created,
                        updated_at=updated,
                    )
                ],
                "total": 1,
                "page": 1,
                "per_page": 12,
            },
        )
        monkeypatch.setattr(docs_routes, "get_all_tags", lambda: ["incident", "runbook", "ops"])
        monkeypatch.setattr(
            docs_routes,
            "list_document_sidebar",
            lambda **kwargs: [
                SimpleNamespace(
                    title="Incident Response Runbook",
                    slug="incident-response-runbook",
                    summary="Steps to triage and resolve a production incident.",
                ),
                SimpleNamespace(
                    title="Runbook Template",
                    slug="runbook-template",
                    summary="Reusable template for new runbooks.",
                ),
            ],
        )

        response = logged_in_admin_client.get("/docs")

        assert response.status_code == 200
        body = response.data.decode()
        assert "Team Knowledge Base" in body
        assert "Search faster, read more comfortably" in body
        assert "Search, filter, and jump between pages faster." in body
        assert "Incident Response Runbook" in body
        assert "Updated" in body
        assert "New" in body
        assert "Documentation navigation" in body
        assert "Pages" in body

    def test_docs_index_empty_state_shows_create_cta(self, logged_in_admin_client, monkeypatch):
        """Empty docs index should show a friendly empty state."""
        monkeypatch.setattr(
            docs_routes,
            "list_documents",
            lambda **kwargs: {"items": [], "total": 0, "page": 1, "per_page": 12},
        )
        monkeypatch.setattr(docs_routes, "get_all_tags", lambda: [])
        monkeypatch.setattr(docs_routes, "list_document_sidebar", lambda **kwargs: [])

        response = logged_in_admin_client.get("/docs")

        assert response.status_code == 200
        body = response.data.decode()
        assert "No documents yet" in body
        assert "Create the first document" in body
        assert "No documents found." in body


class TestDocsEditor:
    def test_docs_editor_is_available_to_operator(self, logged_in_operator_client, monkeypatch):
        """Docs editor should render the new writing workspace for staff editors."""
        monkeypatch.setattr(docs_routes, "get_all_tags", lambda: ["runbook", "incident", "howto"])

        response = logged_in_operator_client.get("/docs/editor/0")

        assert response.status_code == 200
        body = response.data.decode()
        assert "Writing workspace" in body
        assert "Knowledge base editor" in body
        assert "Save Document" in body
        assert "Writing checklist" in body

    def test_docs_editor_remains_role_protected_for_viewer(self, logged_in_viewer_client):
        """Viewers should still be blocked from opening the editor."""
        response = logged_in_viewer_client.get("/docs/editor/0", follow_redirects=False)

        assert response.status_code == 302
        assert response.headers["Location"].endswith("/")


class TestDocsView:
    def test_docs_view_renders_reading_surface(self, logged_in_admin_client, monkeypatch):
        """Docs reading page should show article metadata and management actions."""
        created = datetime(2026, 3, 20, 9, 30, tzinfo=timezone.utc)
        updated = datetime(2026, 3, 20, 11, 45, tzinfo=timezone.utc)
        doc = SimpleNamespace(
            id=7,
            title="On-Call Handoff",
            slug="on-call-handoff",
            summary="Everything the next shift needs to know.",
            content_html="<p>Handoff content</p>",
            tags_csv="ops,shift",
            created_by=1,
            created_at=created,
            updated_at=updated,
        )
        creator = SimpleNamespace(username="alice")

        monkeypatch.setattr(
            docs_routes,
            "get_document_by_slug",
            lambda slug: doc if slug == "on-call-handoff" else None,
        )
        monkeypatch.setattr(
            docs_routes.db.session, "get", lambda model, pk: creator if pk == 1 else None
        )
        monkeypatch.setattr(
            docs_routes,
            "list_document_sidebar",
            lambda **kwargs: [
                SimpleNamespace(
                    title="On-Call Handoff",
                    slug="on-call-handoff",
                    summary="Everything the next shift needs to know.",
                ),
                SimpleNamespace(
                    title="Incident Response Runbook",
                    slug="incident-response-runbook",
                    summary="Steps to triage and resolve a production incident.",
                ),
            ],
        )
        monkeypatch.setattr(docs_routes, "get_all_tags", lambda: ["ops", "shift"])

        response = logged_in_admin_client.get("/docs/on-call-handoff")

        assert response.status_code == 200
        body = response.data.decode()
        assert "Back to all docs" in body
        assert "On-Call Handoff" in body
        assert "Everything the next shift needs to know." in body
        assert "alice" in body
        assert "Edit" in body
        assert "Delete" in body
        assert "Documentation navigation" in body
        assert 'class="docs-sidebar-nav-item is-active"' in body
