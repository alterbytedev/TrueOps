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


def test_service_desk_create_requires_title_and_description(logged_in_admin_client):
    response = logged_in_admin_client.post(
        "/service-desk/create",
        data={"title": "", "description": ""},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Title and description are required" in response.data


def test_service_desk_create_notifies_all_operators(
    logged_in_admin_client, app_context
):
    # Seed requester (mock auth uses id=1) and two operators.
    _ensure_user_at_id(1, role="admin")
    _ensure_user_at_id(3, role="operator")
    _ensure_user_at_id(4, role="operator")

    # Clear previous notifications to avoid cross-test contamination.
    for uid in (3, 4):
        db.session.execute(db.text("DELETE FROM user_notifications WHERE user_id = :uid"), {"uid": uid})
    db.session.commit()
    db.session.expire_all()

    unique_title = f"SD notify test {uuid.uuid4().hex[:8]}"
    response = logged_in_admin_client.post(
        "/service-desk/create",
        data={"title": unique_title, "description": "Created for notification test"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Service Desk ticket created." in response.data

    ticket = (
        ServiceDeskTicket.query.filter(ServiceDeskTicket.title == unique_title)
        .order_by(ServiceDeskTicket.id.desc())
        .first()
    )
    assert ticket is not None

    expected_type = "ticket_created_service_desk"
    expected_link = f"/service-desk/{ticket.id}"

    for uid in (3, 4):
        notifs = list_notifications(uid, limit=10, offset=0, unread_only=True)
        assert len(notifs) == 1
        assert notifs[0]["notification_type"] == expected_type
        assert notifs[0]["link_url"] == expected_link
