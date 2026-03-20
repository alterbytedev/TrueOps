from datetime import date, time


class _DummyCol:
    def in_(self, _values):
        return None


class _DummyQuery:
    def __init__(self, rows):
        self._rows = rows

    def filter(self, *_args, **_kwargs):
        return self

    def all(self):
        return list(self._rows)


class _DummyTemplate:
    def __init__(self, id, name, start_time, end_time, min_people=1, max_people=None):
        self.id = id
        self.name = name
        self.start_time = start_time
        self.end_time = end_time
        self.min_people = min_people
        self.max_people = max_people


def test_auto_distribute_all_staff_allows_stacking(monkeypatch):
    """
    When fill_all_staff_each_day=True and there are more staff than slots/day,
    the distributor should assign multiple users into the same slot/day (no OFF for extras).
    """
    import app_db.shift_scheduler as sched

    created = []

    def fake_get_assignable_users():
        class _U:
            def __init__(self, id):
                self.id = id

        return [_U(1), _U(2)]

    def fake_delete_assignments_in_range(*, start_date, end_date):
        assert start_date <= end_date
        return 0

    def fake_create_assignment(
        *, user_id, assignment_date, created_by, shift_template_id=None, is_off=False
    ):
        created.append(
            {
                "user_id": user_id,
                "date": assignment_date,
                "created_by": created_by,
                "shift_template_id": shift_template_id,
                "is_off": is_off,
            }
        )
        return object()

    # Patch DB-facing helpers.
    monkeypatch.setattr(sched, "get_assignable_users", fake_get_assignable_users)
    monkeypatch.setattr(sched, "delete_assignments_in_range", fake_delete_assignments_in_range)
    monkeypatch.setattr(sched, "create_assignment", fake_create_assignment)

    # Patch ShiftTemplate query used for template validation.
    tmpl = _DummyTemplate(10, "Day", time(9, 0), time(17, 0))

    class _DummyShiftTemplateModel:
        id = _DummyCol()
        query = _DummyQuery([tmpl])

    monkeypatch.setattr(sched, "ShiftTemplate", _DummyShiftTemplateModel)

    res = sched.auto_distribute_for_period(
        user_ids=[1, 2],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 1),
        shift_template_ids=[10],
        created_by=99,
        off_days_per_week=0,
        fill_all_staff_each_day=True,
    )

    assert res["user_count"] == 2
    # Two shift assignments, same day+slot, different users.
    shifts = [c for c in created if not c["is_off"]]
    assert len(shifts) == 2
    assert {c["user_id"] for c in shifts} == {1, 2}
    assert {c["shift_template_id"] for c in shifts} == {10}
    assert {c["date"] for c in shifts} == {date(2026, 1, 1)}


def test_auto_distribute_enforces_two_off_days_per_week(monkeypatch):
    import app_db.shift_scheduler as sched

    created = []

    def fake_get_assignable_users():
        class _U:
            def __init__(self, id):
                self.id = id

        return [_U(1)]

    def fake_delete_assignments_in_range(*, start_date, end_date):
        assert start_date <= end_date
        return 0

    def fake_create_assignment(
        *, user_id, assignment_date, created_by, shift_template_id=None, is_off=False
    ):
        created.append(
            {
                "user_id": user_id,
                "date": assignment_date,
                "created_by": created_by,
                "shift_template_id": shift_template_id,
                "is_off": is_off,
            }
        )
        return object()

    monkeypatch.setattr(sched, "get_assignable_users", fake_get_assignable_users)
    monkeypatch.setattr(sched, "delete_assignments_in_range", fake_delete_assignments_in_range)
    monkeypatch.setattr(sched, "create_assignment", fake_create_assignment)

    tmpl = _DummyTemplate(10, "Day", time(9, 0), time(17, 0))

    class _DummyShiftTemplateModel:
        id = _DummyCol()
        query = _DummyQuery([tmpl])

    monkeypatch.setattr(sched, "ShiftTemplate", _DummyShiftTemplateModel)

    res = sched.auto_distribute_for_period(
        user_ids=[1],
        start_date=date(2026, 1, 5),  # Monday
        end_date=date(2026, 1, 11),  # Sunday
        shift_template_ids=[10],
        created_by=99,
        off_days_per_week=2,
        fill_all_staff_each_day=False,
    )

    assert res["user_count"] == 1
    # Exactly 7 assignments total (shift or OFF) for that user.
    assert len([c for c in created if c["user_id"] == 1]) == 7
    off = [c for c in created if c["is_off"]]
    assert len(off) == 2


