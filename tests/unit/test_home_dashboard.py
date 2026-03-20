"""Unit tests for the home dashboard ticket-assignment district helper."""

from flask_app.routes.home import build_ticket_assignment_district
from lib import rest_client


def test_build_ticket_assignment_district_packages_expected_cards():
    assert rest_client is not None

    district = build_ticket_assignment_district(
        on_track_count=5,
        warning_count=0,
        breached_count=0,
    )

    assert district["eyebrow"] == "Ticket assignment district"
    assert district["headline"] == "5 tickets on track"
    assert "0 at 90% of SLA" in district["summary"]
    assert district["total_count"] == 5
    assert district["review_label"] == "Review queue"
    assert district["review_endpoint"] == "service_desk.index"
    assert district["review_endpoint_args"] == {"status": "active"}

    cards = district["cards"]
    assert [card["label"] for card in cards] == [
        "Tickets on Track",
        "90% of SLA",
        "Over SLA",
    ]
    assert [card["count"] for card in cards] == [5, 0, 0]
    assert [card["variant"] for card in cards] == ["success", "warning", "critical"]
    assert cards[0]["endpoint_args"] == {"sla": "on_track", "status": "active"}


def test_build_ticket_assignment_district_uses_singular_ticket_copy():
    district = build_ticket_assignment_district(
        on_track_count=1,
        warning_count=2,
        breached_count=3,
    )

    assert district["headline"] == "1 ticket on track"
    assert district["total_count"] == 6
    assert "2 at 90% of SLA" in district["summary"]
