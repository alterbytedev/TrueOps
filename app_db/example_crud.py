from sqlalchemy import text

from app_db.engine import get_sql_engine


def ensure_example_crud_table():
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS example_crud_items (
                    id BIGSERIAL PRIMARY KEY,
                    name VARCHAR(150) NOT NULL,
                    description TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
        )


def update_item(
    item_id: int, name: str, description: str | None, updated_at=None
) -> bool:
    """Update an example_crud_items row. Returns True if a row was updated."""
    with get_sql_engine().begin() as conn:
        if updated_at is not None:
            result = conn.execute(
                text(
                    """
                    UPDATE example_crud_items
                    SET name = :name,
                        description = :description,
                        updated_at = :updated_at
                    WHERE id = :item_id
                    """
                ),
                {
                    "name": name,
                    "description": description,
                    "updated_at": updated_at,
                    "item_id": item_id,
                },
            )
        else:
            result = conn.execute(
                text(
                    """
                    UPDATE example_crud_items
                    SET name = :name,
                        description = :description,
                        updated_at = NOW()
                    WHERE id = :item_id
                    """
                ),
                {"name": name, "description": description, "item_id": item_id},
            )
        return result.rowcount > 0
