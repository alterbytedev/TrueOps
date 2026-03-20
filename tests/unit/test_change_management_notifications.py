"""Unit tests for change-management notification lifecycles."""

from __future__ import annotations

from types import SimpleNamespace

import app_db.change_management as cm
import app_db.notifications as notif


def _build_change_request(status: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=7,
        status=status,
        approved_by_1=None,
        approved_by_2=None,
        created_by=42,
        title="Change title",
        display_id="CR-007",
        rejection_reason="old reason",
        rejected_by=99,
        rejected_at=object(),
        completion_notes=None,
    )


def test_approve1_clears_stage1_notifications_and_notifies_stage2(monkeypatch):
    cr = _build_change_request("open")
    read_calls: list[dict[str, object]] = []
    batch_calls: list[dict[str, object]] = []
    single_calls: list[dict[str, object]] = []

    monkeypatch.setattr(cm, "get_change_request_by_id", lambda request_id: cr)
    monkeypatch.setattr(cm, "log_change_request_activity", lambda **kwargs: None)
    monkeypatch.setattr(cm.db.session, "commit", lambda: None)
    monkeypatch.setattr(
        notif,
        "get_approver_user_ids",
        lambda stage: {11, 12} if stage == 1 else {21, 22},
    )
    monkeypatch.setattr(
        notif,
        "mark_notifications_as_read_for_source",
        lambda **kwargs: read_calls.append(kwargs),
    )
    monkeypatch.setattr(
        notif,
        "create_notifications_for_users",
        lambda *args, **kwargs: batch_calls.append({"args": args, "kwargs": kwargs}),
    )
    monkeypatch.setattr(
        notif,
        "create_notification",
        lambda *args, **kwargs: single_calls.append({"args": args, "kwargs": kwargs}),
    )

    result = cm.approve1(7, 11)

    assert result is cr
    assert cr.status == "approved_first_approval"
    assert cr.approved_by_1 == 11
    assert read_calls == [
        {
            "user_ids": {11, 12},
            "notification_type": "approval_request_stage1",
            "source_type": "change_request",
            "source_id": 7,
        }
    ]
    assert batch_calls == [
        {
            "args": ({21, 22},),
            "kwargs": {
                "notification_type": "approval_request_stage2",
                "title": "Change request approved (Stage 1): CR-007",
                "body": "Change title",
                "link_url": "/change-management/7",
                "source_type": "change_request",
                "source_id": 7,
                "exclude_user_id": 11,
            },
        }
    ]
    assert single_calls == [
        {
            "args": (42,),
            "kwargs": {
                "notification_type": "status_change_request",
                "title": "Change request approved (Stage 1): CR-007",
                "body": "Change title",
                "link_url": "/change-management/7",
                "source_type": "change_request",
                "source_id": 7,
            },
        }
    ]


def test_approve2_clears_stage2_notifications_and_notifies_creator(monkeypatch):
    cr = _build_change_request("approved_first_approval")
    read_calls: list[dict[str, object]] = []
    single_calls: list[dict[str, object]] = []

    monkeypatch.setattr(cm, "get_change_request_by_id", lambda request_id: cr)
    monkeypatch.setattr(cm, "log_change_request_activity", lambda **kwargs: None)
    monkeypatch.setattr(cm.db.session, "commit", lambda: None)
    monkeypatch.setattr(
        notif,
        "get_approver_user_ids",
        lambda stage: {21, 22} if stage == 2 else {11, 12},
    )
    monkeypatch.setattr(
        notif,
        "mark_notifications_as_read_for_source",
        lambda **kwargs: read_calls.append(kwargs),
    )
    monkeypatch.setattr(
        notif,
        "create_notification",
        lambda *args, **kwargs: single_calls.append({"args": args, "kwargs": kwargs}),
    )

    result = cm.approve2(7, 21)

    assert result is cr
    assert cr.status == "approved_second_approval"
    assert cr.approved_by_2 == 21
    assert read_calls == [
        {
            "user_ids": {21, 22},
            "notification_type": "approval_request_stage2",
            "source_type": "change_request",
            "source_id": 7,
        }
    ]
    assert single_calls == [
        {
            "args": (42,),
            "kwargs": {
                "notification_type": "status_change_request",
                "title": "Change request fully approved: CR-007",
                "body": "Change title",
                "link_url": "/change-management/7",
                "source_type": "change_request",
                "source_id": 7,
            },
        }
    ]
