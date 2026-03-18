"""Shift scheduler analytics and rules engine. Pure read-only operations on shift assignments."""

from datetime import date, datetime, time, timedelta
from typing import List, Optional, Tuple

from app_db.models import ShiftAssignment, ShiftTemplate, User
from app_db.shift_scheduler import list_assignments

# Rule thresholds (tuned for our schedules)
# Treat shifts starting at/after 19:00 as "night" so evening rotations are included.
NIGHT_SHIFT_START = time(19, 0)  # 19:00
NIGHT_SHIFT_END = time(6, 0)  # 06:00
MIN_REST_BETWEEN_SHIFTS_HOURS = 11
TARGET_WEEKLY_HOURS = 40
MAX_WEEKLY_HOURS = 48
MIN_WEEKLY_HOURS = 35
MAX_CONSECUTIVE_WORK_DAYS = 6
NIGHT_SHIFT_THRESHOLD = 3  # 3+ consecutive night shifts triggers mandatory rest warning


def get_iso_week_bounds(d: date) -> Tuple[date, date]:
    """Return (Monday, Sunday) of the ISO week containing date d."""
    monday = d - timedelta(days=d.weekday())
    sunday = monday + timedelta(days=6)
    return monday, sunday


def is_night_shift(start_time: time, end_time: time) -> bool:
    """True if shift starts >= 20:00 or starts < 06:00."""
    return start_time >= NIGHT_SHIFT_START or start_time < NIGHT_SHIFT_END


def is_overnight_shift(template: ShiftTemplate) -> bool:
    """True if end_time < start_time (e.g., 23:00–07:00)."""
    return template.end_time < template.start_time


def get_shift_duration_minutes(start: time, end: time, is_overnight: bool) -> int:
    """Compute shift duration in whole minutes. Adds 24h if overnight."""
    start_mins = start.hour * 60 + start.minute
    end_mins = end.hour * 60 + end.minute
    duration_mins = (end_mins - start_mins) if not is_overnight else (1440 - start_mins + end_mins)
    return int(max(0, duration_mins))


def get_schedule_metrics(user_id: int, reference_date: date) -> dict:
    """
    Compute weekly schedule metrics for a user, with reference_date in the week.
    Returns dict with:
    - total_hours: total shift hours in the week
    - consecutive_days_worked: max consecutive work days (no off-days)
    - night_shift_count: number of night shifts in the week
    - last_off_day: last day off in the week, or None
    - assignments: list of ShiftAssignment records for the week
    """
    week_start, week_end = get_iso_week_bounds(reference_date)
    assignments = list_assignments(start_date=week_start, end_date=week_end)
    user_assignments = [a for a in assignments if a.user_id == user_id]
    user_assignments.sort(key=lambda a: a.date)

    total_minutes = 0
    night_shift_count = 0
    last_off_day = None
    max_consecutive = 0
    current_consecutive = 0

    for a in user_assignments:
        if a.is_off:
            if current_consecutive > max_consecutive:
                max_consecutive = current_consecutive
            current_consecutive = 0
            last_off_day = a.date
        else:
            current_consecutive += 1
            if a.shift_template:
                is_overnight = is_overnight_shift(a.shift_template)
                total_minutes += get_shift_duration_minutes(
                    a.shift_template.start_time,
                    a.shift_template.end_time,
                    is_overnight,
                )
                if is_night_shift(a.shift_template.start_time, a.shift_template.end_time):
                    night_shift_count += 1

    if current_consecutive > max_consecutive:
        max_consecutive = current_consecutive

    return {
        "total_hours": round(total_minutes / 60, 1),
        "consecutive_days_worked": max_consecutive,
        "night_shift_count": night_shift_count,
        "last_off_day": last_off_day,
        "assignments": user_assignments,
    }


def get_nights_since_last_rest(user_id: int, up_to_date: date) -> int:
    """
    Count consecutive night shifts ending on up_to_date, working backwards.
    Returns 0 if up_to_date is a rest day or has no night shift.
    """
    count = 0
    cursor = up_to_date
    while cursor >= (up_to_date - timedelta(days=30)):  # Reasonable lookback
        a = ShiftAssignment.query.filter_by(user_id=user_id, date=cursor).first()
        if a is None or a.is_off:
            break  # Hit a gap or rest day
        if a.shift_template:
            if is_night_shift(a.shift_template.start_time, a.shift_template.end_time):
                count += 1
            else:
                break  # Non-night shift breaks the chain
        else:
            break
        cursor -= timedelta(days=1)
    return count


def can_add_day_off(user_id: int, target_date: date, ignore_overnight: bool = False) -> Tuple[bool, Optional[str]]:
    """
    Check if a day-off can be placed on target_date.
    Returns (True, None) if allowed, else (False, reason_str).

    Blocks if an overnight shift from the prior day extends into target_date,
    UNLESS ignore_overnight=True.
    """
    prior_day = target_date - timedelta(days=1)
    prior_a = ShiftAssignment.query.filter_by(user_id=user_id, date=prior_day).first()

    if prior_a and not prior_a.is_off and prior_a.shift_template:
        if is_overnight_shift(prior_a.shift_template):
            if ignore_overnight:
                return True, None
            return False, f"Cannot add day-off; overnight shift from {prior_day} extends into {target_date}"

    return True, None


