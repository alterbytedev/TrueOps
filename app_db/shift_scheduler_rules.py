"""Shift scheduler analytics and rules engine. Pure read-only operations on shift assignments."""

from collections.abc import Iterable, Sequence
from datetime import date, datetime, time, timedelta

from app_db.models import ShiftAssignment, ShiftTemplate
from app_db.shift_scheduler import (
    WORK_MODE_24H,
    WORK_MODE_BUSINESS_HOURS,
    list_assignments,
)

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


def get_iso_week_bounds(d: date) -> tuple[date, date]:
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


def can_add_day_off(
    user_id: int, target_date: date, ignore_overnight: bool = False
) -> tuple[bool, str | None]:
    """
    Check if a day-off can be placed on target_date.
    Returns (True, None) if allowed, else (False, reason_str).

    Blocks if an overnight shift from the prior day extends into target_date,
    UNLESS ignore_overnight=True.
    """
    prior_day = target_date - timedelta(days=1)
    prior_a = ShiftAssignment.query.filter_by(user_id=user_id, date=prior_day).first()

    if (
        prior_a
        and not prior_a.is_off
        and prior_a.shift_template
        and is_overnight_shift(prior_a.shift_template)
    ):
        if ignore_overnight:
            return True, None
        return (
            False,
            f"Cannot add day-off; overnight shift from {prior_day} extends into {target_date}",
        )

    return True, None


def check_rule_violations(user_id: int, reference_date: date) -> list[dict]:
    """
    Check all rule violations for a user in the ISO week containing reference_date.
    Returns list of violation dicts, each with keys: type, severity, message, affected_dates, details.
    All violations returned are severity='warning' (non-blocking).
    """
    violations = []
    metrics = get_schedule_metrics(user_id, reference_date)

    # Rule 1: max_weekly_hours (>48)
    if metrics["total_hours"] > MAX_WEEKLY_HOURS:
        violations.append(
            {
                "type": "max_weekly_hours",
                "severity": "warning",
                "message": f"Exceeds {MAX_WEEKLY_HOURS}h/week: {metrics['total_hours']:.1f}h scheduled.",
                "affected_dates": [a.date for a in metrics["assignments"] if not a.is_off],
                "details": {"total_hours": metrics["total_hours"], "max": MAX_WEEKLY_HOURS},
            }
        )

    # Rule 2: low_weekly_hours (<35)
    if metrics["total_hours"] < MIN_WEEKLY_HOURS:
        violations.append(
            {
                "type": "low_weekly_hours",
                "severity": "warning",
                "message": f"Scheduled for only {metrics['total_hours']:.1f}h/week (target ≈ {TARGET_WEEKLY_HOURS}h).",
                "affected_dates": [],
                "details": {"total_hours": metrics["total_hours"], "target": TARGET_WEEKLY_HOURS},
            }
        )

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
                violations.append(
                    {
                        "type": "rest_between_shifts",
                        "severity": "warning",
                        "message": f"Only {rest_hours:.1f}h rest between {a1.date} {rest_start_time.strftime('%H:%M')} and {a2.date} {start2.strftime('%H:%M')} (min {MIN_REST_BETWEEN_SHIFTS_HOURS}h).",
                        "affected_dates": [a1.date, a2.date],
                        "details": {"rest_hours": rest_hours, "min": MIN_REST_BETWEEN_SHIFTS_HOURS},
                    }
                )

    # Rule 4: max_consecutive_days (>=6)
    if metrics["consecutive_days_worked"] >= MAX_CONSECUTIVE_WORK_DAYS:
        violations.append(
            {
                "type": "max_consecutive_days",
                "severity": "warning",
                "message": f"{metrics['consecutive_days_worked']} consecutive work days (max {MAX_CONSECUTIVE_WORK_DAYS}).",
                "affected_dates": [a.date for a in assignments if not a.is_off],
                "details": {
                    "consecutive_days": metrics["consecutive_days_worked"],
                    "max": MAX_CONSECUTIVE_WORK_DAYS,
                },
            }
        )

    # Rule 5: night_shift_limit (3+ consecutive nights without rest)
    nights = get_nights_since_last_rest(user_id, reference_date)
    if nights >= NIGHT_SHIFT_THRESHOLD:
        violations.append(
            {
                "type": "night_shift_limit",
                "severity": "warning",
                "message": f"{nights} consecutive night shifts; mandatory rest day recommended after shift {NIGHT_SHIFT_THRESHOLD}.",
                "affected_dates": [reference_date - timedelta(days=i) for i in range(nights)],
                "details": {"consecutive_nights": nights, "threshold": NIGHT_SHIFT_THRESHOLD},
            }
        )

    return violations


def _merge_hour_ranges(hours: Sequence[int]) -> list[str]:
    """
    Convert sorted unique hour integers (0-23) into merged ranges like:
    - [9,10,11] -> ["09:00–12:00"]
    - [9,11] -> ["09:00–10:00", "11:00–12:00"]
    """
    if not hours:
        return []
    hrs = sorted({h for h in hours if 0 <= int(h) <= 23})
    if not hrs:
        return []
    ranges: list[tuple[int, int]] = []
    start = prev = hrs[0]
    for h in hrs[1:]:
        if h == prev + 1:
            prev = h
            continue
        ranges.append((start, prev + 1))
        start = prev = h
    ranges.append((start, prev + 1))
    out: list[str] = []
    for a, b in ranges:
        out.append(f"{a:02d}:00–{b:02d}:00")
    return out


