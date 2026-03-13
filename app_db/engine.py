"""Shared SQLAlchemy engine for raw SQL feature queries.

Use this engine for feature-scoped tables, complex joins, aggregations, and
reporting queries where the ORM overhead is not needed.

    from app_db import get_sql_engine
    from sqlalchemy import text

    with get_sql_engine().connect() as conn:
        rows = conn.execute(text("SELECT * FROM my_table")).mappings().all()

    with get_sql_engine().begin() as conn:   # auto-commits on exit
        conn.execute(text("INSERT INTO my_table (col) VALUES (:val)"), {"val": "x"})
"""

from __future__ import annotations

from sqlalchemy import Engine, create_engine

from app_db.config import build_database_uri

_sql_engine: Engine | None = None


def get_sql_engine() -> Engine:
    """Return the shared SQLAlchemy engine, creating it on first call.

    The engine is a module-level singleton; connection pooling is handled
    automatically by SQLAlchemy. ``pool_pre_ping=True`` ensures stale
    connections are recycled before use.
    """
    global _sql_engine
    if _sql_engine is None:
        _sql_engine = create_engine(
            build_database_uri(),
            future=True,
            pool_pre_ping=True,
        )
    return _sql_engine
