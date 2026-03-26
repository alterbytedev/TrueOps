from flask import (
    Blueprint,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required

from app_db import (
    add_todo_item,
    count_changes_for_status_board,
    count_my_change_requests,
    count_my_open_tickets,
    count_open_tickets_assigned_to,
    count_pending_approvals_for,
    count_sla_breached,
    count_sla_on_track,
    count_sla_warning,
    count_unassigned_open_tickets,
    create_notepad,
    delete_notepad,
    delete_todo_item,
    get_notepad,
    get_todo_items,
    get_upcoming_events,
    list_notepads,
    toggle_todo_item,
    update_notepad,
)

bp = Blueprint("home", __name__)


def _is_ajax() -> bool:
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def build_ticket_assignment_district(
    *,
    on_track_count: int,
    warning_count: int,
    breached_count: int,
) -> dict[str, object]:
    """Build the ticket-assignment district payload for the home dashboard.

    The helper stays pure so unit tests can assert the dashboard structure without
    needing a Flask request context or database access.
    """
    ticket_word = "ticket" if on_track_count == 1 else "tickets"
    total_count = on_track_count + warning_count + breached_count

    return {
        "eyebrow": "Ticket assignment district",
        "headline": f"{on_track_count} {ticket_word} on track",
        "summary": (
            f"{warning_count} at 90% of SLA and {breached_count} over SLA. "
            "Use this district to keep the queue balanced before tickets drift."
        ),
        "total_count": total_count,
        "review_label": "Review queue",
        "review_endpoint": "service_desk.index",
        "review_endpoint_args": {"status": "active"},
        "cards": [
            {
                "label": "Tickets on Track",
                "count": on_track_count,
                "note": "Healthy queue",
                "icon": "check-circle-2",
                "variant": "success",
                "endpoint": "service_desk.index",
                "endpoint_args": {"sla": "on_track", "status": "active"},
            },
            {
                "label": "90% of SLA",
                "count": warning_count,
                "note": "Watch closely",
                "icon": "alarm-clock-check",
                "variant": "warning",
                "endpoint": "service_desk.index",
                "endpoint_args": {"sla": "warning", "status": "active"},
            },
            {
                "label": "Over SLA",
                "count": breached_count,
                "note": "Escalate now",
                "icon": "alert-octagon",
                "variant": "critical",
                "endpoint": "service_desk.index",
                "endpoint_args": {"sla": "breached", "status": "active"},
            },
        ],
    }


@bp.route("/")
@login_required
def index():
    events_data = get_upcoming_events(limit=15, viewer_user=current_user)

    # Dashboard stats for the current user
    my_open_tickets = count_open_tickets_assigned_to(current_user.id, viewer_user=current_user)
    pending_approvals_count, pending_approvals_link_status = count_pending_approvals_for(
        current_user
    )
    my_change_requests_count = count_my_change_requests(current_user.id, viewer_user=current_user)
    unassigned_open_tickets = count_unassigned_open_tickets(viewer_user=current_user)
    sla_on_track_count = count_sla_on_track()
    sla_warning_count = count_sla_warning()
    sla_breached_count = count_sla_breached()

    # For requestors (who might not be staff)
    my_requested_tickets = count_my_open_tickets(current_user.id, viewer_user=current_user)

    # Personal Notes & Todos
    todo_items = get_todo_items(current_user.id)
    todo_active = [item for item in todo_items if not item.completed]
    todo_completed = [item for item in todo_items if item.completed]

    notepads = list_notepads(current_user.id)

    active_notepad_id = request.args.get("note", type=int)
    active_notepad = None
    if active_notepad_id:
        active_notepad = get_notepad(current_user.id, active_notepad_id)

    if not active_notepad and notepads:
        active_notepad = notepads[0]

    todo_initial = {
        "active": [{"id": x.id, "text": x.text} for x in todo_active],
        "archived": [{"id": x.id, "text": x.text} for x in todo_completed],
    }

    change_status_counts = count_changes_for_status_board(viewer_user=current_user)
    ticket_assignment_district = build_ticket_assignment_district(
        on_track_count=sla_on_track_count,
        warning_count=sla_warning_count,
        breached_count=sla_breached_count,
    )
    ticket_assignment_district["review_href"] = url_for(
        ticket_assignment_district["review_endpoint"],
        **ticket_assignment_district["review_endpoint_args"],
    )
    for card in ticket_assignment_district["cards"]:
        card["href"] = url_for(card["endpoint"], **card["endpoint_args"])

    return render_template(
        "home.html",
        work_events=events_data["work"],
        pending_events=events_data["pending"],
        my_open_tickets=my_open_tickets,
        pending_approvals_count=pending_approvals_count,
        pending_approvals_link_status=pending_approvals_link_status,
        my_change_requests_count=my_change_requests_count,
        my_requested_tickets=my_requested_tickets,
        unassigned_open_tickets=unassigned_open_tickets,
        sla_on_track_count=sla_on_track_count,
        sla_warning_count=sla_warning_count,
        sla_breached_count=sla_breached_count,
        ticket_assignment_district=ticket_assignment_district,
        change_status_counts=change_status_counts,
        todo_active=todo_active,
        todo_completed=todo_completed,
        todo_initial=todo_initial,
        notepads=notepads,
        active_notepad=active_notepad,
    )


@bp.route("/todo/add", methods=["POST"])
@login_required
def todo_add():
    text_content = (request.form.get("text") or "").strip()
    if text_content:
        item = add_todo_item(current_user.id, text_content)
        if _is_ajax():
            return jsonify({"ok": True, "id": item.id, "text": item.text})
    elif _is_ajax():
        return jsonify({"ok": False}), 400
    return redirect(url_for("home.index"))


@bp.route("/todo/toggle/<int:item_id>", methods=["POST"])
@login_required
def todo_toggle(item_id):
    item = toggle_todo_item(current_user.id, item_id)
    if _is_ajax():
        if item:
            return jsonify({"ok": True, "completed": item.completed})
        return jsonify({"ok": False}), 404
    return redirect(url_for("home.index"))


@bp.route("/todo/delete/<int:item_id>", methods=["POST"])
@login_required
def todo_delete(item_id):
    delete_todo_item(current_user.id, item_id)
    if _is_ajax():
        return jsonify({"ok": True})
    return redirect(url_for("home.index"))


@bp.route("/notepad/create", methods=["POST"])
@login_required
def notepad_create():
    title = (request.form.get("title") or "New Note").strip()
    new_note = create_notepad(current_user.id, title=title)
    if request.headers.get("HX-Request"):
        fragment = notepad_panel(new_note.id)
        resp = make_response(fragment)
        resp.headers["HX-Push-Url"] = url_for("home.index", note=new_note.id)
        return resp
    if _is_ajax():
        return jsonify({"ok": True, "id": new_note.id, "title": new_note.title})
    return redirect(url_for("home.index", note=new_note.id))


@bp.route("/notepad/<int:notepad_id>/update", methods=["POST"])
@login_required
def notepad_update(notepad_id):
    title = (request.form.get("title") or "Untitled").strip()
    content = request.form.get("content") or ""
    notepad = update_notepad(current_user.id, notepad_id, title, content)
    if _is_ajax():
        if notepad:
            return jsonify({"ok": True})
        return jsonify({"ok": False}), 404
    return redirect(url_for("home.index", note=notepad_id))


@bp.route("/notepad/<int:notepad_id>/fetch", methods=["GET"])
@login_required
def notepad_fetch(notepad_id):
    notepad = get_notepad(current_user.id, notepad_id)
    if not notepad:
        return jsonify({"ok": False}), 404
    return jsonify(
        {"ok": True, "id": notepad.id, "title": notepad.title, "content": notepad.content}
    )


@bp.route("/notepad/<int:notepad_id>/panel")
@bp.route("/notepad/panel")
@login_required
def notepad_panel(notepad_id=None):
    """Render the note editor fragment for HTMX swaps.

    The home page loads only the active note shell initially; switching notes
    swaps this fragment into place without re-rendering the full dashboard.
    """
    notepads = list_notepads(current_user.id)
    notepad = None
    if notepad_id:
        notepad = get_notepad(current_user.id, notepad_id)

    if not notepad and notepads:
        notepad = notepads[0]

    if notepad:
        return render_template(
            "home/_notepad_panel.html",
            active_notepad=notepad,
            notepads=notepads,
            active_notepad_id=notepad.id,
        )
    return render_template("home/_notepad_empty.html")


@bp.route("/notepad/<int:notepad_id>/delete", methods=["POST"])
@login_required
def notepad_delete(notepad_id):
    delete_notepad(current_user.id, notepad_id)
    if request.headers.get("HX-Request"):
        fragment = notepad_panel()
        resp = make_response(fragment)

        # Determine new active note ID for the URL
        notepads = list_notepads(current_user.id)
        if notepads:
            new_url = url_for("home.index", note=notepads[0].id)
        else:
            new_url = url_for("home.index")

        resp.headers["HX-Push-Url"] = new_url
        return resp
    if _is_ajax():
        return jsonify({"ok": True})
    return redirect(url_for("home.index"))
