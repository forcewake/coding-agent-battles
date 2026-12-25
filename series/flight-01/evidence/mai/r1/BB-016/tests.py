"""Contract tests for the room booking calendar."""


def invoke(action, *args):
    try:
        return action(*args)
    except Exception:
        assert False, "operation raised an unexpected exception"


def expect_value_error(action, *args):
    try:
        action(*args)
    except ValueError:
        return
    except Exception:
        assert False, "invalid interval raised the wrong exception"
    assert False, "invalid interval did not raise ValueError"


def test_book_and_touching_intervals(new_calendar):
    cal = new_calendar()
    first = invoke(cal.book, "atlas", 10, 20)
    assert first is not None
    assert invoke(cal.book, "atlas", 0, 10) is not None
    assert invoke(cal.book, "atlas", 20, 30) is not None
    assert invoke(cal.is_free, "atlas", 0, 30) is False
    assert invoke(cal.is_free, "atlas", 30, 40) is True


def test_every_overlap_shape_is_rejected_without_partial_booking(new_calendar):
    cal = new_calendar()
    original = invoke(cal.book, "atlas", 10, 20)
    for start, end in ((10, 20), (5, 11), (19, 25), (12, 18), (0, 30), (10, 21)):
        assert invoke(cal.book, "atlas", start, end) is None
    assert invoke(cal.bookings, "atlas") == [(10, 20, original)]


def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    atlas = invoke(cal.book, "atlas", 10, 20)
    beta = invoke(cal.book, "beta", 10, 20)
    assert atlas is not None and beta is not None
    assert atlas != beta
    assert invoke(cal.is_free, "atlas", 11, 12) is False
    assert invoke(cal.is_free, "beta", 11, 12) is False
    assert invoke(cal.is_free, "gamma", 11, 12) is True
    assert invoke(cal.cancel, atlas) is True
    assert invoke(cal.is_free, "atlas", 11, 12) is True
    assert invoke(cal.is_free, "beta", 11, 12) is False


def test_cancellation_and_lifelong_id_uniqueness(new_calendar):
    cal = new_calendar()
    booking_id = invoke(cal.book, "atlas", 1, 4)
    assert invoke(cal.cancel, booking_id) is True
    assert invoke(cal.cancel, booking_id) is False
    assert invoke(cal.bookings, "atlas") == []
    replacement = invoke(cal.book, "atlas", 1, 4)
    assert replacement is not None
    assert replacement != booking_id
    other = invoke(cal.book, "beta", 1, 4)
    assert other is not None
    assert other != replacement and other != booking_id


def test_bookings_are_sorted_and_returned_as_a_new_list(new_calendar):
    cal = new_calendar()
    later = invoke(cal.book, "atlas", 30, 40)
    early = invoke(cal.book, "atlas", 0, 5)
    middle = invoke(cal.book, "atlas", 10, 20)
    invoke(cal.cancel, early)
    assert invoke(cal.bookings, "atlas") == [(10, 20, middle), (30, 40, later)]

    snapshot = invoke(cal.bookings, "atlas")
    invoke(snapshot.clear)
    assert invoke(cal.bookings, "atlas") == [(10, 20, middle), (30, 40, later)]
    assert invoke(cal.bookings, "missing") == []


def test_move_is_accepted_without_self_conflict(new_calendar):
    cal = new_calendar()
    booking_id = invoke(cal.book, "atlas", 10, 20)
    assert invoke(cal.move, booking_id, 10, 20) is True
    assert invoke(cal.move, booking_id, 20, 30) is True
    assert invoke(cal.bookings, "atlas") == [(20, 30, booking_id)]
    assert invoke(cal.is_free, "atlas", 10, 20) is True
    old_slot = invoke(cal.book, "atlas", 10, 20)
    assert old_slot is not None and old_slot != booking_id


def test_conflicting_move_is_atomic(new_calendar):
    cal = new_calendar()
    movable = invoke(cal.book, "atlas", 0, 10)
    blocker = invoke(cal.book, "atlas", 20, 30)
    assert invoke(cal.move, movable, 15, 25) is False
    assert invoke(cal.bookings, "atlas") == [(0, 10, movable), (20, 30, blocker)]
    assert invoke(cal.is_free, "atlas", 10, 20) is True
    assert invoke(cal.move, movable, 10, 20) is True
    assert invoke(cal.bookings, "atlas") == [(10, 20, movable), (20, 30, blocker)]


def test_move_and_cancel_reject_inactive_bookings(new_calendar):
    cal = new_calendar()
    booking_id = invoke(cal.book, "atlas", 4, 8)
    assert invoke(cal.cancel, booking_id) is True
    assert invoke(cal.move, booking_id, 20, 30) is False
    assert invoke(cal.cancel, booking_id) is False
    assert invoke(cal.bookings, "atlas") == []


def test_invalid_book_and_free_calls_validate_before_conflicts(new_calendar):
    cal = new_calendar()
    booking_id = invoke(cal.book, "atlas", 10, 20)
    before = invoke(cal.bookings, "atlas")
    expect_value_error(cal.book, "atlas", 15, 15)
    expect_value_error(cal.book, "atlas", 20, 10)
    expect_value_error(cal.is_free, "atlas", 15, 15)
    expect_value_error(cal.is_free, "atlas", 20, 10)
    assert invoke(cal.bookings, "atlas") == before == [(10, 20, booking_id)]


def test_invalid_move_validates_first_and_changes_nothing(new_calendar):
    cal = new_calendar()
    active = invoke(cal.book, "atlas", 1, 5)
    inactive = invoke(cal.book, "beta", 1, 5)
    assert invoke(cal.cancel, inactive) is True
    expect_value_error(cal.move, inactive, 3, 3)
    expect_value_error(cal.move, active, 8, 3)
    expect_value_error(cal.move, active, 2, 2)
    assert invoke(cal.bookings, "atlas") == [(1, 5, active)]
    assert invoke(cal.bookings, "beta") == []
