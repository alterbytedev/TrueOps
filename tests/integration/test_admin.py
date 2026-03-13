"""Integration tests for the admin blueprint.

Verifies that only admin users can access admin routes and that non-admin
users are denied.
"""


class TestAdminAccess:
    def test_admin_panel_requires_login(self, client):
        resp = client.get("/admin", follow_redirects=False)
        assert resp.status_code == 302

    def test_admin_panel_accessible_to_admin(self, logged_in_admin_client):
        resp = logged_in_admin_client.get("/admin")
        assert resp.status_code == 200
        assert b"Admin" in resp.data

    def test_admin_panel_denied_to_viewer(self, logged_in_viewer_client):
        resp = logged_in_viewer_client.get("/admin", follow_redirects=True)
        # Should be redirected to home with "Access denied" flash
        assert resp.status_code == 200
        assert b"Access denied" in resp.data or b"denied" in resp.data.lower()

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
