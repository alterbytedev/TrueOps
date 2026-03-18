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
        # Off-day support: is_off column and nullable shift_template_id (idempotent)
        conn.execute(text("ALTER TABLE shift_assignments ADD COLUMN IF NOT EXISTS is_off BOOLEAN NOT NULL DEFAULT FALSE"))
        conn.execute(text("ALTER TABLE shift_assignments ALTER COLUMN shift_template_id DROP NOT NULL"))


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
    assignment_date: date,
    created_by: int,
    *,
    shift_template_id: Optional[int] = None,
    is_off: bool = False,
) -> ShiftAssignment:
    """Create a shift assignment. Replaces any existing assignment for same user+date.
    Either shift_template_id (for a shift) or is_off=True (for an off day) must be set."""
    if not is_off and shift_template_id is None:
        raise ValueError("Either shift_template_id or is_off=True is required")
    if is_off and shift_template_id is not None:
        raise ValueError("Off day cannot have a shift template")
    existing = ShiftAssignment.query.filter_by(user_id=user_id, date=assignment_date).first()
    if existing:
        db.session.delete(existing)
        db.session.flush()  # Emit DELETE before INSERT so unique constraint is satisfied
    a = ShiftAssignment(
        user_id=user_id,
        shift_template_id=shift_template_id if not is_off else None,
        date=assignment_date,
        created_by=created_by,
        is_off=is_off,
    )
    db.session.add(a)
    db.session.commit()
    return a


def update_assignment(
    assignment_id: int,
    *,
    shift_template_id: Optional[int] = None,
    is_off: Optional[bool] = None,
) -> Optional[ShiftAssignment]:
    """Update assignment (e.g. change template or set off day). Returns assignment or None."""
    a = ShiftAssignment.query.get(assignment_id)
    if a is None:
        return None
    if is_off is True:
        a.shift_template_id = None
        a.is_off = True
    elif is_off is False or shift_template_id is not None:
        a.is_off = False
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


def delete_assignments_in_range(*, start_date: date, end_date: date) -> int:
    """
    Delete all assignments with date in [start_date, end_date] (inclusive).
    Returns the number of rows deleted.
    """
    if start_date > end_date:
        raise ValueError("start_date must be <= end_date")
    deleted = (
        ShiftAssignment.query.filter(ShiftAssignment.date >= start_date, ShiftAssignment.date <= end_date)
        .delete(synchronize_session=False)
    )
    db.session.commit()
    return int(deleted or 0)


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


def auto_assign_for_period(
    user_ids: List[int],
    start_date: date,
    end_date: date,
    shift_template_id: int,
    created_by: int,
    *,
    off_days_per_week: int = 0,
    week_start_weekday: int = 0,
    prefer_weekend: bool = False,
    off_days_per_month: Optional[int] = None,
) -> dict:
    """Auto-assign shifts for each user in the date range. Working days get the given template;
    off days are set according to off_days_per_week (and optionally off_days_per_month).
    week_start_weekday: 0=Monday, 6=Sunday. Returns dict with created_count, user_count, errors."""
    from datetime import timedelta

    if not user_ids:
        return {"created_count": 0, "user_count": 0, "errors": []}
    t = get_shift_template(shift_template_id)
    if t is None:
        return {"created_count": 0, "user_count": 0, "errors": ["Invalid shift template."]}
    assignable_ids = {u.id for u in get_assignable_users()}
    for uid in user_ids:
        if uid not in assignable_ids:
            return {"created_count": 0, "user_count": 0, "errors": ["Invalid or non-assignable user selected."]}

    errors: List[str] = []
    created_count = 0
    current = start_date
    all_dates: List[date] = []
    while current <= end_date:
        all_dates.append(current)
        current += timedelta(days=1)

    def week_start_for(d: date) -> date:
        """First day of the week containing d (week starts on week_start_weekday: 0=Mon, 6=Sun)."""
        w = d.weekday()  # Mon=0 .. Sun=6
        if week_start_weekday == 0:  # Monday
            days_back = w
        else:  # Sunday
            days_back = (w + 1) % 7
        return d - timedelta(days=days_back)

    def pick_off_days_in_week(dates_in_week: List[date], n: int) -> List[date]:
        if n <= 0 or not dates_in_week:
            return []
        # Prefer weekend: weekday() 5=Saturday, 6=Sunday — sort so 6,5 come first then 0,1,2,3,4
        if prefer_weekend:
            def weekend_first(d: date) -> tuple:
                w = d.weekday()
                return (0 if w in (5, 6) else 1, w)
            sorted_dates = sorted(dates_in_week, key=weekend_first)
        else:
            sorted_dates = list(dates_in_week)
        return sorted_dates[:n]

    for user_id in user_ids:
        # Group dates by week
        by_week: dict = {}
        for d in all_dates:
            k = week_start_for(d)
            by_week.setdefault(k, []).append(d)
        off_dates_set: set = set()
        for dates_in_week in by_week.values():
            chosen = pick_off_days_in_week(dates_in_week, min(off_days_per_week, len(dates_in_week)))
            off_dates_set.update(chosen)
        # Optional: adjust to meet off_days_per_month
        if off_days_per_month is not None:
            work_dates = [d for d in all_dates if d not in off_dates_set]
            current_off = len(off_dates_set)
            if current_off < off_days_per_month:
                need = off_days_per_month - current_off
                for i in range(need):
                    if i < len(work_dates):
                        off_dates_set.add(work_dates[i])
            elif current_off > off_days_per_month:
                to_remove = current_off - off_days_per_month
                off_list = sorted(off_dates_set)
                for i in range(to_remove):
                    if i < len(off_list):
                        off_dates_set.discard(off_list[i])
        # Create assignments
        for d in all_dates:
            try:
                create_assignment(
                    user_id=user_id,
                    assignment_date=d,
                    created_by=created_by,
                    shift_template_id=shift_template_id if d not in off_dates_set else None,
                    is_off=(d in off_dates_set),
                )
                created_count += 1
            except ValueError as e:
                errors.append(f"User {user_id} date {d}: {e}")
    return {
        "created_count": created_count,
        "user_count": len(user_ids),
        "errors": errors,
    }

