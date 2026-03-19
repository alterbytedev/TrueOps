"""Flask application factory.

Creates and configures the Flask app instance, registers all blueprints,
initialises extensions, and runs one-time database migrations/startup checks.

Usage
-----
    from flask_app import create_app
    app = create_app()
"""

from __future__ import annotations

import logging
import os
import time
from datetime import timedelta
from pathlib import Path

from flask import Flask, flash, redirect, request, url_for
from flask_login import current_user
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFError, generate_csrf
from werkzeug.exceptions import RequestEntityTooLarge

from app_db import (
    backfill_organization_ids,
    build_database_uri,
    can_approve_change_stage1,
    can_approve_change_stage2,
    can_manage_docs,
    can_manage_shifts,
    can_mark_change_complete,
    can_see_example_features,
    can_view_admin,
    can_view_shifts,
    count_unread,
    db,
    enforce_organization_not_null,
    ensure_internal_org,
    ensure_notifications_table,
    ensure_organizations_table,
    ensure_user_contact_columns,
    ensure_user_role_column,
    get_role_display_name,
    is_admin,
    is_auditor,
    is_requestor,
    is_service_desk_staff,
    migrate_legacy_role_values,
)
from app_db.app_settings import ensure_app_settings_table
from app_db.change_management import (
    ensure_change_request_activity_table,
    ensure_change_request_attachments_table,
    ensure_change_request_comments_tables,
    ensure_change_request_completion_notes_column,
    ensure_change_request_pagination_index,
    ensure_change_request_rejection_columns,
    ensure_change_request_status_migration,
)
from app_db.personal_notes import ensure_personal_notes_tables
from app_db.service_desk import ensure_service_desk_tables
from app_db.shift_scheduler import _ensure_config_row, ensure_shift_scheduler_tables
from flask_app.extensions import csrf, limiter, login_manager
from flask_app.logging_config import configure_logging
from flask_app.routes.admin import bp as admin_bp
from flask_app.routes.auth import bp as auth_bp
from flask_app.routes.change_management import bp as change_management_bp
from flask_app.routes.docs import bp as docs_bp
from flask_app.routes.example_api_form import bp as example_api_form_bp
from flask_app.routes.example_crud import bp as example_crud_bp
from flask_app.routes.health import bp as health_bp
from flask_app.routes.home import bp as home_bp
from flask_app.routes.iframe_app_streamlit import bp as iframe_app_streamlit_bp
from flask_app.routes.notifications import bp as notifications_bp
from flask_app.routes.organizations import bp as organizations_bp
from flask_app.routes.service_desk import bp as service_desk_bp
from flask_app.routes.shift_scheduler import bp as shift_scheduler_bp
from lib.markdown_utils import markdown_to_safe_html

logger = logging.getLogger(__name__)


