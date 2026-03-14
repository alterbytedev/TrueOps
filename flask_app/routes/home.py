from flask import Blueprint, render_template
from flask_login import login_required
from app_db import get_upcoming_events

bp = Blueprint("home", __name__)


@bp.route("/")
@login_required
def index():
    upcoming_events = get_upcoming_events(limit=10)
    return render_template("home.html", upcoming_events=upcoming_events)
