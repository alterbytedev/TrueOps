"""Integration tests for the admin blueprint.

Verifies admin-only access and that only admins can edit contact details via the admin panel.
"""

from app_db import User, db


class TestAdminAccess:
    def test_admin_panel_requires_login(self, client):
        resp = client.get("/admin", follow_redirects=False)
        assert resp.status_code == 302

    def test_admin_panel_accessible_to_admin(self, logged_in_admin_client):
        resp = logged_in_admin_client.get("/admin")
        assert resp.status_code == 200
        assert b"Admin" in resp.data

    def test_admin_panel_denied_to_viewer(self, logged_in_viewer_client):
        resp = logged_in_viewer_client.get("/admin")
        assert resp.status_code == 302

    def test_admin_settings_post_denied_to_viewer(self, logged_in_viewer_client):
        resp = logged_in_viewer_client.post(
            "/admin/settings",
            data={"allow_signup": "1"},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert b"Access denied" in resp.data or b"denied" in resp.data.lower()

    def test_admin_delete_denied_to_viewer(self, logged_in_viewer_client):
        resp = logged_in_viewer_client.post(
            "/admin/delete/999",
            data={},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert b"Access denied" in resp.data or b"denied" in resp.data.lower()


class TestAdminSettings:
    def test_admin_can_access_settings(self, logged_in_admin_client):
        resp = logged_in_admin_client.get("/admin")
        assert resp.status_code == 200
        # Settings section should be visible
        assert b"Site settings" in resp.data or b"Allow" in resp.data


def _seed_user(user_id: int, username: str, email: str, role: str) -> None:
    """Upsert minimal user record needed for contact edit tests."""
    existing = User.query.get(user_id)
    if existing is None:
        existing = User(id=user_id, username=username, email=email, role=role, is_active=True)
        db.session.add(existing)

    # Always set password (required non-null column).
    existing.set_password("Password1")
    existing.username = username
    existing.email = email
    existing.role = role
    existing.is_active = True
    db.session.commit()


class TestUserContactEditing:
    def test_viewer_cannot_update_any_contact_details_via_admin(
        self, app_context, logged_in_viewer_client
    ):
        _seed_user(1, "admin_user", "admin@example.com", "admin")
        _seed_user(2, "viewer_user", "viewer@example.com", "viewer")

        # Capture baseline.
        before = User.query.get(1)
        assert before is not None

        resp = logged_in_viewer_client.post(
            "/admin/edit-contact/1",
            data={
                "phone_whatsapp": "+6281111111111",
                "teams_url": "https://teams.microsoft.com/l/chat/0/0?users=admin@example.com",
                "zoom_url": "https://zoom.us/j/111111111",
                "other_url": "https://example.com/admin-contact",
            },
            follow_redirects=True,
        )
        assert resp.status_code == 200

        after = User.query.get(1)
        assert after.phone_whatsapp == before.phone_whatsapp
        assert after.teams_url == before.teams_url
        assert after.zoom_url == before.zoom_url
        assert after.other_url == before.other_url

    def test_admin_can_update_any_users_contact_details(
        self, app_context, logged_in_admin_client
    ):
        _seed_user(1, "admin_user", "admin@example.com", "admin")
        _seed_user(2, "viewer_user", "viewer@example.com", "viewer")

        resp = logged_in_admin_client.post(
            "/admin/edit-contact/2",
            data={
                "phone_whatsapp": "+6281211112222",
                "teams_url": "https://teams.microsoft.com/l/chat/0/0?users=viewer@example.com",
                "zoom_url": "https://zoom.us/j/222222222",
                "other_url": "https://example.com/viewer-contact",
            },
            follow_redirects=True,
        )
        assert resp.status_code == 200

        u = User.query.get(2)
        assert u.phone_whatsapp == "+6281211112222"
        assert u.teams_url == "https://teams.microsoft.com/l/chat/0/0?users=viewer@example.com"
        assert u.zoom_url == "https://zoom.us/j/222222222"
        assert u.other_url == "https://example.com/viewer-contact"
