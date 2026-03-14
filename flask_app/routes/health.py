"""Health check endpoint.

``GET /health`` returns a JSON response indicating the application and database
status. No authentication required — useful for systemd ``ExecStartPost``,
load balancer probes, and uptime monitors.

Example response (healthy):
    {"status": "healthy", "db": "connected", "version": "1.0.0"}

Example response (degraded):
    {"status": "degraded", "db": "error: ...", "version": "1.0.0"}
"""

from __future__ import annotations

import logging

from flask import Blueprint, jsonify

from app_db.base import db
from lib.version import __version__ as APP_VERSION

logger = logging.getLogger(__name__)

bp = Blueprint("health", __name__)


@bp.route("/health")
def health_check():
    """Return application health status as JSON.

    Checks database connectivity. Returns HTTP 200 when healthy, 503 when the
    database cannot be reached.
    """
    db_status = "connected"
    http_status = 200

    try:
        from sqlalchemy import text

        db.session.execute(text("SELECT 1"))
    except Exception as exc:
        logger.error("Health check: database error: %s", exc)
        db_status = f"error: {exc}"
        http_status = 503

    payload = {
        "status": "healthy" if http_status == 200 else "degraded",
        "db": db_status,
        "version": APP_VERSION,
    }
    return jsonify(payload), http_status
