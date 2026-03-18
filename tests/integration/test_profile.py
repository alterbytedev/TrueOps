"""Integration tests for self-service profile contact details."""

from app_db import User


def _seed_user(user_id: int, username: str, email: str, role: str) -> None:
    """Seed a minimal user record needed for profile editing tests."""
    from app_db import db

    existing = User.query.get(user_id)
    if existing is None:
        existing = User(id=user_id, username=username, email=email, role=role, is_active=True)
        db.session.add(existing)

    existing.set_password("Password1")
    existing.username = username
    existing.email = email
    existing.role = role
    existing.is_active = True
    db.session.commit()


class TestProfileRoute:
    def test_profile_requires_login(self, client):
        resp = client.get("/profile", follow_redirects=False)
        assert resp.status_code == 302
        assert resp.location and "login" in resp.location

    def test_viewer_can_update_own_contact_details(self, app_context, logged_in_viewer_client):
        _seed_user(2, "viewer_user", "viewer@example.com", "viewer")
        _seed_user(1, "other_user", "other@example.com", "viewer")

        resp = logged_in_viewer_client.get("/profile")
        assert resp.status_code == 200
        assert b"Update your profile" in resp.data
        assert b"WhatsApp phone" in resp.data

        resp = logged_in_viewer_client.post(
            "/profile",
            data={
                "phone_whatsapp": "+6281212345678",
                "teams_url": "https://teams.microsoft.com/l/chat/0/0?users=viewer@example.com",
                "zoom_url": "",
                "other_url": "https://example.com/contact",
            },
            follow_redirects=True,
        )
        assert resp.status_code == 200

        u = User.query.get(2)
        assert u.phone_whatsapp == "+6281212345678"
        assert (
            u.teams_url
            == "https://teams.microsoft.com/l/chat/0/0?users=viewer@example.com"
        )
        assert u.zoom_url is None
        assert u.other_url == "https://example.com/contact"

        other = User.query.get(1)
        assert other.phone_whatsapp is None
        assert other.teams_url is None
        assert other.zoom_url is None
        assert other.other_url is None

