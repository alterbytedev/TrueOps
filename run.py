"""Application launcher for development and production modes.

Development (default):
    python3 run.py

Production (Gunicorn + Streamlit behind Nginx):
    python3 run.py --prod
"""

from __future__ import annotations

import logging
import os
import signal
import subprocess
import sys
import time

logger = logging.getLogger(__name__)


def _setup_launcher_logging() -> None:
    """Configure minimal logging for the launcher process itself."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        stream=sys.stdout,
    )


def get_config_ports() -> dict[str, int]:
    """Load server ports from environment variables with safe defaults."""
    return {
        "FLASK": int(os.environ.get("FLASK_PORT", "5001")),
        "STREAMLIT": int(os.environ.get("STREAMLIT_PORT", "8501")),
    }


def cleanup_ports() -> None:
    """Kill any processes currently using the configured ports (Linux/macOS)."""
    config = get_config_ports()
    for name, port in config.items():
        try:
            output = subprocess.check_output(["lsof", "-t", f"-i:{port}"]).decode().strip()
            if output:
                for pid in output.split("\n"):
                    if pid:
                        os.kill(int(pid), signal.SIGTERM)
                        logger.info("Freed port %d (killed PID %s) for %s", port, pid, name)
        except (subprocess.CalledProcessError, ValueError, OSError):
            pass


def run_app() -> None:
    """Start Flask and Streamlit as subprocesses."""
    _setup_launcher_logging()
    cleanup_ports()

    is_prod = "--prod" in sys.argv
    logger.info("Starting app in %s mode", "PRODUCTION" if is_prod else "DEVELOPMENT")

    config = get_config_ports()
    flask_port = config["FLASK"]
    streamlit_port = config["STREAMLIT"]

    # ── Streamlit subprocess ──────────────────────────────────────────────────
    streamlit_cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        "streamlit_app.py",
        "--server.port",
        str(streamlit_port),
        "--server.address",
        "127.0.0.1",
        "--server.headless",
        "true",
    ]
    if is_prod:
        streamlit_cmd.extend(["--server.baseUrlPath", "/streamlit/"])
        logger.info("Streamlit configured for /streamlit/ proxy path")

    streamlit_proc = subprocess.Popen(streamlit_cmd)

    # ── Flask / Gunicorn subprocess ───────────────────────────────────────────
    flask_env = os.environ.copy()
    flask_env["FLASK_DEBUG"] = "False" if is_prod else "True"
    flask_env["FLASK_PORT"] = str(flask_port)
    flask_env["STREAMLIT_PORT"] = str(streamlit_port)

    if is_prod:
        workers = os.environ.get("GUNICORN_WORKERS", "4")
        gunicorn_cmd = [
            sys.executable,
            "-m",
            "gunicorn",
            "wsgi:app",
            "-w",
            workers,
            "-b",
            f"127.0.0.1:{flask_port}",
            "--timeout",
            "300",
            "--access-logfile",
            "-",
            "--error-logfile",
            "-",
            "--capture-output",
        ]
        logger.info("Starting Gunicorn (workers=%s) on port %d", workers, flask_port)
        flask_proc = subprocess.Popen(gunicorn_cmd, env=flask_env)
    else:
        logger.info("Starting Flask dev server on port %d (debug=ON)", flask_port)
        flask_proc = subprocess.Popen([sys.executable, "flask_server.py"], env=flask_env)

    if is_prod:
        logger.info("Access via Nginx at: http://your-domain-or-ip")
        logger.warning("In --prod mode, the app expects Nginx to be running.")
    else:
        logger.info("App is running at: http://localhost:%d", flask_port)

    logger.info("Press Ctrl+C to stop both servers.")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Stopping servers...")
        streamlit_proc.terminate()
        flask_proc.terminate()
        logger.info("Done.")


if __name__ == "__main__":
    run_app()
