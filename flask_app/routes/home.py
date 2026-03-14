from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app_db import (
    add_todo_item,
    count_my_change_requests,
    count_my_open_tickets,
    count_open_tickets_assigned_to,
    count_pending_approvals_for,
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


@bp.route("/")
@login_required
def index():
    upcoming_events = get_upcoming_events(limit=10)

    # Dashboard stats for the current user
    my_open_tickets = count_open_tickets_assigned_to(current_user.id)
    pending_approvals_count, pending_approvals_link_status = count_pending_approvals_for(
        current_user
    )
    my_change_requests_count = count_my_change_requests(current_user.id)
    unassigned_open_tickets = count_unassigned_open_tickets()

    # For requestors (who might not be staff)
    my_requested_tickets = count_my_open_tickets(current_user.id)

    # Personal Notes & Todos
    todo_items = get_todo_items(current_user.id)
    notepads = list_notepads(current_user.id)

    active_notepad_id = request.args.get("note", type=int)
    active_notepad = None
    if active_notepad_id:
        active_notepad = get_notepad(current_user.id, active_notepad_id)

    if not active_notepad and notepads:
        active_notepad = notepads[0]

    # If no notepads, create a default one for first-time use
    if not notepads:
        active_notepad = create_notepad(
            current_user.id,
            title="Scratchpad",
            content="Welcome to your personal notepad! You can create multiple notes here.",
        )
        notepads = [active_notepad]

    return render_template(
        "home.html",
        upcoming_events=upcoming_events,
        my_open_tickets=my_open_tickets,
        pending_approvals_count=pending_approvals_count,
        pending_approvals_link_status=pending_approvals_link_status,
        my_change_requests_count=my_change_requests_count,
        my_requested_tickets=my_requested_tickets,
        unassigned_open_tickets=unassigned_open_tickets,
        todo_items=todo_items,
        notepads=notepads,
        active_notepad=active_notepad,
    )


@bp.route("/todo/add", methods=["POST"])
@login_required
def todo_add():
    text_content = (request.form.get("text") or "").strip()
    if text_content:
        add_todo_item(current_user.id, text_content)
    return redirect(url_for("home.index"))


@bp.route("/todo/toggle/<int:item_id>", methods=["POST"])
@login_required
def todo_toggle(item_id):
    toggle_todo_item(current_user.id, item_id)
    return redirect(url_for("home.index"))


@bp.route("/todo/delete/<int:item_id>", methods=["POST"])
@login_required
def todo_delete(item_id):
    delete_todo_item(current_user.id, item_id)
    return redirect(url_for("home.index"))


@bp.route("/notepad/create", methods=["POST"])
@login_required
def notepad_create():
    title = (request.form.get("title") or "New Note").strip()
    new_note = create_notepad(current_user.id, title=title)
    return redirect(url_for("home.index", note=new_note.id))


@bp.route("/notepad/<int:notepad_id>/update", methods=["POST"])
@login_required
def notepad_update(notepad_id):
    title = (request.form.get("title") or "Untitled").strip()
    content = request.form.get("content") or ""
    update_notepad(current_user.id, notepad_id, title, content)
    return redirect(url_for("home.index", note=notepad_id))


@bp.route("/notepad/<int:notepad_id>/delete", methods=["POST"])
@login_required
def notepad_delete(notepad_id):
    delete_notepad(current_user.id, notepad_id)
    return redirect(url_for("home.index"))
