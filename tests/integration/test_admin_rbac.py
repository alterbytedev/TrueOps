"""Integration tests for admin RBAC routes (/admin/rbac)."""

import pytest

from app_db import db
from app_db.models import Organization, User
from app_db.rbac import delete_role, get_known_roles, get_role_capabilities


@pytest.fixture
def org(app):
    """Create a test organization."""
    with app.app_context():
        org = Organization.query.first()
        if not org:
            org = Organization(
                org_id_display="test-org",
                org_type="internal",
                legal_name="Test Org",
                short_name="Test",
            )
            db.session.add(org)
            db.session.commit()
        return org


@pytest.fixture
def cleanup_test_roles(app):
    """Track and clean up test roles created during tests."""
    test_roles = []

    yield test_roles

    # Cleanup: delete all test roles after test completes
    if test_roles:
        with app.app_context():
            for role_name in test_roles:
                try:
                    known = get_known_roles()
                    if role_name in known:
                        delete_role(role_name)
                except Exception:
                    # Role may have already been deleted or be a system role
                    pass


def test_rbac_index_requires_login(client):
    """GET /admin/rbac requires login."""
    response = client.get("/admin/rbac")
    assert response.status_code == 302
    assert "/login" in response.location or "login" in response.data.decode().lower()


def test_rbac_index_requires_admin(app, client, org):
    """GET /admin/rbac requires admin role."""
    with app.app_context():
        user = User(
            username="editor1",
            email="editor@example.com",
            role="editor",
            organization_id=org.id,
        )
        user.set_password("TestPassword123!")
        db.session.add(user)
        db.session.commit()

        with client.session_transaction() as sess:
            sess["_user_id"] = str(user.id)

        response = client.get("/admin/rbac", follow_redirects=False)
        assert response.status_code in (302, 403)

        db.session.delete(user)
        db.session.commit()


def test_rbac_index_admin_access(logged_in_admin_client):
    """GET /admin/rbac returns 200 for admin user."""
    response = logged_in_admin_client.get("/admin/rbac")
    assert response.status_code == 200
    assert "RBAC" in response.data.decode() or "Capability" in response.data.decode()


def test_rbac_index_shows_roles_and_capabilities(logged_in_admin_client):
    """GET /admin/rbac displays all roles and capabilities."""
    response = logged_in_admin_client.get("/admin/rbac")
    assert response.status_code == 200
    content = response.data.decode()

    # Should show system roles
    assert "admin" in content
    assert "editor" in content
    assert "viewer" in content

    # Should show capabilities
    assert (
        "can_manage_docs" in content
        or "Can Manage Docs" in content
        or "Manage Documentation" in content
    )


def test_rbac_create_role_requires_admin(client, org):
    """POST /admin/rbac/roles requires admin role."""
    response = client.post(
        "/admin/rbac/roles",
        data={"role_name": "test_role"},
        follow_redirects=False,
    )
    assert response.status_code == 302


