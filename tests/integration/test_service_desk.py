"""Integration tests for the Service Desk blueprint."""

import uuid

from sqlalchemy.dialects.postgresql import insert as pg_insert

from app_db import User, db
from app_db.models import ServiceDeskTicket
from app_db.notifications import list_notifications


def _ensure_user_at_id(user_id: int, *, role: str) -> None:
    """Ensure a user row exists at *user_id* with the desired *role*."""
    existing = db.session.get(User, user_id)
    if existing is not None:
        existing.role = role
        existing.is_active = True
        db.session.commit()
        db.session.expire_all()
        return

    dummy = User()
    dummy.set_password("Password1")
    hashed = dummy.password

    stmt = (
        pg_insert(User.__table__)
        .values(
            id=user_id,
            username=f"test_seed_user_{user_id}_{role}",
            email=f"test_seed_{user_id}_{role}@example.internal",
            role=role,
            is_active=True,
            password=hashed,
        )
        .on_conflict_do_update(
            index_elements=["id"],
            set_=dict(
                role=role,
                is_active=True,
                password=hashed,
            ),
        )
    )
    db.session.execute(stmt)
    db.session.commit()
    db.session.expire_all()



def test_service_desk_requires_login(client):
    response = client.get("/service-desk", follow_redirects=False)
    assert response.status_code == 302
    assert "login" in (response.location or "")


def test_service_desk_index_accessible(logged_in_admin_client):
    response = logged_in_admin_client.get("/service-desk")
    assert response.status_code == 200
    assert b"Service Desk" in response.data


def test_service_desk_create_page_includes_csrf(logged_in_admin_client):
    response = logged_in_admin_client.get("/service-desk/create")
    assert response.status_code == 200
    assert b'name="csrf_token"' in response.data