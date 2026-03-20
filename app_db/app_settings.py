"""Simple key-value app settings (e.g. allow_signup). Admin-only writes."""

from sqlalchemy import text

from app_db.engine import get_sql_engine

KEY_ALLOW_SIGNUP = "allow_signup"

# Service Desk SLA target hours by priority (defaults)
SLA_KEYS = (
    "sla_target_critical_hours",
    "sla_target_high_hours",
    "sla_target_medium_hours",
    "sla_target_low_hours",
)
SLA_DEFAULT_HOURS = {"critical": 4, "high": 8, "medium": 24, "low": 72}


def ensure_app_settings_table():
    """Create app_settings table and default row if missing."""
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS app_settings (
                    key VARCHAR(64) PRIMARY KEY,
                    value VARCHAR(256) NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO app_settings (key, value)
                VALUES (:key, 'true')
                ON CONFLICT (key) DO NOTHING
                """
            ),
            {"key": KEY_ALLOW_SIGNUP},
        )
        for key, default in (
            ("sla_target_critical_hours", "4"),
            ("sla_target_high_hours", "8"),
            ("sla_target_medium_hours", "24"),
            ("sla_target_low_hours", "72"),
        ):
            conn.execute(
                text(
                    """
                    INSERT INTO app_settings (key, value)
                    VALUES (:key, :value)
                    ON CONFLICT (key) DO NOTHING
                    """
                ),
                {"key": key, "value": default},
            )


def get_allow_signup() -> bool:
    """Return True if new sign ups are allowed, else False. Default True."""
    with get_sql_engine().connect() as conn:
        row = conn.execute(
            text("SELECT value FROM app_settings WHERE key = :key"),
            {"key": KEY_ALLOW_SIGNUP},
        ).fetchone()
    if not row:
        return True
    return (row[0] or "").strip().lower() in ("1", "true", "yes")


def set_allow_signup(allowed: bool) -> None:
    """Set whether new sign ups are allowed. Admin-only."""
    value = "true" if allowed else "false"
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO app_settings (key, value)
                VALUES (:key, :value)
                ON CONFLICT (key) DO UPDATE SET value = :value
                """
            ),
            {"key": KEY_ALLOW_SIGNUP, "value": value},
        )


def _get_setting(key: str) -> str | None:
    with get_sql_engine().connect() as conn:
        row = conn.execute(
            text("SELECT value FROM app_settings WHERE key = :key"),
            {"key": key},
        ).fetchone()
    return row[0] if row else None


def get_sla_target_hours(priority: str) -> float:
    """Return SLA target in hours for the given priority. Uses defaults when not set."""
    key_map = {
        "critical": "sla_target_critical_hours",
        "high": "sla_target_high_hours",
        "medium": "sla_target_medium_hours",
        "low": "sla_target_low_hours",
    }
    key = key_map.get((priority or "").lower(), "sla_target_medium_hours")
    default = SLA_DEFAULT_HOURS.get((priority or "").lower(), 24)
    raw = _get_setting(key)
    if raw is None:
        return float(default)
    try:
        return max(0.25, float(str(raw).strip()))
    except (ValueError, TypeError):
        return float(default)


def set_sla_target_hours(priority: str, hours: float) -> None:
    """Set SLA target hours for a priority. Admin-only."""
    key_map = {
        "critical": "sla_target_critical_hours",
        "high": "sla_target_high_hours",
        "medium": "sla_target_medium_hours",
        "low": "sla_target_low_hours",
    }
    key = key_map.get((priority or "").lower())
    if not key:
        return
    value = str(max(0.25, min(720, hours)))
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO app_settings (key, value)
                VALUES (:key, :value)
                ON CONFLICT (key) DO UPDATE SET value = :value
                """
            ),
            {"key": key, "value": value},
        )
