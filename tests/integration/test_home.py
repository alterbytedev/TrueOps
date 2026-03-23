"""Integration tests for the home dashboard."""

from types import SimpleNamespace

import flask_app.routes.home as home_routes


def test_notepad_panel_renders_fragment_for_htmx_request(logged_in_admin_client, monkeypatch):
    """The note editor should be swappable as an HTMX fragment."""
    fake_note = SimpleNamespace(id=7, title="Ops Notes", content="Ship it")

    monkeypatch.setattr(home_routes, "get_notepad", lambda user_id, note_id: fake_note)
    monkeypatch.setattr(
        home_routes,
        "list_notepads",
        lambda user_id: [SimpleNamespace(id=7, title="Ops Notes")],
    )

    resp = logged_in_admin_client.get("/notepad/7/panel", headers={"HX-Request": "true"})

    assert resp.status_code == 200
    assert b'id="notepad-panel"' in resp.data
    assert b"Ops Notes" in resp.data
    assert b"Ship it" in resp.data


def test_notepad_panel_returns_empty_state_when_no_notes_exist(logged_in_admin_client, monkeypatch):
    """Missing notes should render an empty panel when no notes exist."""
    monkeypatch.setattr(home_routes, "get_notepad", lambda user_id, note_id: None)
    monkeypatch.setattr(home_routes, "list_notepads", lambda user_id: [])

    resp = logged_in_admin_client.get("/notepad/999/panel", headers={"HX-Request": "true"})

    assert resp.status_code == 200
    assert b"Create first note" in resp.data