def test_auto_distribute_forces_rest_after_three_consecutive_nights(monkeypatch):
    import app_db.shift_scheduler as sched

    created = []

    def fake_get_assignable_users():
        class _U:
            def __init__(self, id):
                self.id = id

        return [_U(1)]

    def fake_delete_assignments_in_range(*, start_date, end_date):
        assert start_date <= end_date
        return 0

    def fake_create_assignment(
        *, user_id, assignment_date, created_by, shift_template_id=None, is_off=False
    ):
        created.append(
            {
                "user_id": user_id,
                "date": assignment_date,
                "created_by": created_by,
                "shift_template_id": shift_template_id,
                "is_off": is_off,
            }
        )
        return object()

    monkeypatch.setattr(sched, "get_assignable_users", fake_get_assignable_users)
    monkeypatch.setattr(sched, "delete_assignments_in_range", fake_delete_assignments_in_range)
    monkeypatch.setattr(sched, "create_assignment", fake_create_assignment)

    # Night shift: starts at 21:00 (>= 20:00)
    tmpl = _DummyTemplate(20, "Night", time(21, 0), time(6, 0))

    class _DummyShiftTemplateModel:
        id = _DummyCol()
        query = _DummyQuery([tmpl])

    monkeypatch.setattr(sched, "ShiftTemplate", _DummyShiftTemplateModel)

    res = sched.auto_distribute_for_period(
        user_ids=[1],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 4),
        shift_template_ids=[20],
        created_by=99,
        off_days_per_week=0,
        fill_all_staff_each_day=False,
    )

    assert res["user_count"] == 1
    # Expect: 3 night shifts, then mandatory OFF on day 4.
    day4 = [c for c in created if c["date"] == date(2026, 1, 4)]
    assert len(day4) == 1
    assert day4[0]["is_off"] is True


def test_auto_distribute_stacks_evenly_across_slots(monkeypatch):
    import app_db.shift_scheduler as sched

    created = []

    def fake_get_assignable_users():
        class _U:
            def __init__(self, id):
                self.id = id

        return [_U(1), _U(2), _U(3)]

    def fake_delete_assignments_in_range(*, start_date, end_date):
        assert start_date <= end_date
        return 0

    def fake_create_assignment(
        *, user_id, assignment_date, created_by, shift_template_id=None, is_off=False
    ):
        created.append(
            {
                "user_id": user_id,
                "date": assignment_date,
                "created_by": created_by,
                "shift_template_id": shift_template_id,
                "is_off": is_off,
            }
        )
        return object()

    monkeypatch.setattr(sched, "get_assignable_users", fake_get_assignable_users)
    monkeypatch.setattr(sched, "delete_assignments_in_range", fake_delete_assignments_in_range)
    monkeypatch.setattr(sched, "create_assignment", fake_create_assignment)

    tmpl1 = _DummyTemplate(10, "Shift 1", time(9, 0), time(17, 0))
    tmpl2 = _DummyTemplate(11, "Shift 2", time(17, 0), time(1, 0))

    class _DummyShiftTemplateModel:
        id = _DummyCol()
        query = _DummyQuery([tmpl1, tmpl2])

    monkeypatch.setattr(sched, "ShiftTemplate", _DummyShiftTemplateModel)

    sched.auto_distribute_for_period(
        user_ids=[1, 2, 3],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 1),
        shift_template_ids=[10, 11],
        created_by=99,
        off_days_per_week=0,
        fill_all_staff_each_day=True,
    )

    shifts = [c for c in created if not c["is_off"]]
    assert len(shifts) == 3
    counts = {}
    for s in shifts:
        counts[s["shift_template_id"]] = counts.get(s["shift_template_id"], 0) + 1
    # Even stacking: difference between slot headcounts ≤ 1
    assert abs(counts.get(10, 0) - counts.get(11, 0)) <= 1


def test_auto_distribute_coverage_first_softens_for_forced_night_rest(monkeypatch):
    import app_db.shift_scheduler as sched

    created = []

    def fake_get_assignable_users():
        class _U:
            def __init__(self, id):
                self.id = id

        return [_U(1)]

    def fake_delete_assignments_in_range(*, start_date, end_date):
        assert start_date <= end_date
        return 0

    def fake_create_assignment(
        *, user_id, assignment_date, created_by, shift_template_id=None, is_off=False
    ):
        created.append(
            {
                "user_id": user_id,
                "date": assignment_date,
                "created_by": created_by,
                "shift_template_id": shift_template_id,
                "is_off": is_off,
            }
        )
        return object()

    monkeypatch.setattr(sched, "get_assignable_users", fake_get_assignable_users)
    monkeypatch.setattr(sched, "delete_assignments_in_range", fake_delete_assignments_in_range)
    monkeypatch.setattr(sched, "create_assignment", fake_create_assignment)

    tmpl = _DummyTemplate(20, "Night", time(21, 0), time(6, 0), min_people=1, max_people=1)

    class _DummyShiftTemplateModel:
        id = _DummyCol()
        query = _DummyQuery([tmpl])

    monkeypatch.setattr(sched, "ShiftTemplate", _DummyShiftTemplateModel)

    res = sched.auto_distribute_for_period(
        user_ids=[1],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 4),
        shift_template_ids=[20],
        created_by=99,
        off_days_per_week=0,
        fill_all_staff_each_day=False,
        coverage_first_soften=True,
    )

    day4 = [c for c in created if c["date"] == date(2026, 1, 4)]
    assert len(day4) == 1
    assert day4[0]["is_off"] is False
    assert res["warnings"]
    assert any(d.get("phase") == "fallback" for d in res["diagnostics"])


