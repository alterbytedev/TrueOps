"""Shift Scheduler: config, templates, and assignments for operator shift planning."""

from __future__ import annotations

from datetime import date, time
from typing import List, Optional

from sqlalchemy import text

from app_db.base import db
from app_db.engine import get_sql_engine
from app_db.models import (
    ShiftAssignment,
    ShiftScheduleConfig,
    ShiftTemplate,
    User,
)
from app_db.user_roles import ROLES_SERVICE_DESK_STAFF


WORK_MODE_24H = "24h"
WORK_MODE_BUSINESS_HOURS = "business_hours"


def ensure_shift_scheduler_tables() -> None:
    """Ensure shift scheduler tables exist. Idempotent."""
    with get_sql_engine().begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS shift_schedule_config (
                    id SERIAL PRIMARY KEY,
                    work_mode VARCHAR(32) NOT NULL DEFAULT '24h',
                    business_start_time TIME,
                    business_end_time TIME,
                    timezone VARCHAR(64) NOT NULL DEFAULT 'UTC',
                    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS shift_templates (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(100) NOT NULL,
                    start_time TIME NOT NULL,
                    end_time TIME NOT NULL,
                    color VARCHAR(20)
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS shift_assignments (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
                    shift_template_id INTEGER NOT NULL REFERENCES shift_templates(id) ON DELETE CASCADE,
                    date DATE NOT NULL,
                    created_by INTEGER NOT NULL REFERENCES "user"(id),
                    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
                    CONSTRAINT uq_shift_assignments_user_date UNIQUE (user_id, date)
                )
                """
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_shift_assignments_user_id ON shift_assignments (user_id)"
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_shift_assignments_shift_template_id ON shift_assignments (shift_template_id)"
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_shift_assignments_date ON shift_assignments (date)"
            )
        )


def _ensure_config_row() -> None:
    """Ensure at least one config row exists (call within app context after ensure_shift_scheduler_tables)."""
    if ShiftScheduleConfig.query.first() is None:
        cfg = ShiftScheduleConfig(work_mode=WORK_MODE_24H, timezone="UTC")
        db.session.add(cfg)
        db.session.commit()


# --- Config CRUD ---

def get_shift_config() -> Optional[ShiftScheduleConfig]:
    """Return the singleton shift schedule config, or None."""
    return ShiftScheduleConfig.query.first()


def update_shift_config(
    *,
    work_mode: Optional[str] = None,
    business_start_time: Optional[time] = None,
    business_end_time: Optional[time] = None,
    timezone: Optional[str] = None,
) -> ShiftScheduleConfig:
    """Update shift config. Creates row if missing. Returns the config."""
    cfg = get_shift_config()
    if cfg is None:
        cfg = ShiftScheduleConfig(work_mode=WORK_MODE_24H, timezone="UTC")
        db.session.add(cfg)
    if work_mode is not None:
        cfg.work_mode = work_mode
    if business_start_time is not None:
        cfg.business_start_time = business_start_time
    if business_end_time is not None:
        cfg.business_end_time = business_end_time
    if timezone is not None:
        cfg.timezone = timezone
    db.session.commit()
    return cfg


# --- Shift templates CRUD ---

def list_shift_templates() -> List[ShiftTemplate]:
    """Return all shift templates ordered by start_time."""
    return ShiftTemplate.query.order_by(ShiftTemplate.start_time).all()


def get_shift_template(template_id: int) -> Optional[ShiftTemplate]:
    """Return shift template by id."""
    return ShiftTemplate.query.get(template_id)


def create_shift_template(
    name: str,
    start_time: time,
    end_time: time,
    color: Optional[str] = None,
) -> ShiftTemplate:
    """Create a shift template."""
    t = ShiftTemplate(name=name, start_time=start_time, end_time=end_time, color=color)
    db.session.add(t)
    db.session.commit()
    return t


def update_shift_template(
    template_id: int,
    *,
    name: Optional[str] = None,
    start_time: Optional[time] = None,
    end_time: Optional[time] = None,
    color: Optional[str] = None,
) -> Optional[ShiftTemplate]:
    """Update shift template. Returns the template or None if not found."""
    t = ShiftTemplate.query.get(template_id)
    if t is None:
        return None
    if name is not None:
        t.name = name
    if start_time is not None:
        t.start_time = start_time
    if end_time is not None:
        t.end_time = end_time
    if color is not None:
        t.color = color
    db.session.commit()
    return t


def delete_shift_template(template_id: int) -> bool:
    """Delete shift template. Returns True if deleted."""
    t = ShiftTemplate.query.get(template_id)
    if t is None:
        return False
    db.session.delete(t)
    db.session.commit()
    return True


# --- Assignments CRUD ---

def list_assignments(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> List[ShiftAssignment]:
    """List assignments in optional date range. If no range, returns all."""
    q = ShiftAssignment.query
    if start_date is not None:
        q = q.filter(ShiftAssignment.date >= start_date)
    if end_date is not None:
        q = q.filter(ShiftAssignment.date <= end_date)
    return q.order_by(ShiftAssignment.date, ShiftAssignment.user_id).all()


def get_assignment(assignment_id: int) -> Optional[ShiftAssignment]:
    """Return assignment by id."""
    return ShiftAssignment.query.get(assignment_id)


def create_assignment(
    user_id: int,
    shift_template_id: int,
    assignment_date: date,
    created_by: int,
) -> ShiftAssignment:
    """Create a shift assignment. Replaces any existing assignment for same user+date."""
    existing = ShiftAssignment.query.filter_by(user_id=user_id, date=assignment_date).first()
    if existing:
        db.session.delete(existing)
    a = ShiftAssignment(
        user_id=user_id,
        shift_template_id=shift_template_id,
        date=assignment_date,
        created_by=created_by,
    )
    db.session.add(a)
    db.session.commit()
    return a


def update_assignment(
    assignment_id: int,
    *,
    shift_template_id: Optional[int] = None,
) -> Optional[ShiftAssignment]:
    """Update assignment (e.g. change template). Returns assignment or None."""
    a = ShiftAssignment.query.get(assignment_id)
    if a is None:
        return None
    if shift_template_id is not None:
        a.shift_template_id = shift_template_id
    db.session.commit()
    return a


def delete_assignment(assignment_id: int) -> bool:
    """Delete assignment. Returns True if deleted."""
    a = ShiftAssignment.query.get(assignment_id)
    if a is None:
        return False
    db.session.delete(a)
    db.session.commit()
    return True


def get_assignable_users() -> List[User]:
    """Return active users whose role is in ROLES_SERVICE_DESK_STAFF (assignable to shifts)."""
    return (
        User.query.filter(
            User.role.in_(ROLES_SERVICE_DESK_STAFF),
            User.is_active == True,
        )
        .order_by(User.username)
        .all()
    )

