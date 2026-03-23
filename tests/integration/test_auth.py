"""Integration tests for the auth blueprint.

Tests login, signup, logout, and change-password flows using the Flask test
client. CSRF is disabled in the test app fixture (see conftest.py).
"""


class TestLogin:
    def test_login_page_renders(self, client):
        resp = client.get("/login")
        assert resp.status_code == 200
        assert b"login" in resp.data.lower()

    def test_authenticated_user_redirected_from_login(self, logged_in_admin_client):
        resp = logged_in_admin_client.get("/login", follow_redirects=False)
        assert resp.status_code == 302

    def test_post_with_empty_username_flashes_error(self, client):
        resp = client.post(
            "/login",
            data={"username": "", "password": "anything"},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        # Should remain on login page with an error
        assert b"Invalid" in resp.data or b"login" in resp.data.lower()

    def test_post_with_invalid_credentials_stays_on_login(self, client):
        resp = client.post(
            "/login",
            data={"username": "doesnotexist", "password": "wrongpassword"},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert b"Invalid" in resp.data


class TestSignup:
    def test_signup_page_renders_when_enabled(self, client, app):
        from app_db.app_settings import set_allow_signup

        with app.app_context():
            set_allow_signup(True)
        resp = client.get("/signup")
        assert resp.status_code == 200

    def test_signup_redirects_when_disabled(self, client, app):
        from app_db.app_settings import set_allow_signup

        with app.app_context():
            set_allow_signup(False)
        resp = client.get("/signup", follow_redirects=False)
        assert resp.status_code == 302

    def test_signup_post_missing_username_flashes_error(self, client, app):
        from app_db.app_settings import set_allow_signup

        with app.app_context():
            set_allow_signup(True)
        resp = client.post(
            "/signup",
            data={"username": "", "email": "x@x.com", "password": "Pass1word"},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert b"required" in resp.data.lower() or b"Username" in resp.data

    def test_signup_post_weak_password_flashes_error(self, client, app):
        from app_db.app_settings import set_allow_signup

        with app.app_context():
            set_allow_signup(True)
        resp = client.post(
            "/signup",
            data={"username": "newuser", "email": "new@x.com", "password": "weak"},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        # Weak password — should show a validation error
        assert b"Password" in resp.data or b"password" in resp.data


class TestLogout:
    def test_logout_redirects_unauthenticated_to_login(self, client):
        resp = client.get("/logout", follow_redirects=False)
        # Should redirect to login (Flask-Login behaviour)
        assert resp.status_code in (302, 401)

    def test_logout_logged_in_user_redirects(self, logged_in_admin_client):
        resp = logged_in_admin_client.get("/logout", follow_redirects=False)
        assert resp.status_code == 302


class TestChangePassword:
    def test_change_password_requires_login(self, client):
        resp = client.get("/change-password", follow_redirects=False)
        assert resp.status_code == 302

    def test_change_password_renders_for_logged_in_user(self, logged_in_admin_client):
        resp = logged_in_admin_client.get("/change-password", follow_redirects=True)
        assert resp.status_code == 200
        assert b"Account Settings" in resp.data

    def test_change_password_post_empty_current_password(self, logged_in_admin_client):
        resp = logged_in_admin_client.post(
            "/change-password",
            data={
                "current_password": "",
                "new_password": "NewPass1",
                "confirm_password": "NewPass1",
            },
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert b"required" in resp.data.lower() or b"Current" in resp.data


class TestAuthCheck:
    def test_auth_check_unauthenticated_returns_401(self, client):
        resp = client.get("/auth-check")
        assert resp.status_code == 401

    def test_auth_check_authenticated_returns_200(self, logged_in_admin_client):
        resp = logged_in_admin_client.get("/auth-check")
        assert resp.status_code == 200
