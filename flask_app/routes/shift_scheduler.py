"""Shift Scheduler: calendar, config, templates, and assignments."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from functools import wraps
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app_db import can_view_shifts
from app_db.models import User
from app_db.shift_scheduler import (
    WORK_MODE_24H,
    WORK_MODE_BUSINESS_HOURS,
    auto_distribute_for_period,
    copy_assignments_range,
    create_assignment,
    create_shift_template,
    delete_assignment,
    delete_assignments_in_range,
    delete_shift_template,
    get_assignable_users,
    get_assignment,
    get_shift_config,
    get_shift_template,
    list_assignments,
    list_shift_templates,
    update_assignment,
    update_shift_config,
    update_shift_template,
)
from app_db.shift_scheduler_rules import (
    MAX_CONSECUTIVE_WORK_DAYS,
    MAX_WEEKLY_HOURS,
    MIN_REST_BETWEEN_SHIFTS_HOURS,
    MIN_WEEKLY_HOURS,
    NIGHT_SHIFT_END,
    NIGHT_SHIFT_START,
    NIGHT_SHIFT_THRESHOLD,
    TARGET_WEEKLY_HOURS,
    can_add_day_off,
    check_rule_violations,
    find_hourly_coverage_gaps,
    get_iso_week_bounds,
    get_shift_duration_minutes,
    is_night_shift,
    is_overnight_shift,
)
from flask_app.routes.permissions import role_required

bp = Blueprint("shift_scheduler", __name__, url_prefix="/shift-scheduler")


def _staff_required(fn):
    """Decorator: Ensuring the user is authenticated and has staff-level access.

    Staff-level access is determined by whether the user's role can view shifts.
    """

    @wraps(fn)
    def inner(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))
        # Verify the user has the required view permissions based on their role
        if not can_view_shifts(getattr(current_user, "role", "viewer")):
            flash("Access denied.")
            return redirect(url_for("home.index"))
        return fn(*args, **kwargs)

    return inner


def _manage_required(fn):
    """Decorator: restrict access to users with management privileges for shift scheduling.

    Allowed roles: admin, change_approver_1, change_approver_2.
    """
    return login_required(
        role_required(
            "admin", "change_approver_1", "change_approver_2", message="You cannot manage shifts."
        )(fn)
    )


def _self_assign_or_manage_required(fn):
    """
    Decorator: allow:
    - full shift managers (admin / change approvers) -> can assign/change any user
    - operators -> can only assign themselves (same user_id as current_user)
    """

    @wraps(fn)
    def inner(*args, **kwargs):
        # Must be logged in and able to view shifts (calendar is staff-only).
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))
        if not can_view_shifts(getattr(current_user, "role", "viewer")):
            flash("Access denied.")
            return redirect(url_for("home.index"))

        role = getattr(current_user, "role", "viewer")
        is_manager = role in ("admin", "change_approver_1", "change_approver_2")
        if not is_manager and role != "operator":
            flash("You cannot assign shifts.")
            return redirect(url_for("home.index"))
        return fn(*args, **kwargs)

    return inner


def _self_edit_or_manage_assignment_required(fn):
    """
    Decorator: allow:
    - full shift managers (admin / change approvers) -> can edit/delete any assignment
    - operator -> can only edit/delete assignments belonging to them
    """

    @wraps(fn)
    def inner(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))
        if not can_view_shifts(getattr(current_user, "role", "viewer")):
            flash("Access denied.")
            return redirect(url_for("home.index"))

        role = getattr(current_user, "role", "viewer")
        is_manager = role in ("admin", "change_approver_1", "change_approver_2")
        if not is_manager and role != "operator":
            flash("You cannot manage shift assignments.")
            return redirect(url_for("home.index"))

        # If operator: enforce ownership for assignment_id.
        if role == "operator":
            assignment_id = kwargs.get("assignment_id")
            # Be defensive: Flask typically passes route params as kwargs, but in case the
            # decorator sees positional args instead, fall back to the first arg.
            if assignment_id is None and args:
                assignment_id = args[0]
            if assignment_id is None:
                flash("Invalid assignment.")
                return redirect(url_for("shift_scheduler.index"))
            a = get_assignment(assignment_id)
            if a is None or a.user_id != current_user.id:
                flash("You can only edit your own assignment.")
                return redirect(url_for("shift_scheduler.index"))

        return fn(*args, **kwargs)

    return inner


def _parse_time(s: str | None) -> time | None:
    """Safely parse a time string in HH:MM or HH:MM:SS format.

    Returns a datetime.time object if parsing is successful, otherwise returns None.
    Extracted as a helper to ensure consistent time parsing across various form inputs.
    """
    if not s or not str(s).strip():
        return None
    parts = str(s).strip().split(":")
    if len(parts) < 2:
        return None
    try:
        h, m = int(parts[0]), int(parts[1])
        # Support optional seconds component
        sec = int(parts[2]) if len(parts) >= 3 else 0

        if 0 <= h <= 23 and 0 <= m <= 59 and 0 <= sec <= 59:
            return time(h, m, sec)
    except (ValueError, TypeError):
        pass
    return None


def _parse_date(s: str | None) -> date | None:
    """Parse YYYY-MM-DD to date. Returns None if invalid."""
    if not s or not str(s).strip():
        return None
    try:
        return date.fromisoformat(str(s).strip())
    except (ValueError, TypeError):
        return None


# Deterministic palette for operator colors (stable across reloads)
_OPERATOR_COLORS = [
    "#3b82f6",
    "#10b981",
    "#f59e0b",
    "#ef4444",
    "#8b5cf6",
    "#ec4899",
    "#06b6d4",
    "#84cc16",
    "#f97316",
    "#6366f1",
]


def _operator_color(user_id: int) -> str:
    """Return a deterministic hex color for the given user_id."""
    return _OPERATOR_COLORS[user_id % len(_OPERATOR_COLORS)]


def _shift_color(template_id: int, template_color: str | None) -> str:
    """Return template color if set, else deterministic color from template_id."""
    if template_color and template_color.strip():
        return template_color.strip()
    palette = [
        "#1d4ed8",
        "#047857",
        "#0040ff",
        "#b91c1c",
        "#6d28d9",
        "#be185d",
        "#0e7490",
        "#65a30d",
        "#c2410c",
        "#4f46e5",
    ]
    return palette[template_id % len(palette)]


def _violation_messages_for_date(user_id: int, reference_date: date) -> list[str]:
    """Retrieve and format rule violation messages for a specific user and date.

    This function checks all active scheduling rules (e.g., rest periods, max hours)
    and returns a deduplicated list of human-readable warning messages.
    """
    violations = check_rule_violations(user_id, reference_date) or []
    seen: set[str] = set()
    messages: list[str] = []
    for violation in violations:
        message = str(violation.get("message") or "").strip()
        if not message or message in seen:
            continue
        seen.add(message)
        messages.append(message)
    return messages


@bp.route("/")
@login_required
@_staff_required
def index():
    """Shift scheduler index: calendar and list."""
    config = get_shift_config()
    templates = list_shift_templates()
    assignable_users = (
        get_assignable_users() if current_user and getattr(current_user, "id", None) else []
    )
    # Default date range: current week
    start = request.args.get("start")
    end = request.args.get("end")
    start_date = _parse_date(start) if start else None
    end_date = _parse_date(end) if end else None
    assignments = list_assignments(start_date=start_date, end_date=end_date)
    # URL template for assignment change (JS replaces __ID__ with actual assignment id)
    assignment_change_url_template = url_for(
        "shift_scheduler.assignment_change", assignment_id=0
    ).replace("/0/", "/__ID__/")
    # Initial week for stats fragment (current week if no range)
    from datetime import timedelta

    today = date.today()
    initial_start = (start_date or (today - timedelta(days=today.weekday()))).isoformat()
    initial_end = (
        end_date or (today - timedelta(days=today.weekday()) + timedelta(days=6))
    ).isoformat()
    return render_template(
        "shift_scheduler/index.html",
        config=config,
        templates=templates,
        assignable_users=assignable_users,
        assignments=assignments,
        start_date=start_date,
        end_date=end_date,
        assignment_change_url_template=assignment_change_url_template,
        initial_stats_start=initial_start,
        initial_stats_end=initial_end,
    )


@bp.route("/config", methods=["GET", "POST"])
@login_required
@_manage_required
def config():
    """View or update shift schedule config (work mode, business hours)."""
    cfg = get_shift_config()
    if request.method == "POST":
        work_mode = request.form.get("work_mode", "").strip() or WORK_MODE_24H
        if work_mode not in (WORK_MODE_24H, WORK_MODE_BUSINESS_HOURS):
            work_mode = WORK_MODE_24H
        tz = request.form.get("timezone", "").strip() or "UTC"
        start_str = request.form.get("business_start_time", "").strip()
        end_str = request.form.get("business_end_time", "").strip()
        business_start = _parse_time(start_str) if start_str else None
        business_end = _parse_time(end_str) if end_str else None
        if work_mode == WORK_MODE_BUSINESS_HOURS and (not business_start or not business_end):
            flash("Business hours mode requires start and end time.")
            return redirect(url_for("shift_scheduler.config"))
        update_shift_config(
            work_mode=work_mode,
            business_start_time=business_start,
            business_end_time=business_end,
            timezone=tz,
        )
        flash("Shift schedule config updated.")
        return redirect(url_for("shift_scheduler.config"))
    return render_template("shift_scheduler/config.html", config=cfg)


@bp.route("/templates")
@login_required
@_manage_required
def templates_list():
    """List shift templates."""
    templates = list_shift_templates()
    templates_meta = {}
    for t in templates:
        overnight = is_overnight_shift(t)
        templates_meta[t.id] = {
            "is_night": is_night_shift(t.start_time, t.end_time),
            "is_overnight": overnight,
            "duration_hours": round(
                get_shift_duration_minutes(t.start_time, t.end_time, overnight) / 60,
                1,
            ),
        }
    return render_template(
        "shift_scheduler/templates_list.html",
        templates=templates,
        templates_meta=templates_meta,
    )


@bp.route("/templates/create", methods=["GET", "POST"])
@login_required
@_manage_required
def template_create():
    """Create a shift template."""
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        start_str = request.form.get("start_time", "").strip()
        end_str = request.form.get("end_time", "").strip()
        color = request.form.get("color", "").strip() or None
        min_people = request.form.get("min_people", type=int)
        max_people_raw = (request.form.get("max_people") or "").strip()
        max_people = int(max_people_raw) if max_people_raw.isdigit() else None
        if not name:
            flash("Name is required.")
            return redirect(url_for("shift_scheduler.template_create"))
        start_time = _parse_time(start_str)
        end_time = _parse_time(end_str)
        if start_time is None or end_time is None:
            flash("Valid start and end time (HH:MM) are required.")
            return redirect(url_for("shift_scheduler.template_create"))
        if min_people is None or min_people < 1:
            min_people = 1
        if max_people is not None and max_people < min_people:
            max_people = min_people
        create_shift_template(
            name=name,
            start_time=start_time,
            end_time=end_time,
            color=color,
            min_people=min_people,
            max_people=max_people,
        )
        flash("Shift template created.")
        return redirect(url_for("shift_scheduler.templates_list"))
    return render_template("shift_scheduler/template_form.html", template=None)


@bp.route("/templates/<int:template_id>/edit", methods=["GET", "POST"])
@login_required
@_manage_required
def template_edit(template_id: int):
    """Edit a shift template."""
    t = get_shift_template(template_id)
    if t is None:
        flash("Shift template not found.")
        return redirect(url_for("shift_scheduler.templates_list"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        start_str = request.form.get("start_time", "").strip()
        end_str = request.form.get("end_time", "").strip()
        color = request.form.get("color", "").strip() or None
        min_people = request.form.get("min_people", type=int)
        max_people_raw = (request.form.get("max_people") or "").strip()
        max_people = int(max_people_raw) if max_people_raw.isdigit() else None
        if not name:
            flash("Name is required.")
            return redirect(url_for("shift_scheduler.template_edit", template_id=template_id))
        start_time = _parse_time(start_str)
        end_time = _parse_time(end_str)
        if start_time is None or end_time is None:
            flash("Valid start and end time (HH:MM) are required.")
            return redirect(url_for("shift_scheduler.template_edit", template_id=template_id))
        if min_people is None or min_people < 1:
            min_people = 1
        if max_people is not None and max_people < min_people:
            max_people = min_people
        update_shift_template(
            template_id,
            name=name,
            start_time=start_time,
            end_time=end_time,
            color=color,
            min_people=min_people,
            max_people=max_people,
            max_people_set=True,
        )
        flash("Shift template updated.")
        return redirect(url_for("shift_scheduler.templates_list"))
    return render_template("shift_scheduler/template_form.html", template=t)


@bp.route("/templates/<int:template_id>/delete", methods=["POST"])
@login_required
@_manage_required
def template_delete(template_id: int):
    """Delete a shift template."""
    if delete_shift_template(template_id):
        flash("Shift template deleted.")
    else:
        flash("Shift template not found.")
    return redirect(url_for("shift_scheduler.templates_list"))


@bp.route("/fragments/assign")
@login_required
@_self_assign_or_manage_required
def fragment_assign():
    """HTML fragment: assign form for HTMX (e.g. load into panel when date clicked)."""
    templates = list_shift_templates()
    assignable_users = get_assignable_users()
    preset_date = request.args.get("date")
    if preset_date and _parse_date(preset_date) is None:
        preset_date = None
    return render_template(
        "shift_scheduler/_fragment_assign.html",
        templates=templates,
        assignable_users=assignable_users,
        preset_date=preset_date,
    )


@bp.route("/assign", methods=["GET", "POST"])
@login_required
@_self_assign_or_manage_required
def assign():
    """Assign or change a shift (user + template + date)."""
    templates = list_shift_templates()
    assignable_users = get_assignable_users()
    if request.method == "POST":
        user_id = request.form.get("user_id", type=int)
        template_id = request.form.get("shift_template_id", type=int) or None
        assignment_date = _parse_date(request.form.get("date", ""))
        is_off = request.form.get("is_off") == "1"
        if not user_id or not assignment_date:
            flash("User and date are required.")
            return redirect(url_for("shift_scheduler.assign"))

        # Operators can only assign themselves.
        if getattr(current_user, "role", "viewer") == "operator" and user_id != current_user.id:
            flash("Operators can only assign themselves.")
            return redirect(url_for("shift_scheduler.assign"))

        if not is_off and not template_id:
            flash("Select a shift template or check Off day.")
            return redirect(url_for("shift_scheduler.assign"))
        if is_off and template_id:
            flash("Off day cannot have a shift template.")
            return redirect(url_for("shift_scheduler.assign"))
        if not any(u.id == user_id for u in assignable_users):
            flash("Invalid user.")
            return redirect(url_for("shift_scheduler.assign"))
        if not is_off and get_shift_template(template_id) is None:
            flash("Invalid shift template.")
            return redirect(url_for("shift_scheduler.assign"))
        # Allow day-off even when prior-day overnight shift extends into this date.
        if is_off:
            can_off, off_error = can_add_day_off(user_id, assignment_date, ignore_overnight=False)
            if not can_off:
                if request.headers.get("HX-Request"):
                    return render_template(
                        "shift_scheduler/_fragment_assign_result.html",
                        success=False,
                        message=off_error or "Cannot add off day for this date.",
                    ), 200
                flash(off_error or "Cannot add off day for this date.")
                return redirect(url_for("shift_scheduler.assign"))
        try:
            create_assignment(
                user_id=user_id,
                assignment_date=assignment_date,
                created_by=current_user.id,
                shift_template_id=template_id,
                is_off=is_off,
            )
        except ValueError as e:
            if request.headers.get("HX-Request"):
                return render_template(
                    "shift_scheduler/_fragment_assign_result.html",
                    success=False,
                    message=str(e),
                ), 200
            flash(str(e))
            return redirect(url_for("shift_scheduler.assign"))
        warnings = _violation_messages_for_date(user_id, assignment_date)
        if request.headers.get("HX-Request"):
            return render_template(
                "shift_scheduler/_fragment_assign_result.html",
                success=True,
                message="Off day assigned." if is_off else "Shift assigned.",
                warnings=warnings,
            ), 200
        flash("Off day assigned." if is_off else "Shift assigned.")
        for warning in warnings:
            flash(f"Rule warning: {warning}")
        return redirect(url_for("shift_scheduler.index"))
    preset_date = request.args.get("date")
    if preset_date and _parse_date(preset_date) is None:
        preset_date = None
    return render_template(
        "shift_scheduler/assign.html",
        templates=templates,
        assignable_users=assignable_users,
        preset_date=preset_date,
    )


@bp.route("/assignment/<int:assignment_id>/change", methods=["GET", "POST"])
@login_required
@_self_edit_or_manage_assignment_required
def assignment_change(assignment_id: int):
    """Change or delete an assignment."""
    a = get_assignment(assignment_id)
    if a is None:
        flash("Assignment not found.")
        return redirect(url_for("shift_scheduler.index"))
    if request.method == "POST":
        if request.form.get("action") == "delete":
            if getattr(current_user, "role", "viewer") == "operator":
                msg = "Operators cannot delete assignments."
                if request.headers.get("HX-Request"):
                    return render_template(
                        "shift_scheduler/_fragment_assignment_change_result.html",
                        success=False,
                        message=msg,
                    ), 200
                flash(msg)
                return redirect(url_for("shift_scheduler.index"))
            delete_assignment(assignment_id)
            msg = "Assignment removed."
            if request.headers.get("HX-Request"):
                # Return result fragment immediately for backdrop UI.
                return render_template(
                    "shift_scheduler/_fragment_assignment_change_result.html",
                    success=True,
                    message=msg,
                ), 200
            flash(msg)
            return redirect(url_for("shift_scheduler.index"))
        is_off = request.form.get("is_off") == "1"
        template_id = request.form.get("shift_template_id", type=int) or None
        if is_off:
            can_off, off_error = can_add_day_off(a.user_id, a.date, ignore_overnight=False)
            if not can_off:
                msg = off_error or "Cannot add off day for this date."
                if request.headers.get("HX-Request"):
                    return render_template(
                        "shift_scheduler/_fragment_assignment_change_result.html",
                        success=False,
                        message=msg,
                    ), 200
                flash(msg)
                return redirect(url_for("shift_scheduler.index"))
            update_assignment(assignment_id, is_off=True)
            msg = "Assignment set to off day."
        elif template_id and get_shift_template(template_id):
            update_assignment(assignment_id, shift_template_id=template_id, is_off=False)
            msg = "Assignment updated."
        else:
            msg = "No changes made."
        warnings = _violation_messages_for_date(a.user_id, a.date)
        if request.headers.get("HX-Request"):
            return render_template(
                "shift_scheduler/_fragment_assignment_change_result.html",
                success=True,
                message=msg,
                warnings=warnings,
            ), 200
        flash(msg)
        for warning in warnings:
            flash(f"Rule warning: {warning}")
        return redirect(url_for("shift_scheduler.index"))
    templates = list_shift_templates()
    return render_template(
        "shift_scheduler/assignment_change.html",
        assignment=a,
        templates=templates,
        can_delete=getattr(current_user, "role", "viewer")
        in ("admin", "change_approver_1", "change_approver_2"),
    )


@bp.route("/fragments/assignment/<int:assignment_id>/change")
@login_required
@_self_edit_or_manage_assignment_required
def fragment_assignment_change(assignment_id: int):
    """
    HTML fragment: assignment change form loaded into a backdrop panel.
    Uses the same permissions as assignment_change.
    """
    a = get_assignment(assignment_id)
    if a is None:
        return render_template(
            "shift_scheduler/_fragment_assignment_change_result.html",
            success=False,
            message="Assignment not found.",
        ), 404
    templates = list_shift_templates()
    return render_template(
        "shift_scheduler/_fragment_assignment_change.html",
        assignment=a,
        templates=templates,
        can_delete=getattr(current_user, "role", "viewer")
        in ("admin", "change_approver_1", "change_approver_2"),
    )


@bp.route("/assignment/<int:assignment_id>/delete", methods=["POST"])
@login_required
@_manage_required
def assignment_delete(assignment_id: int):
    """Delete an assignment."""
    if delete_assignment(assignment_id):
        flash("Assignment removed.")
    else:
        flash("Assignment not found.")
    return redirect(request.referrer or url_for("shift_scheduler.index"))


@bp.route("/delete-range", methods=["POST"])
@login_required
@_manage_required
def delete_range():
    """Delete all assignments in an inclusive date range (manager-only)."""
    start_date = _parse_date(request.form.get("start_date"))
    end_date = _parse_date(request.form.get("end_date"))
    if start_date is None or end_date is None:
        flash("Start and end date are required.")
        return redirect(url_for("shift_scheduler.index"))
    if start_date > end_date:
        flash("Start date must be before end date.")
        return redirect(url_for("shift_scheduler.index"))

    deleted = delete_assignments_in_range(start_date=start_date, end_date=end_date)
    flash(
        f"Deleted {deleted} assignment{'s' if deleted != 1 else ''} from {start_date.isoformat()} to {end_date.isoformat()}."
    )
    return redirect(url_for("shift_scheduler.index"))


@bp.route("/copy-range", methods=["POST"])
@login_required
@_manage_required
def copy_range():
    """Copy assignments from one date range to another (manager-only)."""
    source_start = _parse_date(request.form.get("source_start_date"))
    source_end = _parse_date(request.form.get("source_end_date"))
    target_start = _parse_date(request.form.get("target_start_date"))
    target_end = _parse_date(request.form.get("target_end_date"))

    if source_start is None or source_end is None or target_start is None or target_end is None:
        flash("Source and target start/end dates are required.")
        return redirect(url_for("shift_scheduler.index"))
    if source_start > source_end:
        flash("Source start date must be before source end date.")
        return redirect(url_for("shift_scheduler.index"))
    if target_start > target_end:
        flash("Target start date must be before target end date.")
        return redirect(url_for("shift_scheduler.index"))

    try:
        result = copy_assignments_range(
            source_start=source_start,
            source_end=source_end,
            target_start=target_start,
            target_end=target_end,
            created_by=current_user.id,
        )
    except ValueError as e:
        flash(str(e))
        return redirect(url_for("shift_scheduler.index"))

    copied = int(result.get("copied_count") or 0)
    s0 = result["source_effective_start"].isoformat()
    s1 = result["source_effective_end"].isoformat()
    t0 = result["target_effective_start"].isoformat()
    t1 = result["target_effective_end"].isoformat()
    flash(f"Copied {copied} assignment{'s' if copied != 1 else ''} from {s0}–{s1} to {t0}–{t1}.")
    return redirect(url_for("shift_scheduler.index"))


@bp.route("/auto-assign", methods=["GET", "POST"])
@login_required
@_manage_required
def auto_assign():
    """Auto-assign shifts for multiple staff over a month with day-off rules."""
    templates = list_shift_templates()
    assignable_users = get_assignable_users()
    if request.method == "POST":
        user_ids = request.form.getlist("user_ids", type=int)
        start_str = request.form.get("start_date", "").strip()
        end_str = request.form.get("end_date", "").strip()
        shift_template_ids = request.form.getlist("shift_template_ids", type=int)
        off_days_per_week = request.form.get("off_days_per_week", type=int)
        if off_days_per_week is None:
            off_days_per_week = 2
        if off_days_per_week < 0:
            off_days_per_week = 0
        if off_days_per_week > 6:
            off_days_per_week = 6
        fill_all_staff_each_day = request.form.get("fill_all_staff_each_day") == "1"
        coverage_policy = (
            request.form.get("coverage_policy", "coverage_first_soften").strip()
            or "coverage_first_soften"
        )
        coverage_first_soften = coverage_policy == "coverage_first_soften"

        start_date = _parse_date(start_str)
        end_date = _parse_date(end_str)
        if not user_ids:
            msg = "Select at least one staff."
            if request.headers.get("HX-Request"):
                return render_template(
                    "shift_scheduler/_fragment_auto_assign_result.html",
                    success=False,
                    message=msg,
                    title="Auto-assign could not start",
                    details=[],
                    tone="error",
                ), 200
            flash(msg)
            return redirect(url_for("shift_scheduler.auto_assign"))
        if not start_date or not end_date:
            msg = "Start and end date are required."
            if request.headers.get("HX-Request"):
                return render_template(
                    "shift_scheduler/_fragment_auto_assign_result.html",
                    success=False,
                    message=msg,
                    title="Auto-assign could not start",
                    details=[],
                    tone="error",
                ), 200
            flash(msg)
            return redirect(url_for("shift_scheduler.auto_assign"))
        if start_date > end_date:
            msg = "Start date must be before end date."
            if request.headers.get("HX-Request"):
                return render_template(
                    "shift_scheduler/_fragment_auto_assign_result.html",
                    success=False,
                    message=msg,
                    title="Auto-assign could not start",
                    details=[],
                    tone="error",
                ), 200
            flash(msg)
            return redirect(url_for("shift_scheduler.auto_assign"))
        if not shift_template_ids:
            msg = "Select at least one shift template slot."
            if request.headers.get("HX-Request"):
                return render_template(
                    "shift_scheduler/_fragment_auto_assign_result.html",
                    success=False,
                    message=msg,
                    title="Auto-assign could not start",
                    details=[],
                    tone="error",
                ), 200
            flash(msg)
            return redirect(url_for("shift_scheduler.auto_assign"))

        # Coverage feasibility check: verify that global capacity meets required slots.
        # This helps pre-emptively warn the user if their allocation criteria (off-days vs staff count)
        # will result in coverage gaps.
        result = auto_distribute_for_period(
            user_ids=user_ids,
            start_date=start_date,
            end_date=end_date,
            shift_template_ids=shift_template_ids,
            created_by=current_user.id,
            off_days_per_week=off_days_per_week,
            fill_all_staff_each_day=fill_all_staff_each_day,
            coverage_first_soften=coverage_first_soften,
        )
        warnings = list(result.get("warnings", []))
        diagnostics = list(result.get("diagnostics", []))
        capacity_gaps = list(result.get("capacity_gaps", []))
        if result["errors"]:
            msg = "Created {} assignments for {} users, but some shifts could not be fully covered.".format(
                result["created_count"], result["user_count"]
            )
            details = list(result["errors"][:5])
            if len(result["errors"]) > 5:
                details.append(
                    "More issues were found. Narrow the date range to review details week by week."
                )
            if warnings:
                details.extend(warnings[:2])
            if diagnostics:
                relaxed = [d for d in diagnostics if d.get("phase") == "fallback"]
                if relaxed:
                    details.append(f"Coverage-first fallback was used {len(relaxed)} time(s).")
            details.append(
                "Tip: add more staff, reduce minimum people per shift, or lower off-days per week."
            )
            tone = "warning"
        elif warnings:
            msg = "Created {} assignments for {} users with staffing warnings.".format(
                result["created_count"], result["user_count"]
            )
            details = []
            if capacity_gaps:
                total_shortage = sum(int(g.get("shortage_slots", 0)) for g in capacity_gaps)
                max_single_gap = max(int(g.get("shortage_slots", 0)) for g in capacity_gaps)
                if total_shortage > 0:
                    details.append(
                        f"Minimum coverage is short by {total_shortage} shift slot(s) in total for the selected period."
                    )
                    details.append(
                        f"Action: add at least {max_single_gap} more staff member(s), or reduce minimum people per shift by {max_single_gap} on affected days."
                    )
                for gap in capacity_gaps[:2]:
                    start_iso = str(gap.get("week_start", ""))
                    end_iso = str(gap.get("week_end", ""))
                    try:
                        start_fmt = datetime.strptime(start_iso, "%Y-%m-%d").strftime("%d %b %Y")
                        end_fmt = datetime.strptime(end_iso, "%Y-%m-%d").strftime("%d %b %Y")
                    except ValueError:
                        start_fmt = start_iso
                        end_fmt = end_iso
                    required = int(gap.get("required_slots", 0))
                    available = int(gap.get("available_slots", 0))
                    shortage = int(gap.get("shortage_slots", 0))
                    details.append(
                        f"{start_fmt} to {end_fmt}: need {required} slots, capacity {available} (short by {shortage})."
                    )
                if len(capacity_gaps) > 2:
                    details.append(f"...and {len(capacity_gaps) - 2} more period(s) with shortage.")
            details.extend(warnings[:3])
            if diagnostics:
                relaxed = [d for d in diagnostics if d.get("phase") == "fallback"]
                if relaxed:
                    details.append(
                        f"Coverage-first fallback was used {len(relaxed)} time(s) to keep shifts filled."
                    )
                    details.append(
                        "Action: review affected days and consider adding backup staff or lowering off-days target for that week."
                    )
            tone = "warning"
        else:
            msg = "Created {} assignments for {} users.".format(
                result["created_count"], result["user_count"]
            )
            details = []
            tone = "success"
        if request.headers.get("HX-Request"):
            return render_template(
                "shift_scheduler/_fragment_auto_assign_result.html",
                success=result["created_count"] > 0,
                message=msg,
                title="Auto-assign completed",
                details=details,
                tone=tone,
            ), 200
        flash(msg)
        return redirect(url_for("shift_scheduler.index"))
    return render_template(
        "shift_scheduler/auto_assign.html",
        templates=templates,
        assignable_users=assignable_users,
        night_shift_threshold=NIGHT_SHIFT_THRESHOLD,
        max_consecutive_work_days=MAX_CONSECUTIVE_WORK_DAYS,
        max_weekly_hours=MAX_WEEKLY_HOURS,
        min_weekly_hours=MIN_WEEKLY_HOURS,
        target_weekly_hours=TARGET_WEEKLY_HOURS,
        min_rest_hours=MIN_REST_BETWEEN_SHIFTS_HOURS,
        night_shift_start=NIGHT_SHIFT_START.strftime("%H:%M"),
        night_shift_end=NIGHT_SHIFT_END.strftime("%H:%M"),
    )


@bp.route("/api/assignments")
@login_required
@_staff_required
def api_assignments():
    """JSON: assignments in date range for FullCalendar. Optional user_id filters to that user (My Schedule)."""
    start_date = _parse_date(request.args.get("start"))
    end_date = _parse_date(request.args.get("end"))
    user_id_param = request.args.get("user_id", type=int)
    assignments = list_assignments(start_date=start_date, end_date=end_date)
    if user_id_param is not None:
        assignments = [a for a in assignments if a.user_id == user_id_param]
    templates = {t.id: t for t in list_shift_templates()}
    users = {
        u.id: u.username
        for u in User.query.filter(User.id.in_({a.user_id for a in assignments})).all()
    }
    events = []
    for a in assignments:
        # Off-day: emitted as all-day event (handled in off-day branch below)
        if getattr(a, "is_off", False):
            events.append(
                {
                    "id": f"off-{a.id}",
                    "title": users.get(a.user_id, f"User {a.user_id}"),
                    "allDay": True,
                    "start": a.date.isoformat(),
                    "end": (a.date + timedelta(days=1)).isoformat(),
                    "backgroundColor": "#f4f4f5",
                    "classNames": ["fc-event-off"],
                    "extendedProps": {
                        "assignmentId": a.id,
                        "userId": a.user_id,
                        "templateName": "OFF",
                        "shiftLabel": "OFF",
                        "shiftColor": "#64748b",
                        "isOff": True,
                    },
                }
            )
            continue
        t = templates.get(a.shift_template_id) if a.shift_template_id else None
        if not t:
            continue
        # FullCalendar expects start/end as ISO datetime; we have date + template times
        start_dt = datetime.combine(a.date, t.start_time)
        end_dt = datetime.combine(a.date, t.end_time)
        if t.end_time <= t.start_time:
            end_dt += timedelta(days=1)
        shift_color = _shift_color(t.id, t.color)
        base_props = {
            "assignmentId": a.id,
            "userId": a.user_id,
            "templateName": t.name,
            "shiftLabel": t.name,
            "shiftColor": shift_color,
        }
        # Overnight shift: emit two segments so month view shows continuation at start of next day (same color)
        if end_dt.date() > start_dt.date():
            midnight_after = datetime.combine(start_dt.date() + timedelta(days=1), time(0, 0))
            events.append(
                {
                    "id": str(a.id),
                    "title": users.get(a.user_id, f"User {a.user_id}"),
                    "start": start_dt.isoformat(),
                    "end": midnight_after.isoformat(),
                    "backgroundColor": _operator_color(a.user_id),
                    "extendedProps": {**base_props, "isContinuation": False},
                }
            )
            events.append(
                {
                    "id": f"{a.id}-cont",
                    "title": users.get(a.user_id, f"User {a.user_id}"),
                    "start": midnight_after.isoformat(),
                    "end": end_dt.isoformat(),
                    "backgroundColor": _operator_color(a.user_id),
                    "extendedProps": {**base_props, "isContinuation": True},
                }
            )
        else:
            events.append(
                {
                    "id": str(a.id),
                    "title": users.get(a.user_id, f"User {a.user_id}"),
                    "start": start_dt.isoformat(),
                    "end": end_dt.isoformat(),
                    "backgroundColor": _operator_color(a.user_id),
                    "extendedProps": {**base_props},
                }
            )
    from flask import jsonify

    return jsonify(events)


@bp.route("/fragments/stats")
@login_required
@_staff_required
def fragment_stats():
    """HTML fragment: shift stats for date range (for HTMX)."""
    start_date = _parse_date(request.args.get("start"))
    end_date = _parse_date(request.args.get("end"))
    if start_date is None or end_date is None:
        from datetime import timedelta

        today = date.today()
        start_date = today - timedelta(days=today.weekday())
        end_date = start_date + timedelta(days=6)
    assignments = list_assignments(start_date=start_date, end_date=end_date)
    num_shifts = len(assignments)
    num_people = len({a.user_id for a in assignments})
    return render_template(
        "shift_scheduler/_fragment_stats.html",
        num_shifts=num_shifts,
        num_people=num_people,
        start_date=start_date,
        end_date=end_date,
    )


@bp.route("/fragments/analytics")
@login_required
@_staff_required
def fragment_analytics():
    """HTML fragment: per-user schedule violation warnings for the viewed date range."""
    start_date = _parse_date(request.args.get("start"))
    end_date = _parse_date(request.args.get("end"))

    today = date.today()
    if start_date is None or end_date is None:
        start_date = today - timedelta(days=today.weekday())
        end_date = start_date + timedelta(days=6)

    # Convert the calendar's visible range into the *displayed month* boundaries.
    # FullCalendar month view ranges often include trailing days from adjacent months; choose
    # the midpoint date so we land inside the intended displayed month.
    range_days = max(0, (end_date - start_date).days)
    reference_month_date = start_date + timedelta(days=range_days // 2)
    month_start = date(reference_month_date.year, reference_month_date.month, 1)
    if reference_month_date.month == 12:
        month_end = date(reference_month_date.year + 1, 1, 1) - timedelta(days=1)
    else:
        month_end = date(reference_month_date.year, reference_month_date.month + 1, 1) - timedelta(
            days=1
        )
    user_id_param = request.args.get("user_id", type=int)
    assignable_users = get_assignable_users()
    # Show violations only for operator roles
    assignable_users = [u for u in assignable_users if u.role == "operator"]
    if user_id_param:
        assignable_users = [u for u in assignable_users if u.id == user_id_param]

    # Aggregate weekly violations across the displayed month.
    month_assignments = list_assignments(start_date=month_start, end_date=month_end)
    templates_by_id = {t.id: t for t in list_shift_templates()}

    def week_key_monday(d: date) -> date:
        return d - timedelta(days=d.weekday())

    weeks_in_month: list[date] = []
    cursor = week_key_monday(month_start)
    while cursor <= month_end:
        weeks_in_month.append(cursor)
        cursor += timedelta(days=7)

    weekly_summary_types = {"max_weekly_hours", "low_weekly_hours", "max_consecutive_days"}

    violations_by_user: dict = {}
    for u in assignable_users:
        combined: list[dict] = []
        for wk in weeks_in_month:
            wk_start, wk_end = get_iso_week_bounds(wk)
            # Evaluate rules using the week end (Sunday) as the reference_date so
            # end-of-week chains (e.g., night shift streaks) are detected reliably.
            user_violations = check_rule_violations(u.id, wk_end)
            if not user_violations:
                user_violations = []

            # Fix-up: night_shift_limit should trigger if a streak reaches the threshold
            # anywhere within the week, not only when it ends on wk_end.
            # Compute max consecutive-night streak in [wk_start, wk_end] using the month assignments
            # we already loaded (avoid N queries).
            max_streak = 0
            streak_end_date: date | None = None
            current_streak = 0
            day_cursor = wk_start
            # Build a quick lookup for this user's assignments by date within the month.
            user_assignments_by_date = {a.date: a for a in month_assignments if a.user_id == u.id}
            while day_cursor <= wk_end:
                a = user_assignments_by_date.get(day_cursor)
                if a and not getattr(a, "is_off", False) and getattr(a, "shift_template_id", None):
                    t = templates_by_id.get(a.shift_template_id)
                    if t and is_night_shift(t.start_time, t.end_time):
                        current_streak += 1
                    else:
                        current_streak = 0
                else:
                    current_streak = 0
                if current_streak > max_streak:
                    max_streak = current_streak
                    streak_end_date = day_cursor
                day_cursor += timedelta(days=1)

            # Remove any existing night_shift_limit from weekly rules (may be missed/incorrect),
            # then add our computed one if applicable.
            user_violations = [v for v in user_violations if v.get("type") != "night_shift_limit"]
            if max_streak >= NIGHT_SHIFT_THRESHOLD and streak_end_date is not None:
                user_violations.append(
                    {
                        "type": "night_shift_limit",
                        "severity": "warning",
                        "message": f"{max_streak} consecutive night shifts; mandatory rest day recommended after shift {NIGHT_SHIFT_THRESHOLD}.",
                        "affected_dates": [
                            streak_end_date - timedelta(days=i) for i in range(max_streak)
                        ],
                        "details": {
                            "consecutive_nights": max_streak,
                            "threshold": NIGHT_SHIFT_THRESHOLD,
                        },
                    }
                )

            if not user_violations:
                continue
            for v in user_violations:
                v2 = dict(v)
                v2["week_start"] = wk_start
                v2["week_end"] = wk_end
                if v2.get("type") in weekly_summary_types:
                    v2["message"] = f"Week of {wk_start.strftime('%d %b')}: {v2.get('message', '')}"
                combined.append(v2)
        if combined:
            violations_by_user[u.id] = {"username": u.username, "violations": combined}

    # Coverage gaps (hourly buckets) across the displayed month.
    cfg = get_shift_config()
    work_mode = getattr(cfg, "work_mode", WORK_MODE_24H) if cfg else WORK_MODE_24H
    business_start_time = getattr(cfg, "business_start_time", None) if cfg else None
    business_end_time = getattr(cfg, "business_end_time", None) if cfg else None
    operator_ids = [u.id for u in assignable_users]
    coverage_gaps = find_hourly_coverage_gaps(
        start_date=month_start,
        end_date=month_end,
        work_mode=work_mode,
        business_start_time=business_start_time,
        business_end_time=business_end_time,
        operator_user_ids=operator_ids,
    )
    # Keep the fragment compact; show only first N dates.
    coverage_gaps_limit = 10
    coverage_gaps_truncated = coverage_gaps[:coverage_gaps_limit]
    coverage_gaps_more_count = max(0, len(coverage_gaps) - len(coverage_gaps_truncated))
    total_missing_hour_buckets = sum(len(g.get("missing_hours") or []) for g in coverage_gaps)
    total_coverage_gap_days = len(coverage_gaps)

    return render_template(
        "shift_scheduler/_fragment_analytics.html",
        violations_by_user=violations_by_user,
        coverage_gaps=coverage_gaps_truncated,
        coverage_gaps_more_count=coverage_gaps_more_count,
        total_missing_hour_buckets=total_missing_hour_buckets,
        total_coverage_gap_days=total_coverage_gap_days,
        total_violations=(
            sum(len(d["violations"]) for d in violations_by_user.values())
            + int(total_coverage_gap_days or 0)
        ),
        start_date=month_start,
        end_date=month_end,
    )


@bp.route("/fragments/operator-week-summary")
@login_required
@_staff_required
def fragment_operator_week_summary():
    """
    HTML fragment: per-operator summary grouped by week for the current month.

    For each week in the current month:
    - shift_count: count of non-off assignments
    - dayoff_count: count of off-day assignments
    """
    today = date.today()
    month_start = date(today.year, today.month, 1)
    if today.month == 12:
        month_end = date(today.year + 1, 1, 1) - timedelta(days=1)
    else:
        month_end = date(today.year, today.month + 1, 1) - timedelta(days=1)

    # Week starts on Monday.
    def week_start_for(d: date) -> date:
        return d - timedelta(days=d.weekday())

    # Fetch all assignments that intersect the month to avoid N+1 queries.
    assignments = list_assignments(start_date=month_start, end_date=month_end)

    # Resolve usernames for display.
    user_ids = {a.user_id for a in assignments}
    from app_db.models import User as UserModel

    users = UserModel.query.filter(UserModel.id.in_(user_ids)).all() if user_ids else []
    usernames = {u.id: u.username for u in users}

    weeks = []
    # Iterate week windows that overlap the month.
    cursor = week_start_for(month_start)
    while cursor <= month_end:
        w_start = cursor
        w_end = min(cursor + timedelta(days=6), month_end)

        counts_by_user = {}
        for a in assignments:
            if a.date < w_start or a.date > w_end:
                continue
            counts_by_user.setdefault(a.user_id, {"shift_count": 0, "dayoff_count": 0})
            if getattr(a, "is_off", False):
                counts_by_user[a.user_id]["dayoff_count"] += 1
            else:
                counts_by_user[a.user_id]["shift_count"] += 1

        rows = []
        for uid, counts in sorted(counts_by_user.items(), key=lambda kv: usernames.get(kv[0], "")):
            rows.append(
                {
                    "user_id": uid,
                    "username": usernames.get(uid, f"User {uid}"),
                    "shift_count": counts["shift_count"],
                    "dayoff_count": counts["dayoff_count"],
                }
            )

        weeks.append({"start_date": w_start, "end_date": w_end, "rows": rows})
        cursor = cursor + timedelta(days=7)

    return render_template(
        "shift_scheduler/_fragment_operator_week_summary.html",
        weeks=weeks,
        month_start=month_start,
        month_end=month_end,
    )


@bp.route("/fragments/on-shift")
@login_required
def fragment_on_shift():
    """
    HTML fragment: operators currently on shift (based on current time).

    Includes overnight shifts by evaluating assignments from (today - 1) through today.
    """
    cfg = get_shift_config()
    tz_name = getattr(cfg, "timezone", None) or "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("UTC")

    now = datetime.now(tz)
    today = now.date()
    start_date = today - timedelta(days=1)

    assignments = list_assignments(start_date=start_date, end_date=today)
    if not assignments:
        return render_template("shift_scheduler/_fragment_on_shift.html", people=[])

    # Resolve shift templates once (avoid relationship lazy loads).
    templates_by_id = {t.id: t for t in list_shift_templates()}
    user_ids = {a.user_id for a in assignments}
    users_by_id = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()}

    people: list[dict] = []
    for a in assignments:
        if getattr(a, "is_off", False):
            continue
        if not getattr(a, "shift_template_id", None):
            continue

        t = templates_by_id.get(a.shift_template_id)
        if not t:
            continue

        shift_start = datetime.combine(a.date, t.start_time).replace(tzinfo=tz)
        shift_end = datetime.combine(a.date, t.end_time).replace(tzinfo=tz)
        if t.end_time <= t.start_time:
            # Overnight / 24h template: shift ends next day.
            shift_end = shift_end + timedelta(days=1)

        # Start inclusive, end exclusive.
        if not (shift_start <= now < shift_end):
            continue

        u = users_by_id.get(a.user_id)
        if not u:
            continue

        people.append(
            {
                "username": u.username,
                "phone_whatsapp": u.phone_whatsapp,
                "teams_url": u.teams_url,
                # Included only for stable ordering; template doesn't show it.
                "_shift_start": shift_start,
            }
        )

    people.sort(key=lambda p: p["_shift_start"])
    for p in people:
        p.pop("_shift_start", None)

    return render_template("shift_scheduler/_fragment_on_shift.html", people=people)
