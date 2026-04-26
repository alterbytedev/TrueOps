"""Unit tests for app_db.rbac — dynamic role-to-capability mapping."""

import pytest

from app_db import db
from app_db.models import Organization, User
from app_db.rbac import (
    create_role,
    delete_role,
    ensure_rbac_tables,
    get_all_capabilities,
    get_all_role_capability_matrix,
    get_known_roles,
    get_role_capabilities,
    get_users_with_role,
    set_role_capabilities,
)


@pytest.fixture
def app_with_rbac(app):
    """Create app with RBAC tables initialized."""
    with app.app_context():
        ensure_rbac_tables()
        yield app


@pytest.fixture
def cleanup_custom_roles(app_with_rbac):
    """Track and clean up custom roles created during tests."""
    test_roles = []

    yield test_roles

    # Cleanup: delete all custom test roles after test completes
    if test_roles:
        with app_with_rbac.app_context():
            from app_db.rbac import delete_role, get_known_roles

            for role_name in test_roles:
                try:
                    known = get_known_roles()
                    if role_name in known:
                        delete_role(role_name)
                except Exception:
                    # Role may have already been deleted or be a system role
                    pass


def test_ensure_rbac_tables_creates_tables(app_with_rbac):
    """ensure_rbac_tables creates tables and seeds system capabilities."""
    with app_with_rbac.app_context():
        caps = get_all_capabilities()
        assert len(caps) == 11
        assert any(c["key"] == "can_manage_docs" for c in caps)
        assert any(c["key"] == "admin_access" for c in caps)
        assert any(c["is_system"] for c in caps)


def test_ensure_rbac_tables_idempotent(app_with_rbac):
    """ensure_rbac_tables is idempotent (calling twice doesn't duplicate)."""
    with app_with_rbac.app_context():
        caps_before = get_all_capabilities()
        ensure_rbac_tables()
        caps_after = get_all_capabilities()
        assert len(caps_before) == len(caps_after)


def test_get_role_capabilities_system_role(app_with_rbac):
    """get_role_capabilities returns frozenset for a system role."""
    with app_with_rbac.app_context():
        admin_caps = get_role_capabilities("admin")
        assert isinstance(admin_caps, frozenset)
        assert "admin_access" in admin_caps
        assert len(admin_caps) > 0

        editor_caps = get_role_capabilities("editor")
        assert isinstance(editor_caps, frozenset)
        assert "can_manage_docs" in editor_caps
        assert "service_desk_staff" in editor_caps


def test_get_role_capabilities_unknown_role(app_with_rbac):
    """get_role_capabilities returns empty frozenset for unknown role."""
    with app_with_rbac.app_context():
        unknown_caps = get_role_capabilities("nonexistent_role")
        assert unknown_caps == frozenset()


def test_get_all_capabilities(app_with_rbac):
    """get_all_capabilities returns list of dicts with all fields."""
    with app_with_rbac.app_context():
        caps = get_all_capabilities()
        assert isinstance(caps, list)
        assert len(caps) == 11
        for cap in caps:
            assert "key" in cap
            assert "label" in cap
            assert "description" in cap
            assert "is_system" in cap
            assert cap["is_system"] is True


def test_get_all_role_capability_matrix(app_with_rbac):
    """get_all_role_capability_matrix returns dict of role → set of capability keys."""
    with app_with_rbac.app_context():
        matrix = get_all_role_capability_matrix()
        assert isinstance(matrix, dict)
        assert "admin" in matrix
        assert "editor" in matrix
        assert isinstance(matrix["admin"], set)
        assert "admin_access" in matrix["admin"]
        assert "can_manage_docs" in matrix["editor"]


def test_set_role_capabilities(app_with_rbac):
    """set_role_capabilities replaces a role's capabilities atomically."""
    with app_with_rbac.app_context():
        # Start with editor having multiple capabilities
        before = get_role_capabilities("editor")
        assert len(before) > 1

        # Set editor to only one capability
        new_caps = ["can_manage_docs"]
        set_role_capabilities("editor", new_caps)

        # Verify change took effect
        after = get_role_capabilities("editor")
        assert after == frozenset(new_caps)


def test_set_role_capabilities_admin_protected(app_with_rbac):
    """set_role_capabilities raises ValueError when attempting to modify admin."""
    with (
        app_with_rbac.app_context(),
        pytest.raises(ValueError, match="Admin role capabilities cannot be modified"),
    ):
        set_role_capabilities("admin", ["service_desk_staff"])


def test_set_role_capabilities_empty(app_with_rbac):
    """set_role_capabilities can clear all capabilities from a role."""
    with app_with_rbac.app_context():
        set_role_capabilities("viewer", [])
        result = get_role_capabilities("viewer")
        assert result == frozenset()