def _required_hours_for_date(
    *,
    day: date,
    work_mode: str,
    business_start_time: time | None,
    business_end_time: time | None,
) -> list[int]:
    if work_mode == WORK_MODE_24H:
        return list(range(24))
    # Business hours mode
    if not business_start_time or not business_end_time:
        # Defensive fallback: if config incomplete, treat as 24h so we still surface gaps.
        return list(range(24))

    start_mins = business_start_time.hour * 60 + business_start_time.minute
    end_mins = business_end_time.hour * 60 + business_end_time.minute

    def hour_overlaps_window(hour_start_mins: int, win_start_mins: int, win_end_mins: int) -> bool:
        # hour block: [h, h+60)
        hs = hour_start_mins
        he = hour_start_mins + 60
        return max(hs, win_start_mins) < min(he, win_end_mins)

    required: set[int] = set()
    for h in range(24):
        h_start = h * 60
        if end_mins > start_mins:
            # Same-day window
            if hour_overlaps_window(h_start, start_mins, end_mins):
                required.add(h)
        else:
            # Overnight business window: union of late hours [start, 24h) and early hours [0, end)
            if hour_overlaps_window(h_start, start_mins, 24 * 60) or hour_overlaps_window(
                h_start, 0, end_mins
            ):
                required.add(h)
    return sorted(required)


def _covered_hours_for_assignment_on_date(
    *,
    assignment_date: date,
    template: ShiftTemplate,
    day: date,
) -> list[int]:
    """
    Return list of hour buckets (0-23) on `day` that are overlapped by the shift
    that starts on `assignment_date` with `template`.
    """
    start_dt = datetime.combine(assignment_date, template.start_time)
    end_dt = datetime.combine(assignment_date, template.end_time)
    if template.end_time <= template.start_time:
        end_dt += timedelta(days=1)

    day_start = datetime.combine(day, time(0, 0))
    day_end = day_start + timedelta(days=1)
    overlap_start = max(start_dt, day_start)
    overlap_end = min(end_dt, day_end)
    if overlap_end <= overlap_start:
        return []

    # Iterate hour blocks that overlap [overlap_start, overlap_end)
    cursor = overlap_start.replace(minute=0, second=0, microsecond=0)
    # Ensure we start at the first hour block that intersects overlap.
    if cursor + timedelta(hours=1) <= overlap_start:
        cursor += timedelta(hours=1)
    hours: list[int] = []
    while cursor < overlap_end:
        hours.append(cursor.hour)
        cursor += timedelta(hours=1)
    return hours


def find_hourly_coverage_gaps(
    *,
    start_date: date,
    end_date: date,
    work_mode: str,
    business_start_time: time | None = None,
    business_end_time: time | None = None,
    operator_user_ids: Iterable[int] | None = None,
) -> list[dict]:
    """
    Find days within [start_date, end_date] where any required hour bucket has no operator coverage.

    Returns list of dicts:
      {
        "date": date,
        "missing_hours": [int...],
        "missing_ranges": ["HH:00–HH:00", ...],
      }

    Notes:
    - Includes assignments from (start_date - 1) to end_date so overnight shifts from the prior day
      can cover early hours on start_date.
    - Off days (is_off=True) do not count as coverage.
    """
    if start_date > end_date:
        return []

    if work_mode not in (WORK_MODE_24H, WORK_MODE_BUSINESS_HOURS):
        work_mode = WORK_MODE_24H

    operator_ids = {int(x) for x in operator_user_ids} if operator_user_ids is not None else None

    assignments = list_assignments(start_date=start_date - timedelta(days=1), end_date=end_date)
    # Collect templates we need (avoid lazy relationship queries).
    template_ids = {
        a.shift_template_id for a in assignments if getattr(a, "shift_template_id", None)
    }
    templates_by_id: dict[int, ShiftTemplate] = {}
    if template_ids:
        templates = ShiftTemplate.query.filter(ShiftTemplate.id.in_(template_ids)).all()
        templates_by_id = {t.id: t for t in templates}

    # Pre-filter candidate assignments to those that can contribute to coverage.
    candidate_assignments: list[ShiftAssignment] = []
    for a in assignments:
        if operator_ids is not None and int(a.user_id) not in operator_ids:
            continue
        if getattr(a, "is_off", False):
            continue
        if not getattr(a, "shift_template_id", None):
            continue
        if int(a.shift_template_id) not in templates_by_id:
            continue
        candidate_assignments.append(a)

    gaps: list[dict] = []
    day = start_date
    while day <= end_date:
        required_hours = set(
            _required_hours_for_date(
                day=day,
                work_mode=work_mode,
                business_start_time=business_start_time,
                business_end_time=business_end_time,
            )
        )
        if not required_hours:
            day += timedelta(days=1)
            continue

        covered: set[int] = set()
        # A shift starting on day-1 can cover early hours of day; and shifts on day cover day hours.
        for a in candidate_assignments:
            if a.date not in (day - timedelta(days=1), day):
                continue
            t = templates_by_id.get(int(a.shift_template_id))
            if not t:
                continue
            covered.update(
                _covered_hours_for_assignment_on_date(assignment_date=a.date, template=t, day=day)
            )

        missing = sorted(required_hours - covered)
        if missing:
            gaps.append(
                {
                    "date": day,
                    "missing_hours": missing,
                    "missing_ranges": _merge_hour_ranges(missing),
                }
            )
        day += timedelta(days=1)

    return gaps