def test_auto_distribute_respects_template_max_people(monkeypatch):
    import app_db.shift_scheduler as sched

    created = []

    def fake_get_assignable_users():
        class _U:
            def __init__(self, id):
                self.id = id

        return [_U(1), _U(2), _U(3)]

    def fake_delete_assignments_in_range(*, start_date, end_date):
        assert start_date <= end_date
        return 0

    def fake_create_assignment(
        *, user_id, assignment_date, created_by, shift_template_id=None, is_off=False
    ):
        created.append(
            {
                "user_id": user_id,
                "date": assignment_date,
                "created_by": created_by,
                "shift_template_id": shift_template_id,
                "is_off": is_off,
            }
        )
        return object()

    monkeypatch.setattr(sched, "get_assignable_users", fake_get_assignable_users)
    monkeypatch.setattr(sched, "delete_assignments_in_range", fake_delete_assignments_in_range)
    monkeypatch.setattr(sched, "create_assignment", fake_create_assignment)

    tmpl = _DummyTemplate(10, "Day", time(9, 0), time(17, 0), min_people=1, max_people=1)

    class _DummyShiftTemplateModel:
        id = _DummyCol()
        query = _DummyQuery([tmpl])

    monkeypatch.setattr(sched, "ShiftTemplate", _DummyShiftTemplateModel)

    sched.auto_distribute_for_period(
        user_ids=[1, 2, 3],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 1),
        shift_template_ids=[10],
        created_by=99,
        off_days_per_week=0,
        fill_all_staff_each_day=True,
        coverage_first_soften=True,
    )

    shifts = [c for c in created if not c["is_off"]]
    off = [c for c in created if c["is_off"]]
    assert len(shifts) == 1
    assert len(off) == 2


def test_auto_distribute_partial_week_capacity_warning(monkeypatch):
    import app_db.shift_scheduler as sched

    created = []

    def fake_get_assignable_users():
        class _U:
            def __init__(self, id):
                self.id = id

        return [_U(1)]

    def fake_delete_assignments_in_range(*, start_date, end_date):
        assert start_date <= end_date
        return 0

    def fake_create_assignment(
        *, user_id, assignment_date, created_by, shift_template_id=None, is_off=False
    ):
        created.append(
            {
                "user_id": user_id,
                "date": assignment_date,
                "created_by": created_by,
                "shift_template_id": shift_template_id,
                "is_off": is_off,
            }
        )
        return object()

    monkeypatch.setattr(sched, "get_assignable_users", fake_get_assignable_users)
    monkeypatch.setattr(sched, "delete_assignments_in_range", fake_delete_assignments_in_range)
    monkeypatch.setattr(sched, "create_assignment", fake_create_assignment)

    tmpl = _DummyTemplate(10, "Day", time(9, 0), time(17, 0), min_people=1, max_people=1)

    class _DummyShiftTemplateModel:
        id = _DummyCol()
        query = _DummyQuery([tmpl])

    monkeypatch.setattr(sched, "ShiftTemplate", _DummyShiftTemplateModel)

    res = sched.auto_distribute_for_period(
        user_ids=[1],
        start_date=date(2026, 1, 5),
        end_date=date(2026, 1, 7),
        shift_template_ids=[10],
        created_by=99,
        off_days_per_week=2,
        fill_all_staff_each_day=False,
    )

    assert res["warnings"]
    assert any("cannot be fully covered" in w for w in res["warnings"])
    assert res["capacity_gaps"]
    assert res["capacity_gaps"][0]["shortage_slots"] > 0


def test_auto_distribute_min_people_unfilled_has_diagnostics(monkeypatch):
    import app_db.shift_scheduler as sched

    created = []

    def fake_get_assignable_users():
        class _U:
            def __init__(self, id):
                self.id = id

        return [_U(1)]

    def fake_delete_assignments_in_range(*, start_date, end_date):
        assert start_date <= end_date
        return 0

    def fake_create_assignment(
        *, user_id, assignment_date, created_by, shift_template_id=None, is_off=False
    ):
        created.append(
            {
                "user_id": user_id,
                "date": assignment_date,
                "created_by": created_by,
                "shift_template_id": shift_template_id,
                "is_off": is_off,
            }
        )
        return object()

    monkeypatch.setattr(sched, "get_assignable_users", fake_get_assignable_users)
    monkeypatch.setattr(sched, "delete_assignments_in_range", fake_delete_assignments_in_range)
    monkeypatch.setattr(sched, "create_assignment", fake_create_assignment)

    tmpl = _DummyTemplate(10, "Day", time(9, 0), time(17, 0), min_people=2, max_people=2)

    class _DummyShiftTemplateModel:
        id = _DummyCol()
        query = _DummyQuery([tmpl])

    monkeypatch.setattr(sched, "ShiftTemplate", _DummyShiftTemplateModel)

    res = sched.auto_distribute_for_period(
        user_ids=[1],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 1),
        shift_template_ids=[10],
        created_by=99,
        off_days_per_week=0,
        fill_all_staff_each_day=True,
    )

    assert res["errors"]
    assert res["diagnostics"]
    assert res["diagnostics"][0]["phase"] == "strict"