def test_create_role(app_with_rbac):
    """create_role validates and logs a new custom role."""
    with app_with_rbac.app_context():
        # Should not raise
        create_role("custom_viewer")


def test_create_role_invalid_name(app_with_rbac):
    """create_role raises ValueError for invalid role names."""
    with app_with_rbac.app_context():
        # Empty name
        with pytest.raises(ValueError):
            create_role("")

        # Invalid characters
        with pytest.raises(ValueError):
            create_role("invalid-role")

        # Starts with number
        with pytest.raises(ValueError):
            create_role("1invalid")


def test_create_role_system_role_protected(app_with_rbac):
    """create_role raises ValueError when attempting to recreate a system role."""
    with app_with_rbac.app_context():
        with pytest.raises(ValueError, match="is a system role"):
            create_role("admin")

        with pytest.raises(ValueError, match="is a system role"):
            create_role("editor")


def test_create_role_duplicate(app_with_rbac, cleanup_custom_roles):
    """create_role raises ValueError when attempting to create duplicate role."""
    with app_with_rbac.app_context():
        # Assign a capability to the role to make it "exist" in the system
        cleanup_custom_roles.append("custom_role1")
        set_role_capabilities("custom_role1", ["can_manage_docs"])
        with pytest.raises(ValueError, match="already exists"):
            create_role("custom_role1")


def test_delete_role(app_with_rbac):
    """delete_role removes a custom role if no users assigned."""
    with app_with_rbac.app_context():
        # Create the role by assigning it a capability
        set_role_capabilities("temp_role", ["can_manage_docs"])
        assert "temp_role" in get_known_roles()

        delete_role("temp_role")
        assert "temp_role" not in get_known_roles()


def test_delete_role_system_protected(app_with_rbac):
    """delete_role raises ValueError when attempting to delete system role."""
    with app_with_rbac.app_context():
        with pytest.raises(ValueError, match="System role"):
            delete_role("admin")

        with pytest.raises(ValueError, match="System role"):
            delete_role("viewer")


def test_delete_role_with_users(app, app_with_rbac, cleanup_custom_roles):
    """delete_role raises ValueError if users are assigned to the role."""
    with app_with_rbac.app_context():
        # Create custom role and assign a user to it
        cleanup_custom_roles.append("custom_role_with_users")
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

        set_role_capabilities("custom_role_with_users", ["can_manage_docs"])

        user = User(
            username="testuser",
            email="test@example.com",
            role="custom_role_with_users",
            organization_id=org.id,
        )
        user.set_password("TestPassword123!")
        db.session.add(user)
        db.session.commit()

        # Attempt to delete should fail
        with pytest.raises(ValueError, match="Cannot delete role.*user"):
            delete_role("custom_role_with_users")

        # Clean up
        db.session.delete(user)
        db.session.commit()


def test_get_known_roles(app_with_rbac, cleanup_custom_roles):
    """get_known_roles returns all system and custom roles."""
    with app_with_rbac.app_context():
        roles = get_known_roles()
        # Should include system roles
        assert "admin" in roles
        assert "viewer" in roles
        assert "editor" in roles

        # Add custom role by assigning it a capability
        custom_role = "my_unique_custom_role_" + str(id(app_with_rbac))
        cleanup_custom_roles.append(custom_role)
        set_role_capabilities(custom_role, ["can_manage_docs"])
        roles_after = get_known_roles()
        assert custom_role in roles_after


def test_get_users_with_role(app, app_with_rbac):
    """get_users_with_role returns count of users with a role."""
    with app_with_rbac.app_context():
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

        # Create users with admin role
        user1 = User(
            username="admin1",
            email="admin1@example.com",
            role="admin",
            organization_id=org.id,
        )
        user1.set_password("TestPassword123!")
        user2 = User(
            username="admin2",
            email="admin2@example.com",
            role="admin",
            organization_id=org.id,
        )
        user2.set_password("TestPassword123!")
        db.session.add(user1)
        db.session.add(user2)
        db.session.commit()

        count = get_users_with_role("admin")
        assert count >= 2

        # Clean up
        db.session.delete(user1)
        db.session.delete(user2)
        db.session.commit()


def test_system_capabilities_seeded_correctly(app_with_rbac):
    """System capabilities are seeded from user_roles.py frozensets."""
    with app_with_rbac.app_context():
        caps = get_all_capabilities()
        cap_keys = [c["key"] for c in caps]

        # All 11 system capabilities should be seeded
        expected_keys = [
            "service_desk_staff",
            "can_manage_docs",
            "change_full_crud",
            "change_approve_stage1",
            "change_approve_stage2",
            "can_mark_change_complete",
            "admin_access",
            "can_view_admin",
            "auditor_access",
            "requestor_access",
            "shift_manage",
        ]
        for key in expected_keys:
            assert key in cap_keys, f"System capability {key} not seeded"
