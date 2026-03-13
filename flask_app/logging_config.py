"""Structured logging configuration for the Flask application.

Call ``configure_logging()`` once at application startup (in ``create_app``).
In development: human-readable output with colors to stdout.
In production: structured format written to stdout + a rotating file.
"""

from __future__ import annotations

import logging
import logging.handlers
import os
import sys
from pathlib import Path


def configure_logging(is_debug: bool = True) -> None:
    """Set up application-wide logging.

    Args:
        is_debug: When True, uses DEBUG level with a concise console format.
                  When False (production), uses INFO level and also writes to
                  a rotating file at ``logs/app.log``.
    """
    level = logging.DEBUG if is_debug else logging.INFO

    fmt_debug = "%(levelname)-8s %(name)s  %(message)s"
    fmt_prod = "%(asctime)s %(levelname)s %(name)s [%(filename)s:%(lineno)d] %(message)s"
    formatter = logging.Formatter(fmt_debug if is_debug else fmt_prod)

    root = logging.getLogger()
    root.setLevel(level)

    # Remove existing handlers to avoid duplicates on repeated calls.
    root.handlers.clear()

    # Always log to stdout.
    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setFormatter(formatter)
    root.addHandler(stdout_handler)

    if not is_debug:
        # Production: also write to a rotating file.
        log_dir = Path(os.environ.get("LOG_DIR", "logs"))
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            log_dir / "app.log",
            maxBytes=10 * 1024 * 1024,  # 10 MB
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setFormatter(logging.Formatter(fmt_prod))
        root.addHandler(file_handler)

    # Silence noisy third-party loggers in production.
    if not is_debug:
        logging.getLogger("werkzeug").setLevel(logging.WARNING)
        logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
