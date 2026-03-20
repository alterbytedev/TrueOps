"""Shift Scheduler: config, templates, and assignments for operator shift planning."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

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
                    color VARCHAR(20),
                    min_people INTEGER NOT NULL DEFAULT 1,
                    max_people INTEGER
                )
                """
            )
        )
        conn.execute(
            text(
                "ALTER TABLE shift_templates ADD COLUMN IF NOT EXISTS min_people INTEGER NOT NULL DEFAULT 1"
            )
        )
        conn.execute(
            text("ALTER TABLE shift_templates ADD COLUMN IF NOT EXISTS max_people INTEGER")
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
            text("CREATE INDEX IF NOT EXISTS ix_shift_assignments_date ON shift_assignments (date)")
        )
        # Off-day support: is_off column and nullable shift_template_id (idempotent)
        conn.execute(
            text(
                "ALTER TABLE shift_assignments ADD COLUMN IF NOT EXISTS is_off BOOLEAN NOT NULL DEFAULT FALSE"
            )
        )
        conn.execute(
            text("ALTER TABLE shift_assignments ALTER COLUMN shift_template_id DROP NOT NULL")
        )


def _ensure_config_row() -> None:
    """Ensure at least one config row exists (call within app context after ensure_shift_scheduler_tables)."""
    if ShiftScheduleConfig.query.first() is None:
        cfg = ShiftScheduleConfig(work_mode=WORK_MODE_24H, timezone="UTC")
        db.session.add(cfg)
        db.session.commit()


# --- Config CRUD ---


def get_shift_config() -> ShiftScheduleConfig | None:
    """Return the singleton shift schedule config, or None."""
    return ShiftScheduleConfig.query.first()


