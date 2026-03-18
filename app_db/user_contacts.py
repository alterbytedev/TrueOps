"""User contact details schema guards and helpers.

This repo uses runtime `ensure_*` helpers instead of checked-in Alembic migrations
for schema evolution. Keep this module focused on DB-level column existence.
"""

from __future__ import annotations

from sqlalchemy import text

from app_db.engine import get_sql_engine


def ensure_user_contact_columns() -> None:
    """Ensure optional contact columns exist on the `user` table.

    Columns added:
    - phone_whatsapp (nullable)
    - teams_url (nullable)
    - zoom_url (nullable)
    - other_url (nullable)
    """

    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                '''
                ALTER TABLE IF EXISTS "user"
                ADD COLUMN IF NOT EXISTS phone_whatsapp VARCHAR(64)
                '''
            )
        )
        conn.execute(
            text(
                '''
                ALTER TABLE IF EXISTS "user"
                ADD COLUMN IF NOT EXISTS teams_url VARCHAR(512)
                '''
            )
        )
        conn.execute(
            text(
                '''
                ALTER TABLE IF EXISTS "user"
                ADD COLUMN IF NOT EXISTS zoom_url VARCHAR(512)
                '''
            )
        )
        conn.execute(
            text(
                '''
                ALTER TABLE IF EXISTS "user"
                ADD COLUMN IF NOT EXISTS other_url VARCHAR(512)
                '''
            )
        )

        # Normalize empty strings -> NULL (idempotent and safe).
        conn.execute(
            text(
                '''
                UPDATE "user"
                SET phone_whatsapp = NULL
                WHERE phone_whatsapp IS NOT NULL AND btrim(phone_whatsapp) = ''
                '''
            )
        )
        conn.execute(
            text(
                '''
                UPDATE "user"
                SET teams_url = NULL
                WHERE teams_url IS NOT NULL AND btrim(teams_url) = ''
                '''
            )
        )
        conn.execute(
            text(
                '''
                UPDATE "user"
                SET zoom_url = NULL
                WHERE zoom_url IS NOT NULL AND btrim(zoom_url) = ''
                '''
            )
        )
        conn.execute(
            text(
                '''
                UPDATE "user"
                SET other_url = NULL
                WHERE other_url IS NOT NULL AND btrim(other_url) = ''
                '''
            )
        )

