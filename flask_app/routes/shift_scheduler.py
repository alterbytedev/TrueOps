"""Shift Scheduler: calendar, config, templates, and assignments."""

from __future__ import annotations

from datetime import date, time
from functools import wraps
from typing import Optional

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app_db import can_view_shifts
from app_db.models import User
from app_db.shift_scheduler import (
    WORK_MODE_24H,
    WORK_MODE_BUSINESS_HOURS,
    create_assignment,
    create_shift_template,
    delete_assignment,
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
from flask_app.routes.permissions import role_required

bp = Blueprint("shift_scheduler", __name__, url_prefix="/shift-scheduler")


def _staff_required(fn):
    """Decorator: require login and staff (can_view_shifts)."""

    @wraps(fn)
    def inner(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))
        if not can_view_shifts(getattr(current_user, "role", "viewer")):
            flash("Access denied.")
            return redirect(url_for("home.index"))
        return fn(*args, **kwargs)

    return inner


def _manage_required(fn):
    """Decorator: require login and shift manage role (admin, change_approver_1, change_approver_2)."""
    return login_required(
        role_required("admin", "change_approver_1", "change_approver_2", message="You cannot manage shifts.")(fn)
    )


def _parse_time(s: Optional[str]) -> Optional[time]:
    """Parse HH:MM or HH:MM:SS to time. Returns None if invalid."""
    if not s or not str(s).strip():
        return None
    parts = str(s).strip().split(":")
    if len(parts) < 2:
        return None
    try:
        h, m = int(parts[0]), int(parts[1])
        if len(parts) >= 3:
            sec = int(parts[2])
        else:
            sec = 0
        if 0 <= h <= 23 and 0 <= m <= 59 and 0 <= sec <= 59:
            return time(h, m, sec)
    except (ValueError, TypeError):
        pass
    return None


def _parse_date(s: Optional[str]) -> Optional[date]:
    """Parse YYYY-MM-DD to date. Returns None if invalid."""
    if not s or not str(s).strip():
        return None
    try:
        return date.fromisoformat(str(s).strip())
    except (ValueError, TypeError):
        return None


@bp.route("/")
@login_required
@_staff_required
def index():
    """Shift scheduler index: calendar and list."""
    config = get_shift_config()
    templates = list_shift_templates()
    assignable_users = get_assignable_users() if current_user and getattr(current_user, "id", None) else []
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
    initial_end = (end_date or (today - timedelta(days=today.weekday()) + timedelta(days=6))).isoformat()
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
    return render_template("shift_scheduler/templates_list.html", templates=templates)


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
        if not name:
            flash("Name is required.")
            return redirect(url_for("shift_scheduler.template_create"))
        start_time = _parse_time(start_str)
        end_time = _parse_time(end_str)
        if start_time is None or end_time is None:
            flash("Valid start and end time (HH:MM) are required.")
            return redirect(url_for("shift_scheduler.template_create"))
        create_shift_template(name=name, start_time=start_time, end_time=end_time, color=color)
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
        if not name:
            flash("Name is required.")
            return redirect(url_for("shift_scheduler.template_edit", template_id=template_id))
        start_time = _parse_time(start_str)
        end_time = _parse_time(end_str)
        if start_time is None or end_time is None:
            flash("Valid start and end time (HH:MM) are required.")
            return redirect(url_for("shift_scheduler.template_edit", template_id=template_id))
        update_shift_template(
            template_id,
            name=name,
            start_time=start_time,
            end_time=end_time,
            color=color,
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


@bp.route("/assign", methods=["GET", "POST"])
@login_required
@_manage_required
def assign():
    """Assign or change a shift (user + template + date)."""
    templates = list_shift_templates()
    assignable_users = get_assignable_users()
    if request.method == "POST":
        user_id = request.form.get("user_id", type=int)
        template_id = request.form.get("shift_template_id", type=int)
        assignment_date = _parse_date(request.form.get("date", ""))
        if not user_id or not template_id or not assignment_date:
            flash("User, shift template, and date are required.")
            return redirect(url_for("shift_scheduler.assign"))
        if get_shift_template(template_id) is None:
            flash("Invalid shift template.")
            return redirect(url_for("shift_scheduler.assign"))
        if not any(u.id == user_id for u in assignable_users):
            flash("Invalid user.")
            return redirect(url_for("shift_scheduler.assign"))
        create_assignment(
            user_id=user_id,
            shift_template_id=template_id,
            assignment_date=assignment_date,
            created_by=current_user.id,
        )
        flash("Shift assigned.")
        return redirect(url_for("shift_scheduler.index"))
    return render_template(
        "shift_scheduler/assign.html",
        templates=templates,
        assignable_users=assignable_users,
    )


@bp.route("/assignment/<int:assignment_id>/change", methods=["GET", "POST"])
@login_required
@_manage_required
def assignment_change(assignment_id: int):
    """Change or delete an assignment."""
    a = get_assignment(assignment_id)
    if a is None:
        flash("Assignment not found.")
        return redirect(url_for("shift_scheduler.index"))
    if request.method == "POST":
        if request.form.get("action") == "delete":
            delete_assignment(assignment_id)
            flash("Assignment removed.")
            return redirect(url_for("shift_scheduler.index"))
        template_id = request.form.get("shift_template_id", type=int)
        if template_id and get_shift_template(template_id):
            update_assignment(assignment_id, shift_template_id=template_id)
            flash("Assignment updated.")
        return redirect(url_for("shift_scheduler.index"))
    templates = list_shift_templates()
    return render_template("shift_scheduler/assignment_change.html", assignment=a, templates=templates)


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
    users = {u.id: u.username for u in User.query.filter(User.id.in_({a.user_id for a in assignments})).all()}
    events = []
    for a in assignments:
        t = templates.get(a.shift_template_id)
        if not t:
            continue
        # FullCalendar expects start/end as ISO datetime; we have date + template times
        from datetime import datetime, timedelta
        start_dt = datetime.combine(a.date, t.start_time)
        end_dt = datetime.combine(a.date, t.end_time)
        if t.end_time <= t.start_time:
            end_dt += timedelta(days=1)
        events.append({
            "id": str(a.id),
            "title": users.get(a.user_id, f"User {a.user_id}"),
            "start": start_dt.isoformat(),
            "end": end_dt.isoformat(),
            "backgroundColor": t.color or None,
            "extendedProps": {
                "assignmentId": a.id,
                "userId": a.user_id,
                "templateName": t.name,
            },
        })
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