def update_shift_config(
    *,
    work_mode: str | None = None,
    business_start_time: time | None = None,
    business_end_time: time | None = None,
    timezone: str | None = None,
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


def list_shift_templates() -> list[ShiftTemplate]:
    """Return all shift templates ordered by start_time."""
    return ShiftTemplate.query.order_by(ShiftTemplate.start_time).all()


def get_shift_template(template_id: int) -> ShiftTemplate | None:
    """Return shift template by id."""
    return ShiftTemplate.query.get(template_id)


def create_shift_template(
    name: str,
    start_time: time,
    end_time: time,
    color: str | None = None,
    min_people: int = 1,
    max_people: int | None = None,
) -> ShiftTemplate:
    """Create a shift template."""
    safe_min_people = max(1, int(min_people or 1))
    safe_max_people = max_people
    if safe_max_people is not None:
        safe_max_people = max(1, int(safe_max_people))
        if safe_max_people < safe_min_people:
            safe_max_people = safe_min_people
    t = ShiftTemplate(
        name=name,
        start_time=start_time,
        end_time=end_time,
        color=color,
        min_people=safe_min_people,
        max_people=safe_max_people,
    )
    db.session.add(t)
    db.session.commit()
    return t


def update_shift_template(
    template_id: int,
    *,
    name: str | None = None,
    start_time: time | None = None,
    end_time: time | None = None,
    color: str | None = None,
    min_people: int | None = None,
    max_people: int | None = None,
    max_people_set: bool = False,
) -> ShiftTemplate | None:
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
    if min_people is not None:
        t.min_people = max(1, int(min_people))
    if max_people_set:
        if max_people is None:
            t.max_people = None
        else:
            t.max_people = max(1, int(max_people))
    if min_people is not None and t.max_people is not None and t.max_people < t.min_people:
        t.max_people = t.min_people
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
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[ShiftAssignment]:
    """List assignments in optional date range. If no range, returns all."""
    q = ShiftAssignment.query
    if start_date is not None:
        q = q.filter(ShiftAssignment.date >= start_date)
    if end_date is not None:
        q = q.filter(ShiftAssignment.date <= end_date)
    return q.order_by(ShiftAssignment.date, ShiftAssignment.user_id).all()


def get_assignment(assignment_id: int) -> ShiftAssignment | None:
    """Return assignment by id."""
    return ShiftAssignment.query.get(assignment_id)


def create_assignment(
    user_id: int,
    assignment_date: date,
    created_by: int,
    *,
    shift_template_id: int | None = None,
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
    shift_template_id: int | None = None,
    is_off: bool | None = None,
) -> ShiftAssignment | None:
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
    deleted = ShiftAssignment.query.filter(
        ShiftAssignment.date >= start_date, ShiftAssignment.date <= end_date
    ).delete(synchronize_session=False)
    db.session.commit()
    return int(deleted or 0)


def copy_assignments_range(
    *,
    source_start: date,
    source_end: date,
    target_start: date,
    target_end: date,
    created_by: int,
) -> dict:
    """
    Copy assignments from a source inclusive date range into a target inclusive date range.

    Semantics:
    - Auto-trim: copies day-by-day for N days where N = min(len(source), len(target))
    - Overwrite: deletes ALL assignments in the effective target window before copying
    - Preserves OFF days (is_off) and shift_template_id

    Returns dict:
      {
        "copied_count": int,
        "source_effective_start": date,
        "source_effective_end": date,
        "target_effective_start": date,
        "target_effective_end": date,
      }
    """
    if source_start > source_end:
        raise ValueError("source_start must be <= source_end")
    if target_start > target_end:
        raise ValueError("target_start must be <= target_end")

    source_len = (source_end - source_start).days + 1
    target_len = (target_end - target_start).days + 1
    days_to_copy = min(source_len, target_len)
    if days_to_copy <= 0:
        return {
            "copied_count": 0,
            "source_effective_start": source_start,
            "source_effective_end": source_start,
            "target_effective_start": target_start,
            "target_effective_end": target_start,
        }

    source_effective_end = source_start + timedelta(days=days_to_copy - 1)
    target_effective_end = target_start + timedelta(days=days_to_copy - 1)

    # Overwrite: clear the target window first.
    delete_assignments_in_range(start_date=target_start, end_date=target_effective_end)

    # Copy: load all source assignments once, then re-create at offset date.
    offset_days = (target_start - source_start).days
    source_assignments = list_assignments(start_date=source_start, end_date=source_effective_end)

    copied = 0
    for a in source_assignments:
        mapped_date = a.date + timedelta(days=offset_days)
        # Defensive: should be within effective target window by construction, but keep it safe.
        if mapped_date < target_start or mapped_date > target_effective_end:
            continue
        create_assignment(
            user_id=a.user_id,
            assignment_date=mapped_date,
            created_by=created_by,
            shift_template_id=(None if getattr(a, "is_off", False) else a.shift_template_id),
            is_off=bool(getattr(a, "is_off", False)),
        )
        copied += 1

    return {
        "copied_count": copied,
        "source_effective_start": source_start,
        "source_effective_end": source_effective_end,
        "target_effective_start": target_start,
        "target_effective_end": target_effective_end,
    }


def get_assignable_users() -> list[User]:
    """Return active users whose role is in ROLES_SERVICE_DESK_STAFF (assignable to shifts)."""
    return (
        User.query.filter(
            User.role.in_(ROLES_SERVICE_DESK_STAFF),
            User.is_active,
        )
        .order_by(User.username)
        .all()
    )


def auto_assign_for_period(
    user_ids: list[int],
    start_date: date,
    end_date: date,
    shift_template_id: int,
    created_by: int,
    *,
    off_days_per_week: int = 0,
    week_start_weekday: int = 0,
    prefer_weekend: bool = False,
    off_days_per_month: int | None = None,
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
            return {
                "created_count": 0,
                "user_count": 0,
                "errors": ["Invalid or non-assignable user selected."],
            }

    errors: list[str] = []
    created_count = 0
    current = start_date
    all_dates: list[date] = []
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

    def pick_off_days_in_week(dates_in_week: list[date], n: int) -> list[date]:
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
            chosen = pick_off_days_in_week(
                dates_in_week, min(off_days_per_week, len(dates_in_week))
            )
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


def _iter_dates_inclusive(start_date: date, end_date: date) -> list[date]:
    if start_date > end_date:
        return []
    days: list[date] = []
    cursor = start_date
    while cursor <= end_date:
        days.append(cursor)
        cursor += timedelta(days=1)
    return days


def _week_key_monday(d: date) -> date:
    """Week key (Monday) for fairness grouping."""
    return d - timedelta(days=d.weekday())


def _shift_start_end_datetimes(d: date, t: ShiftTemplate) -> tuple[datetime, datetime]:
    start_dt = datetime.combine(d, t.start_time)
    end_dt = datetime.combine(d, t.end_time)
    if t.end_time <= t.start_time:
        end_dt += timedelta(days=1)
    return start_dt, end_dt


def auto_distribute_for_period(
    *,
    user_ids: list[int],
    start_date: date,
    end_date: date,
    shift_template_ids: list[int],
    created_by: int,
    off_days_per_week: int = 2,
    fill_all_staff_each_day: bool = False,
    coverage_first_soften: bool = False,
) -> dict:
    """
    Distribute operators across multiple shift slots per day using a greedy heuristic with rule-softening.

    The algorithm follows these high-level steps:
    1. Feasibility Check: Validates if the selected staff and their off-day targets can mathematically
       meet the required coverage for each week segment.
    2. Greedy Slot Filling: For each day, it prioritizes filling "minimum coverage" slots first,
       then optionally distributes remaining staff if `fill_all_staff_each_day` is True.
    3. Candidate Selection: Uses a tiered search for each slot:
       - Tier 1: Perfect candidate (satisfies all rules: rest, max days, night threshold).
       - Tier 2: Candidate with softened rules (if coverage_first_soften is True).
    4. Feedback & Diagnostics: Returns detailed shortage reports and rule warnings if any were encountered.

    Key Constraints:
    - MAX_CONSECUTIVE_WORK_DAYS: Enforced by tracking state per user.
    - MIN_REST_BETWEEN_SHIFTS_HOURS: Calculated relative to the previous day's shift end time.
    - NIGHT_SHIFT_THRESHOLD: Triggers a forced rest day if consecutive night shifts exceed the limit.

    Returns dict: {created_count, user_count, errors, warnings, diagnostics, capacity_gaps}
    """
    from app_db.shift_scheduler_rules import (
        MAX_CONSECUTIVE_WORK_DAYS,
        MIN_REST_BETWEEN_SHIFTS_HOURS,
        NIGHT_SHIFT_THRESHOLD,
        is_night_shift,
    )

    def _result(
        *,
        created_count: int,
        user_count: int,
        errors: list[str],
        warnings: list[str] | None = None,
        diagnostics: list[dict[str, object]] | None = None,
        capacity_gaps: list[dict[str, object]] | None = None,
    ) -> dict:
        return {
            "created_count": created_count,
            "user_count": user_count,
            "errors": errors,
            "warnings": warnings or [],
            "diagnostics": diagnostics or [],
            "capacity_gaps": capacity_gaps or [],
        }

    if not user_ids:
        return _result(created_count=0, user_count=0, errors=["Select at least one staff."])
    if not shift_template_ids:
        return _result(
            created_count=0,
            user_count=len(user_ids),
            errors=["Select at least one shift template slot."],
        )

    # Validate users are assignable.
    assignable_ids = {u.id for u in get_assignable_users()}
    invalid_users = [uid for uid in user_ids if uid not in assignable_ids]
    if invalid_users:
        return _result(
            created_count=0, user_count=0, errors=["Invalid or non-assignable user selected."]
        )

    # Validate templates exist.
    templates = ShiftTemplate.query.filter(ShiftTemplate.id.in_(set(shift_template_ids))).all()
    tmpl_by_id: dict[int, ShiftTemplate] = {t.id: t for t in templates}
    missing_templates = [tid for tid in shift_template_ids if tid not in tmpl_by_id]
    if missing_templates:
        return _result(
            created_count=0,
            user_count=len(user_ids),
            errors=["Invalid shift template selected."],
        )

    dates = _iter_dates_inclusive(start_date, end_date)
    if not dates:
        return _result(created_count=0, user_count=len(user_ids), errors=["Invalid date range."])

    # Coverage feasibility: 1 assignment per user per day; slots can optionally stack multiple users.
    slots_per_day = len(shift_template_ids)
    if slots_per_day <= 0:
        return _result(
            created_count=0,
            user_count=len(user_ids),
            errors=["Select at least one shift template slot."],
        )

    per_slot_min: dict[int, int] = {
        tid: max(1, int(tmpl_by_id[tid].min_people or 1)) for tid in shift_template_ids
    }
    per_slot_max: dict[int, int] = {}
    for tid in shift_template_ids:
        max_people = tmpl_by_id[tid].max_people
        min_people = per_slot_min[tid]
        if max_people is None:
            per_slot_max[tid] = 10**9
        else:
            per_slot_max[tid] = max(min_people, int(max_people))

    min_required_per_day = sum(per_slot_min.values())
    if not fill_all_staff_each_day and min_required_per_day > len(user_ids):
        return _result(
            created_count=0,
            user_count=len(user_ids),
            errors=[
                f"Not enough staff: need at least {min_required_per_day} people/day but only {len(user_ids)} selected."
            ],
        )

    if off_days_per_week < 0:
        off_days_per_week = 0
    if off_days_per_week > 6:
        off_days_per_week = 6
    # Feasibility signal (week capacity) uses effective per-week off-day target prorated to the actual
    # number of days present in that week segment.
    by_week: dict[date, int] = {}
    for d in dates:
        wk = _week_key_monday(d)
        by_week[wk] = by_week.get(wk, 0) + 1
    impossible_weeks: list[str] = []
    capacity_gaps: list[dict[str, object]] = []
    warnings: list[str] = []
    for wk, days_in_week in sorted(by_week.items()):
        effective_off_days = int(round(off_days_per_week * (days_in_week / 7.0)))
        effective_off_days = max(0, min(days_in_week, effective_off_days))
        target_work_days = max(0, days_in_week - effective_off_days)
        required = days_in_week * min_required_per_day
        available = len(user_ids) * target_work_days
        if required > available:
            week_end = wk + timedelta(days=days_in_week - 1)
            impossible_weeks.append(
                f"{wk.isoformat()}–{week_end.isoformat()}: need {required} slots but capacity is {available} "
                f"({len(user_ids)} staff × {target_work_days} workdays/{days_in_week}-day week segment)"
            )
            capacity_gaps.append(
                {
                    "week_start": wk.isoformat(),
                    "week_end": week_end.isoformat(),
                    "days_in_week_segment": days_in_week,
                    "staff_count": len(user_ids),
                    "target_work_days": target_work_days,
                    "required_slots": required,
                    "available_slots": available,
                    "shortage_slots": required - available,
                }
            )

    errors: list[str] = []
    if impossible_weeks:
        warnings.append(
            "Some weeks cannot be fully covered with selected staffing and off-days target."
        )
        warnings.extend(impossible_weeks[:3])
        if len(impossible_weeks) > 3:
            warnings.append("…")
    created_count = 0
    diagnostics: list[dict[str, object]] = []

    # Overwrite-all semantics: delete all assignments in range for everyone.
    delete_assignments_in_range(start_date=start_date, end_date=end_date)

    # Build a week-first plan in memory, then persist.
    # planned[(day, template_id)] = [uid, uid, ...] (list order matters: first is minimum coverage fill)
    planned: dict[tuple[date, int], list[int]] = {}
    planned_off: dict[tuple[date, int], bool] = {}  # (day, uid) -> off?

    # Global state across the whole range (rest and consecutive work carry across week boundaries).
    last_end_dt: dict[int, datetime | None] = dict.fromkeys(user_ids)
    consecutive_work_days: dict[int, int] = dict.fromkeys(user_ids, 0)
    consecutive_night_shifts: dict[int, int] = dict.fromkeys(user_ids, 0)
    must_rest_next_day: dict[int, bool] = dict.fromkeys(user_ids, False)

    def slot_sort_key(template_id: int) -> tuple[int, int, int]:
        t = tmpl_by_id[template_id]
        night = 1 if is_night_shift(t.start_time, t.end_time) else 0
        return (-night, t.start_time.hour, t.start_time.minute)

    # Week loop: group dates by ISO week (Monday key).
    dates_by_week: dict[date, list[date]] = {}
    for d in dates:
        wk = _week_key_monday(d)
        dates_by_week.setdefault(wk, []).append(d)
    for wk in sorted(dates_by_week.keys()):
        week_dates = sorted(dates_by_week[wk])
        week_len = len(week_dates)

        # Quotas: prorated off-days for partial weeks.
        effective_off_days = int(round(off_days_per_week * (week_len / 7.0)))
        effective_off_days = max(0, min(week_len, effective_off_days))
        target_work_days = max(0, week_len - effective_off_days)
        remaining_work: dict[int, int] = dict.fromkeys(user_ids, target_work_days)
        remaining_off: dict[int, int] = dict.fromkeys(user_ids, effective_off_days)

        # Track weekly workdays assigned (count days with any shift assigned).
        worked_days: dict[int, int] = dict.fromkeys(user_ids, 0)

        # For each day in the week, fill minimum coverage first.
        for day_idx, day in enumerate(week_dates):
            days_left_in_week = week_len - day_idx

            # Determine today per-slot caps.
            if fill_all_staff_each_day:
                per_slot_caps = {tid: per_slot_max[tid] for tid in shift_template_ids}
            else:
                per_slot_caps = {tid: per_slot_min[tid] for tid in shift_template_ids}

            # Track who is already assigned today.
            assigned_today: set = set()
            slot_heads: dict[int, int] = dict.fromkeys(shift_template_ids, 0)

            def user_must_work_today(
                uid: int,
                *,
                remaining_off=remaining_off,
                remaining_work=remaining_work,
                days_left_in_week=days_left_in_week,
            ) -> bool:
                # If user has no OFF days left, they should work if they still have remaining work.
                return (remaining_off.get(uid, 0) <= 0 and remaining_work.get(uid, 0) > 0) or (
                    remaining_work.get(uid, 0) >= days_left_in_week
                    and remaining_work.get(uid, 0) > 0
                )

            def user_must_off_today(
                uid: int,
                *,
                must_rest_next_day=must_rest_next_day,
                remaining_work=remaining_work,
            ) -> bool:
                # Forced rest after night threshold.
                return must_rest_next_day.get(uid, False) or (remaining_work.get(uid, 0) <= 0)

            def candidate_ok_for_slot(
                uid: int,
                template_id: int,
                day_start_dt: datetime,
                *,
                assigned_today=assigned_today,
                relax: set[str] | None = None,
            ) -> tuple[bool, str | None]:
                """
                Core validation logic for assigning a user to a specific slot.

                Args:
                    relax: A set of rule identifiers to bypass (used for softening under coverage pressure).
                """
                relax = relax or set()
                if uid in assigned_today:
                    return False, "already_assigned_today"

                # Check if the user is forced to take an off day (e.g., reached weekly limit or rest requirement)
                if user_must_off_today(uid) and "must_off_today" not in relax:
                    return False, "must_off_today"

                t = tmpl_by_id[template_id]
                is_night = is_night_shift(t.start_time, t.end_time)

                # Enforce max consecutive work days to prevent burnout
                if (
                    consecutive_work_days.get(uid, 0) >= MAX_CONSECUTIVE_WORK_DAYS
                    and "max_consecutive_work_days" not in relax
                ):
                    return False, "max_consecutive_work_days"
                # Block further night if already at threshold.
                if (
                    is_night
                    and consecutive_night_shifts.get(uid, 0) >= NIGHT_SHIFT_THRESHOLD
                    and "night_threshold_reached" not in relax
                ):
                    return False, "night_threshold_reached"
                # Rest constraint.
                le = last_end_dt.get(uid)
                if le is not None:
                    rest_hours = (day_start_dt - le).total_seconds() / 3600
                    if (
                        rest_hours < float(MIN_REST_BETWEEN_SHIFTS_HOURS)
                        and "min_rest" not in relax
                    ):
                        return False, "min_rest"
                return True, None

            # Fill minimum coverage (min_people per slot).
            block_counts: dict[str, int] = {}
            day_shift_times: dict[int, tuple[datetime, datetime]] = {
                tid: _shift_start_end_datetimes(day, tmpl_by_id[tid]) for tid in shift_template_ids
            }
            for template_id in [
                tid
                for _slot_idx, tid in sorted(
                    enumerate(shift_template_ids),
                    key=lambda x: slot_sort_key(x[1]),
                )
            ]:
                t = tmpl_by_id[template_id]
                start_dt, end_dt = day_shift_times[template_id]
                min_people_for_slot = per_slot_min[template_id]

                for _ in range(min_people_for_slot):
                    # Candidates are those who can work today and still have remaining_work.
                    candidates: list[int] = []
                    for uid in user_ids:
                        if remaining_work.get(uid, 0) <= 0:
                            continue
                        ok, reason = candidate_ok_for_slot(uid, template_id, start_dt)
                        if ok:
                            candidates.append(uid)
                        else:
                            if reason:
                                block_counts[reason] = block_counts.get(reason, 0) + 1

                    if not candidates:
                        chosen_uid = None
                        fallback_reason = None
                        if coverage_first_soften:
                            relax_steps = [
                                ("relaxed_min_rest", {"min_rest"}),
                                (
                                    "relaxed_consecutive_limit",
                                    {"min_rest", "max_consecutive_work_days"},
                                ),
                                (
                                    "relaxed_off_quota",
                                    {"min_rest", "max_consecutive_work_days", "must_off_today"},
                                ),
                                (
                                    "relaxed_night_threshold",
                                    {
                                        "min_rest",
                                        "max_consecutive_work_days",
                                        "must_off_today",
                                        "night_threshold_reached",
                                    },
                                ),
                            ]
                            for reason_label, relax_set in relax_steps:
                                relaxed_candidates: list[int] = []
                                for uid in user_ids:
                                    ok, _reason = candidate_ok_for_slot(
                                        uid, template_id, start_dt, relax=relax_set
                                    )
                                    if ok:
                                        relaxed_candidates.append(uid)
                                if relaxed_candidates:
                                    chosen_uid = relaxed_candidates[0]
                                    fallback_reason = reason_label
                                    break
                        if chosen_uid is None:
                            # Hard failure for minimum coverage.
                            top_blocks = sorted(
                                block_counts.items(), key=lambda kv: kv[1], reverse=True
                            )[:3]
                            if top_blocks:
                                err = (
                                    f"{day.isoformat()}: cannot fill slot '{t.name}' to minimum {min_people_for_slot} "
                                    "(top blocks: "
                                    + ", ".join([f"{k}={v}" for k, v in top_blocks])
                                    + ")"
                                )
                            else:
                                err = f"{day.isoformat()}: cannot fill slot '{t.name}' to minimum {min_people_for_slot}"
                            errors.append(err)
                            diagnostics.append(
                                {
                                    "day": day.isoformat(),
                                    "slot": t.name,
                                    "minimum_required": min_people_for_slot,
                                    "assigned": slot_heads.get(template_id, 0),
                                    "phase": "strict",
                                    "relaxation": None,
                                    "top_blocks": [f"{k}={v}" for k, v in top_blocks],
                                    "message": err,
                                }
                            )
                            break
                        diagnostics.append(
                            {
                                "day": day.isoformat(),
                                "slot": t.name,
                                "minimum_required": min_people_for_slot,
                                "assigned": slot_heads.get(template_id, 0) + 1,
                                "phase": "fallback",
                                "relaxation": fallback_reason,
                                "top_blocks": [],
                                "message": f"{day.isoformat()}: filled '{t.name}' using {fallback_reason}",
                            }
                        )
                        warnings.append(
                            f"{day.isoformat()}: slot '{t.name}' used coverage-first fallback ({fallback_reason})."
                        )
                    else:

                        def _slot_flexibility(
                            uid: int,
                            *,
                            slot_heads=slot_heads,
                            per_slot_caps=per_slot_caps,
                            day_shift_times=day_shift_times,
                        ) -> int:
                            score = 0
                            for tid in shift_template_ids:
                                if slot_heads.get(tid, 0) >= per_slot_caps[tid]:
                                    continue
                                day_start_dt = day_shift_times[tid][0]
                                ok, _reason = candidate_ok_for_slot(uid, tid, day_start_dt)
                                if ok:
                                    score += 1
                            return score

                        def pick_key(
                            uid: int,
                            *,
                            user_must_work_today=user_must_work_today,
                            remaining_work=remaining_work,
                            worked_days=worked_days,
                        ) -> tuple[int, int, int, int, int]:
                            # Prioritize hard-to-place users first to reduce later dead-ends.
                            must = 1 if user_must_work_today(uid) else 0
                            flexibility = _slot_flexibility(uid)
                            return (
                                -must,
                                flexibility,
                                -remaining_work.get(uid, 0),
                                worked_days.get(uid, 0),
                                uid,
                            )

                        chosen_uid = sorted(candidates, key=pick_key)[0]
                    planned.setdefault((day, template_id), []).append(chosen_uid)
                    assigned_today.add(chosen_uid)
                    slot_heads[template_id] = slot_heads.get(template_id, 0) + 1

                    # Update per-user state for this day assignment (but decrement quotas after day finished).
                    last_end_dt[chosen_uid] = end_dt
                    consecutive_work_days[chosen_uid] = consecutive_work_days.get(chosen_uid, 0) + 1
                    if is_night_shift(t.start_time, t.end_time):
                        consecutive_night_shifts[chosen_uid] = (
                            consecutive_night_shifts.get(chosen_uid, 0) + 1
                        )
                    else:
                        consecutive_night_shifts[chosen_uid] = 0

            # Optional: stack extra workers evenly across slots (maximize manpower).
            if fill_all_staff_each_day:
                # Remaining candidates for today.
                extra_candidates = [
                    uid
                    for uid in user_ids
                    if uid not in assigned_today
                    and not user_must_off_today(uid)
                    and remaining_work.get(uid, 0) > 0
                ]

                # Determine target number of workers today based on remaining quotas:
                # try to use as many as possible while still leaving enough days for remaining_off later.
                # In practice: aim to work everyone unless they must be off.
                for uid in sorted(
                    extra_candidates,
                    key=lambda u: (-remaining_work.get(u, 0), worked_days.get(u, 0), u),
                ):
                    # Pick the slot with the lowest headcount so far (even stacking), respecting per-template max_people.
                    slot_order = sorted(
                        shift_template_ids,
                        key=lambda tid: (slot_heads.get(tid, 0),) + slot_sort_key(tid),
                    )
                    placed = False
                    for tid in slot_order:
                        cap = per_slot_caps[tid]
                        if slot_heads.get(tid, 0) >= cap:
                            continue
                        t = tmpl_by_id[tid]
                        start_dt, end_dt = day_shift_times[tid]
                        ok, _reason = candidate_ok_for_slot(uid, tid, start_dt)
                        if not ok:
                            continue
                        planned.setdefault((day, tid), []).append(uid)
                        assigned_today.add(uid)
                        slot_heads[tid] = slot_heads.get(tid, 0) + 1
                        last_end_dt[uid] = end_dt
                        consecutive_work_days[uid] = consecutive_work_days.get(uid, 0) + 1
                        if is_night_shift(t.start_time, t.end_time):
                            consecutive_night_shifts[uid] = consecutive_night_shifts.get(uid, 0) + 1
                        else:
                            consecutive_night_shifts[uid] = 0
                        placed = True
                        break
                    if not placed:
                        # Could not place this extra user today due to constraints; they’ll be OFF.
                        continue

            # Finalize day: decrement weekly quotas and set rest-for-next-day.
            for uid in user_ids:
                if uid in assigned_today:
                    remaining_work[uid] = max(0, remaining_work.get(uid, 0) - 1)
                    worked_days[uid] = worked_days.get(uid, 0) + 1
                    # Mandatory rest applies the next day after reaching threshold.
                    must_rest_next_day[uid] = (
                        consecutive_night_shifts.get(uid, 0) >= NIGHT_SHIFT_THRESHOLD
                    )
                else:
                    # OFF day
                    remaining_off[uid] = max(0, remaining_off.get(uid, 0) - 1)
                    consecutive_work_days[uid] = 0
                    consecutive_night_shifts[uid] = 0
                    must_rest_next_day[uid] = False
                    planned_off[(day, uid)] = True

        # Repair: ensure exactly off_days_per_week OFF days when possible by removing only stacked assignments.
        # If a user ended with remaining_off>0, they worked too much; drop their extra (non-min-coverage) assignments.
        for uid in user_ids:
            if remaining_off.get(uid, 0) <= 0:
                continue
            # Find days where user is stacked (slot has >1) and remove from the tail.
            for day in week_dates:
                if remaining_off.get(uid, 0) <= 0:
                    break
                for tid in shift_template_ids:
                    key = (day, tid)
                    uids = planned.get(key)
                    if not uids or uid not in uids:
                        continue
                    # Only removable if not the first (minimum coverage) assignment in that slot.
                    if uids and uids[0] == uid:
                        continue
                    # Remove one occurrence.
                    planned[key] = [x for x in uids if x != uid]
                    remaining_off[uid] = max(0, remaining_off.get(uid, 0) - 1)
                    planned_off[(day, uid)] = True
                    break

    # Persist: create shift assignments and OFF days (one record per user/day).
    for day in dates:
        # Determine per-user shift assignment for this day (if multiple planned, pick the first slot they appear in).
        assigned_user_to_tid: dict[int, int] = {}
        for tid in shift_template_ids:
            for uid in planned.get((day, tid), []):
                # One assignment per user/day; if multiple slots (shouldn’t happen), keep first.
                assigned_user_to_tid.setdefault(uid, tid)
        for uid in user_ids:
            if uid in assigned_user_to_tid:
                try:
                    create_assignment(
                        user_id=uid,
                        assignment_date=day,
                        created_by=created_by,
                        shift_template_id=assigned_user_to_tid[uid],
                        is_off=False,
                    )
                    created_count += 1
                except ValueError as e:
                    errors.append(
                        f"{day.isoformat()}: user {uid} slot '{tmpl_by_id[assigned_user_to_tid[uid]].name}': {e}"
                    )
            else:
                try:
                    create_assignment(
                        user_id=uid,
                        assignment_date=day,
                        created_by=created_by,
                        shift_template_id=None,
                        is_off=True,
                    )
                    created_count += 1
                except ValueError as e:
                    errors.append(f"{day.isoformat()}: user {uid} OFF: {e}")

    return {
        "created_count": created_count,
        "user_count": len(user_ids),
        "errors": errors,
        "warnings": warnings,
        "diagnostics": diagnostics,
        "capacity_gaps": capacity_gaps,
    }
