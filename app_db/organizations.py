"""Organization CRUD and bootstrapping helpers.

This repo intentionally uses runtime `ensure_*` helpers (not checked-in Alembic
migrations) for schema evolution. These functions are safe to call on every
startup (idempotent).
"""

from __future__ import annotations

from sqlalchemy import text

from app_db.base import db
from app_db.engine import get_sql_engine
from app_db.models import Organization

# Fixed UUID for deterministic initial seeding.
# (We still allow existing deployments to have an internal org already; those
# will be reused instead of overwriting.)
INTERNAL_ORG_UUID = "4e5f7a6c-0b9a-4e9f-9e5a-6d7f8a9b0c1d"
INTERNAL_ORG_DISPLAY_ID = "ORG-INT-001"
INTERNAL_ORG_TYPE = "internal"


def get_internal_org_id() -> str:
    """Return the UUID for the internal organization (creating it if missing)."""
    ensure_internal_org()
    return _get_internal_org_id_from_db()


def _get_internal_org_id_from_db() -> str:
    with get_sql_engine().connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT id
                FROM organizations
                WHERE org_type = :org_type
                AND status = 'active'
                LIMIT 1
                """
            ),
            {"org_type": INTERNAL_ORG_TYPE},
        ).fetchone()
    return row[0] if row else INTERNAL_ORG_UUID


def ensure_organizations_table() -> None:
    """Create `organizations` and add organization columns to other tables.

    Adds columns as nullable first; backfill runs next; then we enforce NOT NULL
    on customer-owned artifacts (tickets/changes).
    """
    with get_sql_engine().begin() as conn:
        # 1) Organizations anchor
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS organizations (
                    id VARCHAR(36) PRIMARY KEY,
                    org_id_display VARCHAR(50) UNIQUE NOT NULL,
                    org_type VARCHAR(16) NOT NULL,
                    legal_name VARCHAR(200) NOT NULL,
                    short_name VARCHAR(100) NOT NULL,
                    tax_id VARCHAR(64),
                    sla_tier VARCHAR(50) NOT NULL DEFAULT 'Standard',
                    status VARCHAR(32) NOT NULL DEFAULT 'active',
                    address_street VARCHAR(255),
                    city VARCHAR(100),
                    province VARCHAR(100),
                    postal_code VARCHAR(32),
                    website_url VARCHAR(255),
                    account_manager_id INTEGER REFERENCES "user"(id)
                )
                """
            )
        )
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_organizations_org_type ON organizations (org_type)"))
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_organizations_status ON organizations (status)"
            )
        )

        # 2) User anchor column (nullable)
        conn.execute(
            text(
                """
                ALTER TABLE "user"
                ADD COLUMN IF NOT EXISTS organization_id VARCHAR(36)
                REFERENCES organizations(id)
                ON DELETE SET NULL
                """
            )
        )

        # 3) Service desk tables
        conn.execute(
            text(
                """
                ALTER TABLE service_desk_tickets
                ADD COLUMN IF NOT EXISTS organization_id VARCHAR(36)
                REFERENCES organizations(id)
                ON DELETE RESTRICT
                """
            )
        )
        conn.execute(
            text(
                """
                ALTER TABLE service_desk_tickets
                ADD COLUMN IF NOT EXISTS is_customer_visible BOOLEAN NOT NULL DEFAULT false
                """
            )
        )

        # 4) Change management tables
        conn.execute(
            text(
                """
                ALTER TABLE change_requests
                ADD COLUMN IF NOT EXISTS organization_id VARCHAR(36)
                REFERENCES organizations(id)
                ON DELETE RESTRICT
                """
            )
        )
        conn.execute(
            text(
                """
                ALTER TABLE change_requests
                ADD COLUMN IF NOT EXISTS is_customer_visible BOOLEAN NOT NULL DEFAULT false
                """
            )
        )


def ensure_internal_org() -> None:
    """Ensure an `org_type='internal'` organization exists."""
    with get_sql_engine().begin() as conn:
        internal = conn.execute(
            text(
                """
                SELECT id
                FROM organizations
                WHERE org_type = :internal_type
                LIMIT 1
                """
            ),
            {"internal_type": INTERNAL_ORG_TYPE},
        ).fetchone()

        if internal:
            return

        conn.execute(
            text(
                """
                INSERT INTO organizations (
                    id,
                    org_id_display,
                    org_type,
                    legal_name,
                    short_name,
                    tax_id,
                    sla_tier,
                    status,
                    address_street,
                    city,
                    province,
                    postal_code,
                    website_url,
                    account_manager_id
                )
                VALUES (
                    :id,
                    :display_id,
                    :org_type,
                    :legal_name,
                    :short_name,
                    NULL,
                    'Standard',
                    'active',
                    NULL,
                    NULL,
                    NULL,
                    NULL,
                    NULL,
                    NULL
                )
                """
            ),
            {
                "id": INTERNAL_ORG_UUID,
                "display_id": INTERNAL_ORG_DISPLAY_ID,
                "org_type": INTERNAL_ORG_TYPE,
                "legal_name": "Internal Operations",
                "short_name": "Internal Operations",
            },
        )


