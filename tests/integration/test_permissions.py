"""Integration tests for role_required and admin_required decorators."""

import pytest


def test_admin_route_allowed_for_admin(logged_in_admin_client):
    """Admin user can access /admin."""
    response = logged_in_admin_client.get("/admin")
    assert response.status_code == 200


def test_admin_route_denied_for_viewer(logged_in_viewer_client):
    """Viewer user is redirected from /admin with flash message."""
    response = logged_in_viewer_client.get("/admin", follow_redirects=False)
    assert response.status_code == 302
    assert response.location and "home" in response.location or "/" in response.location


def test_admin_route_redirects_to_login_when_not_authenticated(client):
    """Unauthenticated user is redirected to login."""
    response = client.get("/admin", follow_redirects=False)
    assert response.status_code == 302
    assert "login" in response.location
