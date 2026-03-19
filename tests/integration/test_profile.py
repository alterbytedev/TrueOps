"""Integration tests for self-service profile contact details."""

from sqlalchemy.dialects.postgresql import insert as pg_insert

from app_db import User, db


def _ensure_user_at_id(user_id: int) -> None:
    """Ensure a user row exists at *user_id*, creating one if absent.

    - If the row already exists: reset its contact fields to NULL
      (so assertions on 'contact was not changed' hold) and leave
      username/email untouched (avoids unique-constraint conflicts).
    - If the row does not exist: insert with a synthetic, guaranteed-unique
      username and email so no constraint is violated.
    """
    existing = db.session.get(User, user_id)
    if existing is not None:
        # Reset contact fields only – do not touch unique columns.
        existing.phone_whatsapp = None
        existing.teams_url = None
        existing.zoom_url = None
        existing.other_url = None
        db.session.commit()
        db.session.expire_all()
        return

    # Row does not exist – create it with a unique synthetic identity.
    dummy = User()
    dummy.set_password("Password1")
    hashed = dummy.password

    stmt = (
        pg_insert(User.__table__)
        .values(
            id=user_id,
            username=f"test_seed_user_{user_id}",
            email=f"test_seed_{user_id}@example.internal",
            role="viewer",
            is_active=True,
            password=hashed,
        )
        .on_conflict_do_update(
            index_elements=["id"],
            set_=dict(
                role="viewer",
                is_active=True,
                phone_whatsapp=None,
                teams_url=None,
                zoom_url=None,
                other_url=None,
            ),
        )
    )
    db.session.execute(stmt)
    db.session.commit()
    db.session.expire_all()


class TestProfileRoute:
    def test_profile_requires_login(self, client):
        resp = client.get("/profile", follow_redirects=False)
        assert resp.status_code == 302
        assert resp.location and "login" in resp.location

    def test_viewer_can_update_own_contact_details(self, app_context, logged_in_viewer_client):
        # The mock viewer session uses user id=2; the profile route fetches that id from DB.
        _ensure_user_at_id(2)
        # Ensure a second user at id=1 also exists (used to verify isolation).
        _ensure_user_at_id(1)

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

        db.session.expire_all()
        u = db.session.get(User, 2)
        assert u.phone_whatsapp == "+6281212345678"
        assert (
            u.teams_url
            == "https://teams.microsoft.com/l/chat/0/0?users=viewer@example.com"
        )
        assert u.zoom_url is None
        assert u.other_url == "https://example.com/contact"

        # Verify user 1 was not touched.
        other = db.session.get(User, 1)
        assert other.phone_whatsapp is None
        assert other.teams_url is None
        assert other.zoom_url is None
        assert other.other_url is None