def create_app() -> Flask:
    """Create, configure, and return the Flask application.

    Reads configuration from environment variables. Call once at startup.
    """
    project_root = Path(__file__).resolve().parent.parent
    app = Flask(
        __name__,
        template_folder=str(project_root / "templates"),
        static_folder=str(project_root / "static"),
    )

    is_debug = os.environ.get("FLASK_DEBUG", "True").lower() == "true"

    # ── Logging ───────────────────────────────────────────────────────────────
    configure_logging(is_debug=is_debug)

    # ── Secret key ────────────────────────────────────────────────────────────
    secret_key = os.environ.get("SECRET_KEY")
    if not secret_key and not is_debug:
        raise RuntimeError(
            "Missing SECRET_KEY in production mode. "
            "Set SECRET_KEY environment variable."
        )
    app.config["SECRET_KEY"] = secret_key or "dev-only-change-this-secret-key"

    # ── Database ──────────────────────────────────────────────────────────────
    app.config["SQLALCHEMY_DATABASE_URI"] = build_database_uri()
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # ── Session security ─────────────────────────────────────────────────────
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    # Note: we may override per-request below to avoid login redirect loops
    # when the app is accessed over HTTP locally (e.g. prod mode without TLS).
    app.config["SESSION_COOKIE_SECURE"] = not is_debug  # HTTPS only in production
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)

    # Allow large request bodies for service-desk/change-mgmt file uploads (max 20MB per file)
    app.config["MAX_CONTENT_LENGTH"] = 21 * 1024 * 1024  # 21 MB

    # ── Extensions ────────────────────────────────────────────────────────────
    db.init_app(app)
    Migrate(app, db)
    csrf.init_app(app)
    limiter.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.init_app(app)

    # ── Context processors ────────────────────────────────────────────────────
    @app.context_processor
    def inject_csrf_token():
        return {"csrf_token": generate_csrf}

    @app.context_processor
    def inject_version():
        from lib.version import __version__
        return {"app_version": __version__}

    @app.context_processor
    def inject_allow_signup():
        from app_db.app_settings import get_allow_signup

        return {"allow_signup": get_allow_signup()}

    @app.context_processor
    def inject_permission_flags():
        """Inject permission booleans for templates. Avoids hardcoded role lists in Jinja."""
        role = getattr(current_user, "role", "viewer") if current_user.is_authenticated else "viewer"
        unread_count = count_unread(current_user.id) if current_user.is_authenticated else 0
        return {
            "current_user_can_manage_docs": can_manage_docs(role),
            "current_user_is_staff": is_service_desk_staff(role),
            "current_user_can_see_example_features": can_see_example_features(role),
            "current_user_is_admin": is_admin(role),
            "current_user_can_view_admin": can_view_admin(role),
            "current_user_is_auditor": is_auditor(role),
            "current_user_is_requestor": is_requestor(role),
            "current_user_can_approve_change_stage1": can_approve_change_stage1(role),
            "current_user_can_approve_change_stage2": can_approve_change_stage2(role),
            "current_user_can_mark_change_complete": can_mark_change_complete(role),
            "current_user_can_manage_shifts": can_manage_shifts(role),
            "current_user_can_view_shifts": can_view_shifts(role),
            "current_user_unread_notifications": unread_count,
        }

    # ── Security headers ─────────────────────────────────────────────────────
    @app.after_request
    def set_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        # SAMEORIGIN allows the Streamlit iframe on the same origin.
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        if not is_debug:
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        return response

    # ── Request timing logger ─────────────────────────────────────────────────
    @app.before_request
    def _start_timer():
        request._start_time = time.monotonic()  # type: ignore[attr-defined]
        # Dynamically adjust secure cookie attribute based on request scheme.
        # This prevents session cookies being dropped on HTTP (which otherwise
        # causes login redirect loops when running with prod-like settings).
        explicit_secure = os.environ.get("SESSION_COOKIE_SECURE")
        if explicit_secure is not None:
            explicit = explicit_secure.strip().lower() in ("1", "true", "yes", "on")
            app.config["SESSION_COOKIE_SECURE"] = explicit
            return

        forwarded_proto = request.headers.get("X-Forwarded-Proto", "").split(",")[0].strip().lower()
        req_secure = forwarded_proto == "https" if forwarded_proto else request.is_secure
        app.config["SESSION_COOKIE_SECURE"] = req_secure

    @app.after_request
    def _log_request(response):
        duration_ms = (time.monotonic() - getattr(request, "_start_time", time.monotonic())) * 1000
        logger.debug(
            "%s %s → %d  (%.1f ms)",
            request.method,
            request.path,
            response.status_code,
            duration_ms,
        )
        return response

    # ── Error handlers ────────────────────────────────────────────────────────
    @app.errorhandler(CSRFError)
    def handle_csrf_error(_):
        flash("Your session expired. Please try again.")
        return redirect(request.referrer or url_for("auth.login"))

    @app.errorhandler(400)
    def bad_request(exc):
        logger.warning(
            "Bad request (400): path=%s content_length=%s",
            request.path,
            getattr(request, "content_length", None),
        )
        flash("Invalid request. If you were uploading a file, try a smaller file or try again.")
        return redirect(request.referrer or url_for("home.index"))

    @app.errorhandler(RequestEntityTooLarge)
    def request_entity_too_large(exc):
        flash("File or request too large. Maximum upload size is 20 MB per file.")
        return redirect(request.referrer or url_for("home.index"))

    @app.errorhandler(404)
    def not_found(exc):
        from flask import render_template

        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(exc):
        from flask import render_template

        logger.exception("Internal server error: %s", exc)
        db.session.rollback()
        return render_template("errors/500.html"), 500

    @app.errorhandler(429)
    def rate_limit_exceeded(exc):
        flash("Too many requests. Please wait a moment and try again.")
        return redirect(request.referrer or url_for("auth.login"))

    # ── Blueprints ────────────────────────────────────────────────────────────
    app.register_blueprint(health_bp)
    app.register_blueprint(home_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(example_crud_bp)
    app.register_blueprint(example_api_form_bp)
    app.register_blueprint(docs_bp)
    app.register_blueprint(iframe_app_streamlit_bp)
    app.register_blueprint(change_management_bp)
    app.register_blueprint(service_desk_bp)
    app.register_blueprint(shift_scheduler_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(organizations_bp)

    # ── Jinja filters ─────────────────────────────────────────────────────────
    app.jinja_env.filters["markdown"] = markdown_to_safe_html
    app.jinja_env.filters["role_display_name"] = get_role_display_name

    # ── Database startup tasks ────────────────────────────────────────────────
    with app.app_context():
        db.create_all()
        ensure_user_role_column()
        ensure_user_contact_columns()
        migrate_legacy_role_values()
        ensure_app_settings_table()
        ensure_organizations_table()
        ensure_internal_org()
        backfill_organization_ids()
        enforce_organization_not_null()
        ensure_change_request_rejection_columns()
        ensure_change_request_status_migration()
        ensure_change_request_completion_notes_column()
        ensure_change_request_pagination_index()
        ensure_change_request_activity_table()
        ensure_change_request_attachments_table()
        ensure_change_request_comments_tables()
        ensure_service_desk_tables()
        ensure_personal_notes_tables()
        ensure_notifications_table()
        ensure_shift_scheduler_tables()
        _ensure_config_row()

    return app
