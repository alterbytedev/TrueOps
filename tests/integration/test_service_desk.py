"""Integration tests for the Service Desk blueprint."""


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
