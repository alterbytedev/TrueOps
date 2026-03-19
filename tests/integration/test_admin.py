"""Integration tests for the admin blueprint.

Verifies admin-only access and that only admins can edit contact details via the admin panel.
"""

from sqlalchemy.dialects.postgresql import insert as pg_insert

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


def _seed_user(username: str, email: str, role: str) -> int:
    """Upsert a minimal user record by username; return the row's id.

    Uses INSERT ... ON CONFLICT (username) DO UPDATE to safely handle the case
    where the username already exists in the DB (e.g. from a previous test run).
    The email unique constraint is handled by temporarily renaming any other row
    that owns the same email so the upsert can proceed cleanly.
    """
    dummy = User()
    dummy.set_password("Password1")
    hashed = dummy.password

    # Rename any OTHER row sharing this email (different username) to avoid
    # unique-email violation during the upsert.  We use a safe placeholder that
    # won't clash with real data.
    db.session.execute(
        db.text(
            "UPDATE \"user\" SET email = email || '__old' "
            "WHERE email = :e AND username != :u"
        ),
        {"e": email, "u": username},
    )
    db.session.flush()

    stmt = (
        pg_insert(User.__table__)
        .values(
            username=username,
            email=email,
            role=role,
            is_active=True,
            password=hashed,
        )
        .on_conflict_do_update(
            index_elements=["username"],
            set_=dict(
                email=email,
                role=role,
                is_active=True,
                password=hashed,
            ),
        )
        .returning(User.__table__.c.id)
    )
    result = db.session.execute(stmt)
    user_id = result.scalar_one()
    db.session.commit()
    db.session.expire_all()
    return user_id


class TestUserContactEditing:
    def test_viewer_cannot_update_any_contact_details_via_admin(
        self, app_context, logged_in_viewer_client
    ):
        admin_id = _seed_user("admin_user", "admin@example.com", "admin")
        _seed_user("viewer_user", "viewer@example.com", "viewer")

        # Capture baseline contact details for the admin user.
        before = db.session.get(User, admin_id)
        assert before is not None

        resp = logged_in_viewer_client.post(
            f"/admin/edit-contact/{admin_id}",
            data={
                "phone_whatsapp": "+6281111111111",
                "teams_url": "https://teams.microsoft.com/l/chat/0/0?users=admin@example.com",
                "zoom_url": "https://zoom.us/j/111111111",
                "other_url": "https://example.com/admin-contact",
            },
            follow_redirects=True,
        )
        assert resp.status_code == 200

        db.session.expire_all()
        after = db.session.get(User, admin_id)
        assert after.phone_whatsapp == before.phone_whatsapp
        assert after.teams_url == before.teams_url
        assert after.zoom_url == before.zoom_url
        assert after.other_url == before.other_url

    def test_admin_can_update_any_users_contact_details(
        self, app_context, logged_in_admin_client
    ):
        _seed_user("admin_user", "admin@example.com", "admin")
        viewer_id = _seed_user("viewer_user", "viewer@example.com", "viewer")

        resp = logged_in_admin_client.post(
            f"/admin/edit-contact/{viewer_id}",
            data={
                "phone_whatsapp": "+6281211112222",
                "teams_url": "https://teams.microsoft.com/l/chat/0/0?users=viewer@example.com",
                "zoom_url": "https://zoom.us/j/222222222",
                "other_url": "https://example.com/viewer-contact",
            },
            follow_redirects=True,
        )
        assert resp.status_code == 200

        db.session.expire_all()
        u = db.session.get(User, viewer_id)
        assert u.phone_whatsapp == "+6281211112222"
        assert u.teams_url == "https://teams.microsoft.com/l/chat/0/0?users=viewer@example.com"
        assert u.zoom_url == "https://zoom.us/j/222222222"
        assert u.other_url == "https://example.com/viewer-contact"
