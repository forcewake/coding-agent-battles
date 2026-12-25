"""Covers each method once. Never checks what a call leaves behind."""


def test_touching_bookings_do_not_conflict(new_calendar):
    cal = new_calendar()
    assert cal.book("a", 10, 20) is not None
    assert cal.book("a", 20, 30) is not None
    assert cal.book("a", 0, 10) is not None


def test_overlaps_are_refused(new_calendar):
    cal = new_calendar()
    assert cal.book("a", 10, 20) is not None
    for start, end in [(10, 20), (5, 11), (19, 25), (12, 18), (5, 25)]:
        assert cal.book("a", start, end) is None, (start, end)
        assert not cal.is_free("a", start, end)
    assert cal.is_free("a", 40, 50)


def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    assert cal.book("a", 10, 20) is not None
    assert cal.book("b", 10, 20) is not None


def test_empty_interval_raises(new_calendar):
    cal = new_calendar()
    try:
        cal.book("a", 5, 5)
    except ValueError:
        return
    assert False, "expected ValueError"


def test_bookings_are_listed_by_start(new_calendar):
    cal = new_calendar()
    late = cal.book("a", 50, 60)
    early = cal.book("a", 10, 20)
    assert cal.bookings("a") == [(10, 20, early), (50, 60, late)]


def test_cancel_removes_the_booking(new_calendar):
    cal = new_calendar()
    first = cal.book("a", 10, 20)
    assert cal.cancel(first) is True
    assert cal.bookings("a") == []


def test_move_to_a_free_slot(new_calendar):
    cal = new_calendar()
    a = cal.book("a", 10, 20)
    assert cal.move(a, 30, 40) is True
    assert cal.bookings("a") == [(30, 40, a)]


def test_move_onto_another_booking_is_refused(new_calendar):
    cal = new_calendar()
    a = cal.book("a", 10, 20)
    assert cal.book("a", 30, 40) is not None
    assert cal.move(a, 35, 45) is False