def backfill_organization_ids() -> None:
    """Backfill organization_id to the internal org for existing rows."""
    internal_id = get_internal_org_id()
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                """
                UPDATE "user"
                SET organization_id = :internal_id
                WHERE organization_id IS NULL
                """
            ),
            {"internal_id": internal_id},
        )
        conn.execute(
            text(
                """
                UPDATE service_desk_tickets
                SET organization_id = :internal_id
                WHERE organization_id IS NULL
                """
            ),
            {"internal_id": internal_id},
        )
        conn.execute(
            text(
                """
                UPDATE change_requests
                SET organization_id = :internal_id
                WHERE organization_id IS NULL
                """
            ),
            {"internal_id": internal_id},
        )


def enforce_organization_not_null() -> None:
    """Enforce NOT NULL on customer-owned artifacts after backfill."""
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE service_desk_tickets ALTER COLUMN organization_id SET NOT NULL"
            )
        )
        conn.execute(
            text(
                "ALTER TABLE change_requests ALTER COLUMN organization_id SET NOT NULL"
            )
        )


# --- CRUD helpers for Admin UI ---


def list_organizations(
    *,
    search: str | None = None,
    org_type: str | None = None,
    status: str | None = None,
    per_page: int = 25,
    page: int = 1,
) -> dict[str, object]:
    q = Organization.query
    if search:
        term = f"%{search.strip().lower()}%"
        q = q.filter(
            db.or_(
                db.func.lower(Organization.legal_name).like(term),
                db.func.lower(Organization.short_name).like(term),
                db.func.lower(Organization.org_id_display).like(term),
            )
        )
    if org_type and org_type.strip():
        q = q.filter(Organization.org_type == org_type.strip().lower())
    if status and status.strip():
        q = q.filter(Organization.status == status.strip().lower())

    safe_per_page = max(1, min(100, int(per_page or 25)))
    safe_page = max(1, int(page or 1))

    total = q.count()
    items = (
        q.order_by(Organization.status.asc(), Organization.org_id_display.asc())
        .offset((safe_page - 1) * safe_per_page)
        .limit(safe_per_page)
        .all()
    )

    has_next = safe_page * safe_per_page < total
    has_prev = safe_page > 1
    total_pages = max(1, (total + safe_per_page - 1) // safe_per_page)

    return {
        "items": items,
        "total": total,
        "per_page": safe_per_page,
        "page": safe_page,
        "has_next": has_next,
        "has_prev": has_prev,
        "total_pages": total_pages,
    }


def get_organization_by_id(org_id: str) -> Organization | None:
    return Organization.query.get(org_id)


def create_organization(
    *,
    org_id_display: str,
    org_type: str,
    legal_name: str,
    short_name: str,
    tax_id: str | None = None,
    sla_tier: str = "Standard",
    status: str = "active",
    address_street: str | None = None,
    city: str | None = None,
    province: str | None = None,
    postal_code: str | None = None,
    website_url: str | None = None,
    account_manager_id: int | None = None,
) -> Organization:
    org = Organization(
        org_id_display=org_id_display.strip(),
        org_type=org_type.strip().lower(),
        legal_name=legal_name.strip(),
        short_name=short_name.strip(),
        tax_id=tax_id.strip() if tax_id else None,
        sla_tier=sla_tier.strip(),
        status=status.strip().lower(),
        address_street=address_street.strip() if address_street else None,
        city=city.strip() if city else None,
        province=province.strip() if province else None,
        postal_code=postal_code.strip() if postal_code else None,
        website_url=website_url.strip() if website_url else None,
        account_manager_id=account_manager_id,
    )
    db.session.add(org)
    db.session.commit()
    return org


def update_organization(
    org: Organization,
    *,
    org_id_display: str | None = None,
    org_type: str | None = None,
    legal_name: str | None = None,
    short_name: str | None = None,
    tax_id: str | None = None,
    sla_tier: str | None = None,
    status: str | None = None,
    address_street: str | None = None,
    city: str | None = None,
    province: str | None = None,
    postal_code: str | None = None,
    website_url: str | None = None,
    account_manager_id: int | None = None,
) -> Organization:
    if org_id_display is not None:
        org.org_id_display = org_id_display.strip()
    if org_type is not None:
        org.org_type = org_type.strip().lower()
    if legal_name is not None:
        org.legal_name = legal_name.strip()
    if short_name is not None:
        org.short_name = short_name.strip()
    if tax_id is not None:
        org.tax_id = tax_id.strip() if tax_id else None
    if sla_tier is not None:
        org.sla_tier = sla_tier.strip()
    if status is not None:
        org.status = status.strip().lower()
    if address_street is not None:
        org.address_street = address_street.strip() if address_street else None
    if city is not None:
        org.city = city.strip() if city else None
    if province is not None:
        org.province = province.strip() if province else None
    if postal_code is not None:
        org.postal_code = postal_code.strip() if postal_code else None
    if website_url is not None:
        org.website_url = website_url.strip() if website_url else None
    if account_manager_id is not None:
        org.account_manager_id = account_manager_id

    db.session.commit()
    return org


def soft_delete_organization(org: Organization) -> Organization:
    org.status = "inactive"
    db.session.commit()
    return org