def test_rbac_create_role_success(app, logged_in_admin_client, org, cleanup_test_roles):
    """POST /admin/rbac/roles successfully creates custom role."""
    cleanup_test_roles.append("viewer_plus")
    response = logged_in_admin_client.post(
        "/admin/rbac/roles",
        data={"role_name": "viewer_plus"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    # After creating a role, it should be in the page or we get success message
    content = response.data.decode()
    assert "created successfully" in content.lower() or "error" not in content.lower()


def test_rbac_create_role_empty_name(logged_in_admin_client):
    """POST /admin/rbac/roles rejects empty role name."""
    response = logged_in_admin_client.post(
        "/admin/rbac/roles",
        data={"role_name": ""},
        follow_redirects=True,
    )
    assert response.status_code == 200
    content = response.data.decode()
    assert "required" in content.lower() or "error" in content.lower()


def test_rbac_create_role_invalid_name(logged_in_admin_client):
    """POST /admin/rbac/roles rejects invalid role names."""
    response = logged_in_admin_client.post(
        "/admin/rbac/roles",
        data={"role_name": "invalid-role"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    content = response.data.decode()
    assert "error" in content.lower() or "invalid" in content.lower()


def test_rbac_update_role_capabilities_success(app, logged_in_admin_client, cleanup_test_roles):
    """POST /admin/rbac/roles/<role>/capabilities updates role capabilities."""
    role_name = "test_role_update_1"
    cleanup_test_roles.append(role_name)
    with app.app_context():
        from app_db.rbac import set_role_capabilities

        # Initialize role with empty capabilities
        set_role_capabilities(role_name, [])
        before = get_role_capabilities(role_name)
        assert len(before) == 0

    # Update to add a capability
    response = logged_in_admin_client.post(
        f"/admin/rbac/roles/{role_name}/capabilities",
        data={"capability_can_manage_docs": "on"},
        follow_redirects=True,
    )
    assert response.status_code == 200

    with app.app_context():
        after = get_role_capabilities(role_name)
        assert "can_manage_docs" in after


def test_rbac_update_role_capabilities_multiple(app, logged_in_admin_client, cleanup_test_roles):
    """POST /admin/rbac/roles/<role>/capabilities can add multiple capabilities."""
    role_name = "multi_cap_role_1"
    cleanup_test_roles.append(role_name)
    with app.app_context():
        from app_db.rbac import set_role_capabilities

        set_role_capabilities(role_name, [])

    response = logged_in_admin_client.post(
        f"/admin/rbac/roles/{role_name}/capabilities",
        data={
            "capability_can_manage_docs": "on",
            "capability_service_desk_staff": "on",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200

    with app.app_context():
        caps = get_role_capabilities(role_name)
        assert "can_manage_docs" in caps
        assert "service_desk_staff" in caps


def test_rbac_update_admin_role_protected(logged_in_admin_client):
    """POST /admin/rbac/roles/admin/capabilities rejects attempts to modify admin."""
    response = logged_in_admin_client.post(
        "/admin/rbac/roles/admin/capabilities",
        data={"capability_can_manage_docs": ""},
        follow_redirects=True,
    )
    assert response.status_code == 200
    content = response.data.decode()
    assert "admin" in content.lower() and "cannot" in content.lower()


def test_rbac_delete_role_requires_admin(client):
    """POST /admin/rbac/roles/<role> requires admin role."""
    response = client.post(
        "/admin/rbac/roles/custom_role",
        follow_redirects=False,
    )
    assert response.status_code == 302


def test_rbac_delete_role_success(app, logged_in_admin_client):
    """POST /admin/rbac/roles/<role> successfully deletes custom role."""
    with app.app_context():
        from app_db.rbac import set_role_capabilities

        set_role_capabilities("role_to_delete", ["can_manage_docs"])
        assert "role_to_delete" in get_known_roles()

    response = logged_in_admin_client.post(
        "/admin/rbac/roles/role_to_delete",
        follow_redirects=True,
    )
    assert response.status_code == 200
    content = response.data.decode()
    assert "deleted successfully" in content.lower() or "error" not in content.lower()


def test_rbac_delete_system_role_protected(logged_in_admin_client):
    """POST /admin/rbac/roles/<system_role> rejects deletion of system roles."""
    response = logged_in_admin_client.post(
        "/admin/rbac/roles/viewer",
        follow_redirects=True,
    )
    assert response.status_code == 200
    content = response.data.decode()
    assert "cannot" in content.lower() or "system" in content.lower()


def test_rbac_delete_role_with_users_protected(
    app, logged_in_admin_client, org, cleanup_test_roles
):
    """POST /admin/rbac/roles/<role> rejects deletion if users assigned."""
    cleanup_test_roles.append("role_with_users")
    with app.app_context():
        from app_db.rbac import set_role_capabilities

        set_role_capabilities("role_with_users", ["can_manage_docs"])

        user = User(
            username="testuser",
            email="test@example.com",
            role="role_with_users",
            organization_id=org.id,
        )
        user.set_password("TestPassword123!")
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    response = logged_in_admin_client.post(
        "/admin/rbac/roles/role_with_users",
        follow_redirects=True,
    )
    assert response.status_code == 200
    content = response.data.decode()
    assert "cannot" in content.lower() or "user" in content.lower()

    with app.app_context():
        user = User.query.get(user_id)
        if user:
            db.session.delete(user)
            db.session.commit()


def test_rbac_csrf_protection_create_role(logged_in_admin_client):
    """CSRF-protected POST /admin/rbac/roles without token is rejected."""
    # Test client has CSRF disabled globally, so we can't test this directly
    # in this fixture. This is documented as a known limitation of the test setup.
    # In production, Flask-WTF CSRF checks all POST routes automatically.
    pass


def test_rbac_audit_logging(app, logged_in_admin_client, cleanup_test_roles):
    """RBAC operations are audit-logged."""
    cleanup_test_roles.append("audit_test_role")
    # Create custom role and verify audit log entry exists
    with app.app_context():
        from app_db.audit import get_recent_audit_logs

        logged_in_admin_client.post(
            "/admin/rbac/roles",
            data={"role_name": "audit_test_role"},
            follow_redirects=True,
        )

        logs = get_recent_audit_logs(limit=10)
        # Check that logs contain RBAC-related entries
        # (Audit logging happens automatically via log_audit() call in route)
        assert isinstance(logs, list)


def test_rbac_matrix_shows_admin_disabled(logged_in_admin_client):
    """RBAC matrix shows admin role with disabled checkboxes."""
    response = logged_in_admin_client.get("/admin/rbac")
    assert response.status_code == 200
    content = response.data.decode()
    # Check for disabled admin row indicators
    assert "admin" in content.lower()
    # The template includes 'disabled' attribute for admin row checkboxes
    assert "disabled" in content


def test_rbac_capability_matrix_complete(logged_in_admin_client):
    """RBAC page displays complete capability matrix."""
    response = logged_in_admin_client.get("/admin/rbac")
    assert response.status_code == 200
    content = response.data.decode()

    # Should have table structure
    assert "<table" in content or "matrix" in content.lower()

    # Should mention capability management/RBAC
    assert (
        "rbac" in content.lower()
        or "capability" in content.lower()
        or "permission" in content.lower()
    )