def check_rule_violations(user_id: int, reference_date: date) -> List[dict]:
    """
    Check all rule violations for a user in the ISO week containing reference_date.
    Returns list of violation dicts, each with keys: type, severity, message, affected_dates, details.
    All violations returned are severity='warning' (non-blocking).
    """
    violations = []
    metrics = get_schedule_metrics(user_id, reference_date)

    user = ShiftAssignment.query.filter_by(user_id=user_id).first()
    if user:
        user_obj = user.user
    else:
        user_obj = User.query.get(user_id)

    # Template already renders the username; keep rule messages username-free.
    username = user_obj.username if user_obj else f"User {user_id}"

    # Rule 1: max_weekly_hours (>48)
    if metrics["total_hours"] > MAX_WEEKLY_HOURS:
        violations.append({
            "type": "max_weekly_hours",
            "severity": "warning",
            "message": f"Exceeds {MAX_WEEKLY_HOURS}h/week: {metrics['total_hours']:.1f}h scheduled.",
            "affected_dates": [a.date for a in metrics["assignments"] if not a.is_off],
            "details": {"total_hours": metrics["total_hours"], "max": MAX_WEEKLY_HOURS},
        })

    # Rule 2: low_weekly_hours (<35)
    if metrics["total_hours"] < MIN_WEEKLY_HOURS:
        violations.append({
            "type": "low_weekly_hours",
            "severity": "warning",
            "message": f"Scheduled for only {metrics['total_hours']:.1f}h/week (target ≈ {TARGET_WEEKLY_HOURS}h).",
            "affected_dates": [],
            "details": {"total_hours": metrics["total_hours"], "target": TARGET_WEEKLY_HOURS},
        })

    # Rule 3: rest_between_shifts (<11h)
    assignments = metrics["assignments"]
    for i in range(len(assignments) - 1):
        a1 = assignments[i]
        a2 = assignments[i + 1]
        if not a1.is_off and not a2.is_off and a1.shift_template and a2.shift_template:
            # Calculate rest period between end of a1 and start of a2
            end1 = a1.shift_template.end_time
            start2 = a2.shift_template.start_time
            is_overnight_1 = is_overnight_shift(a1.shift_template)

            if is_overnight_1:
                # a1 ends the next day (a1.date + 1)
                rest_start_date = a1.date + timedelta(days=1)
                rest_start_time = end1
            else:
                rest_start_date = a1.date
                rest_start_time = end1

            if a2.date == rest_start_date:
                # Same day: simple time difference
                start2_mins = start2.hour * 60 + start2.minute
                rest_start_mins = rest_start_time.hour * 60 + rest_start_time.minute
                rest_hours = (start2_mins - rest_start_mins) / 60
            else:
                # Multiple days: full calculation
                rest_start_dt = datetime.combine(rest_start_date, rest_start_time)
                rest_end_dt = datetime.combine(a2.date, start2)
                rest_hours = (rest_end_dt - rest_start_dt).total_seconds() / 3600

            if rest_hours < MIN_REST_BETWEEN_SHIFTS_HOURS:
                violations.append({
                    "type": "rest_between_shifts",
                    "severity": "warning",
                    "message": f"Only {rest_hours:.1f}h rest between {a1.date} {rest_start_time.strftime('%H:%M')} and {a2.date} {start2.strftime('%H:%M')} (min {MIN_REST_BETWEEN_SHIFTS_HOURS}h).",
                    "affected_dates": [a1.date, a2.date],
                    "details": {"rest_hours": rest_hours, "min": MIN_REST_BETWEEN_SHIFTS_HOURS},
                })

    # Rule 4: max_consecutive_days (>=6)
    if metrics["consecutive_days_worked"] >= MAX_CONSECUTIVE_WORK_DAYS:
        violations.append({
            "type": "max_consecutive_days",
            "severity": "warning",
            "message": f"{metrics['consecutive_days_worked']} consecutive work days (max {MAX_CONSECUTIVE_WORK_DAYS}).",
            "affected_dates": [a.date for a in assignments if not a.is_off],
            "details": {"consecutive_days": metrics["consecutive_days_worked"], "max": MAX_CONSECUTIVE_WORK_DAYS},
        })

    # Rule 5: night_shift_limit (3+ consecutive nights without rest)
    nights = get_nights_since_last_rest(user_id, reference_date)
    if nights >= NIGHT_SHIFT_THRESHOLD:
        violations.append({
            "type": "night_shift_limit",
            "severity": "warning",
            "message": f"{nights} consecutive night shifts; mandatory rest day recommended after shift {NIGHT_SHIFT_THRESHOLD}.",
            "affected_dates": [reference_date - timedelta(days=i) for i in range(nights)],
            "details": {"consecutive_nights": nights, "threshold": NIGHT_SHIFT_THRESHOLD},
        })

    return violations
