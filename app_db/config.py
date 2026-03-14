"""Database URI builder from environment variables.

Supports two configuration styles:

- Single ``DATABASE_URL`` environment variable (preferred).
- Individual ``DB_USER``, ``DB_PASSWORD``, ``DB_HOST``, ``DB_PORT``, ``DB_NAME``
  variables (alternative).

Raises ``RuntimeError`` on startup if neither set of variables is present.
"""

from __future__ import annotations

import os


def build_database_uri() -> str:
    """Build and return the SQLAlchemy database URI from environment variables.

    Checks ``DATABASE_URL`` first; falls back to constructing a URI from the
    individual ``DB_*`` variables.

    Returns:
        A ``postgresql+psycopg2://`` connection string.

    Raises:
        RuntimeError: When neither ``DATABASE_URL`` nor all ``DB_*`` variables
            are set.
    """
    database_url = os.environ.get("DATABASE_URL")
    if database_url:
        # Remove unsupported 'schema' parameter if present to avoid psycopg2.ProgrammingError
        if "?schema=" in database_url:
            database_url = database_url.split("?schema=")[0]
        elif "&schema=" in database_url:
            # Handle case where it's not the only parameter
            import re
            database_url = re.sub(r"[&?]schema=[^&]*", "", database_url)
        return database_url

    db_user = os.environ.get("DB_USER")
    db_password = os.environ.get("DB_PASSWORD")
    db_host = os.environ.get("DB_HOST")
    db_port = os.environ.get("DB_PORT")
    db_name = os.environ.get("DB_NAME")

    if not all([db_user, db_password, db_host, db_port, db_name]):
        raise RuntimeError(
            "Missing PostgreSQL configuration. Set DATABASE_URL or "
            "DB_USER/DB_PASSWORD/DB_HOST/DB_PORT/DB_NAME."
        )

    return (
        f"postgresql+psycopg2://{db_user}:{db_password}"
        f"@{db_host}:{db_port}/{db_name}"
    )
