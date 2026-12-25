"""Black-box tests for the booking calendar contract in task.md."""


def raises_value_error(call):
    try:
        call()
    except ValueError:
        return True
    return False


def test_touching_bookings_do_not_conflict(new_calendar):
    cal = new_calendar()
    middle = cal.book("a", 10, 20)
    after = cal.book("a", 20, 30)
    before = cal.book("a", 0, 10)
    assert None not in (middle, after, before)
    assert cal.bookings("a") == [(0, 10, before), (10, 20, middle), (20, 30, after)]
    assert cal.is_free("a", 30, 40)
    assert not cal.is_free("a", 29, 31)


def test_every_kind_of_overlap_is_refused(new_calendar):
    cal = new_calendar()
    first = cal.book("a", 10, 20)
    assert first is not None
    for start, end in [(10, 20), (5, 11), (19, 25), (12, 18), (5, 25)]:
        assert not cal.is_free("a", start, end), (start, end)
        assert cal.book("a", start, end) is None, (start, end)
    assert cal.bookings("a") == [(10, 20, first)]


def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    a = cal.book("a", 10, 20)
    b = cal.book("b", 10, 20)
    assert a is not None and b is not None and a != b
    assert cal.bookings("a") == [(10, 20, a)]
    assert cal.bookings("b") == [(10, 20, b)]
    assert cal.bookings("c") == []
    assert cal.is_free("c", 10, 20)


def test_empty_and_reversed_intervals_raise_and_change_nothing(new_calendar):
    cal = new_calendar()
    keep = cal.book("a", 10, 20)
    for start, end in [(5, 5), (9, 3)]:
        assert raises_value_error(lambda: cal.book("a", start, end))
        assert raises_value_error(lambda: cal.is_free("a", start, end))
        assert raises_value_error(lambda: cal.move(keep, start, end))
    assert cal.bookings("a") == [(10, 20, keep)]


def test_bookings_are_listed_by_start(new_calendar):
    cal = new_calendar()
    late = cal.book("a", 50, 60)
    early = cal.book("a", 10, 20)
    mid = cal.book("a", 30, 40)
    assert cal.bookings("a") == [(10, 20, early), (30, 40, mid), (50, 60, late)]


def test_cancel_frees_the_slot_exactly_once(new_calendar):
    cal = new_calendar()
    first = cal.book("a", 10, 20)
    assert cal.cancel(first) is True
    assert cal.bookings("a") == []
    assert cal.is_free("a", 10, 20)
    assert cal.cancel(first) is False
    again = cal.book("a", 10, 20)
    assert again is not None
    assert cal.cancel(first) is False
    assert cal.bookings("a") == [(10, 20, again)]


def test_ids_are_never_reused(new_calendar):
    cal = new_calendar()
    a = cal.book("a", 0, 10)
    b = cal.book("a", 10, 20)
    assert cal.cancel(a) is True
    c = cal.book("a", 20, 30)
    assert len({a, b, c}) == 3
    assert cal.cancel(a) is False
    assert cal.bookings("a") == [(10, 20, b), (20, 30, c)]


def test_move_may_overlap_its_own_old_slot_and_frees_it(new_calendar):
    cal = new_calendar()
    a = cal.book("a", 10, 20)
    assert cal.move(a, 15, 25) is True
    assert cal.bookings("a") == [(15, 25, a)]
    assert cal.book("a", 20, 25) is None
    assert cal.book("a", 10, 15) is not None


def test_refused_move_changes_nothing(new_calendar):
    cal = new_calendar()
    a = cal.book("a", 10, 20)
    b = cal.book("a", 30, 40)
    assert cal.move(a, 35, 45) is False
    assert cal.bookings("a") == [(10, 20, a), (30, 40, b)]
    assert cal.book("a", 12, 18) is None
    assert cal.move(a, 20, 30) is True
    assert cal.bookings("a") == [(20, 30, a), (30, 40, b)]


def test_cancelled_booking_cannot_be_moved(new_calendar):
    cal = new_calendar()
    a = cal.book("a", 10, 20)
    assert cal.cancel(a) is True
    assert cal.move(a, 30, 40) is False
    assert cal.bookings("a") == []
