"""WSGI entry point for Gunicorn."""

from flask_app import create_app

app = create_app()
