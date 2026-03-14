"""CRUD helpers and startup table guards for personal todo lists and notepads."""

from __future__ import annotations

import logging
from typing import List, Optional

from sqlalchemy import text

from app_db.base import db
from app_db.models import UserNotepad, UserTodoItem

logger = logging.getLogger(__name__)


def get_todo_items(user_id: int) -> List[UserTodoItem]:
    """Get all todo items for a user, ordered by sort_order and creation date."""
    return (
        UserTodoItem.query.filter_by(user_id=user_id)
        .order_by(UserTodoItem.sort_order.asc(), UserTodoItem.created_at.desc())
        .all()
    )


def add_todo_item(user_id: int, text_content: str) -> UserTodoItem:
    """Add a new todo item for a user."""
    item = UserTodoItem(user_id=user_id, text=text_content)
    db.session.add(item)
    db.session.commit()
    return item


def toggle_todo_item(user_id: int, item_id: int) -> Optional[UserTodoItem]:
    """Toggle the completed status of a todo item."""
    item = UserTodoItem.query.filter_by(id=item_id, user_id=user_id).first()
    if item:
        item.completed = not item.completed
        db.session.commit()
    return item


def delete_todo_item(user_id: int, item_id: int) -> bool:
    """Delete a todo item."""
    item = UserTodoItem.query.filter_by(id=item_id, user_id=user_id).first()
    if item:
        db.session.delete(item)
        db.session.commit()
        return True
    return False


def list_notepads(user_id: int) -> List[UserNotepad]:
    """List all notepads for a user, ordered by most recently updated."""
    return (
        UserNotepad.query.filter_by(user_id=user_id)
        .order_by(UserNotepad.updated_at.desc())
        .all()
    )


def get_notepad(user_id: int, notepad_id: int) -> Optional[UserNotepad]:
    """Get a single notepad by ID."""
    return UserNotepad.query.filter_by(id=notepad_id, user_id=user_id).first()


def create_notepad(user_id: int, title: str = "New Note", content: str = "") -> UserNotepad:
    """Create a new notepad for a user."""
    notepad = UserNotepad(user_id=user_id, title=title, content=content)
    db.session.add(notepad)
    db.session.commit()
    return notepad


def update_notepad(
    user_id: int, notepad_id: int, title: str, content: str
) -> Optional[UserNotepad]:
    """Update an existing notepad's title and content."""
    notepad = UserNotepad.query.filter_by(id=notepad_id, user_id=user_id).first()
    if notepad:
        notepad.title = title
        notepad.content = content
        db.session.commit()
    return notepad


def delete_notepad(user_id: int, notepad_id: int) -> bool:
    """Delete a notepad."""
    notepad = UserNotepad.query.filter_by(id=notepad_id, user_id=user_id).first()
    if notepad:
        db.session.delete(notepad)
        db.session.commit()
        return True
    return False


def ensure_personal_notes_tables() -> None:
    """Ensure that the tables for personal notes exist on startup."""
    from app_db.engine import get_sql_engine

    engine = get_sql_engine()

    with engine.connect() as conn:
        # Table user_todo_items
        conn.execute(
            text(
                """
            CREATE TABLE IF NOT EXISTS user_todo_items (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
                text VARCHAR(500) NOT NULL,
                completed BOOLEAN NOT NULL DEFAULT FALSE,
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_user_todo_items_user_id ON user_todo_items (user_id)"
            )
        )

        # Table user_notepads
        conn.execute(
            text(
                """
            CREATE TABLE IF NOT EXISTS user_notepads (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
                title VARCHAR(200) NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_user_notepads_user_id ON user_notepads (user_id)"
            )
        )
        conn.commit()
    logger.info("Personal notes tables ensured.")
