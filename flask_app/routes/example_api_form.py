"""Example API Form blueprint — submits data to external API (JSONPlaceholder)."""

import json

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required

from lib.rest_client import post_to_jsonplaceholder

bp = Blueprint("example_api_form", __name__)


@bp.route("/example-api-form", methods=["GET", "POST"])
@login_required
def example_api_form():
    if request.method == "POST":
        title = (request.form.get("title") or "").strip()
        body = (request.form.get("body") or "").strip()
        try:
            user_id = int(request.form.get("userId") or "1")
        except ValueError:
            user_id = 1

        if not title:
            flash("Title is required.")
            return redirect(url_for("example_api_form.example_api_form"))
        if not body:
            flash("Body is required.")
            return redirect(url_for("example_api_form.example_api_form"))

        response_json, error = post_to_jsonplaceholder(title, body, user_id)
        if error:
            flash(f"API request failed: {error}")
            return redirect(url_for("example_api_form.example_api_form"))

        api_response_str = json.dumps(response_json, indent=2) if response_json else ""
        return render_template(
            "example_api_form.html",
            api_response=api_response_str,
            form_title=title,
            form_body=body,
            form_user_id=user_id,
        )

    return render_template("example_api_form.html")
