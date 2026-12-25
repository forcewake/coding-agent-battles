"""Contract tests for room booking calendars."""


def _call(function, *args):
    try:
        return function(*args)
    except Exception:
        assert False


def _expect_value_error(function, *args):
    try:
        function(*args)
    except ValueError:
        return
    except Exception:
        assert False
    assert False


def test_overlap_boundaries_and_containment(new_calendar):
    cal = new_calendar()
    booking_id = _call(cal.book, "atlas", 10, 20)
    assert booking_id is not None

    for start, end in ((0, 11), (19, 30), (9, 21), (10, 20), (12, 15)):
        assert not _call(cal.is_free, "atlas", start, end)
        assert _call(cal.book, "atlas", start, end) is None

    for start, end in ((0, 10), (20, 30), (-20, 10), (20, 21)):
        assert _call(cal.is_free, "atlas", start, end)

    assert _call(cal.bookings, "atlas") == [(10, 20, booking_id)]


def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    atlas_id = _call(cal.book, "atlas", 10, 20)
    borealis_id = _call(cal.book, "borealis", 10, 20)
    assert atlas_id is not None and borealis_id is not None

    assert not _call(cal.is_free, "atlas", 12, 13)
    assert not _call(cal.is_free, "borealis", 12, 13)
    assert _call(cal.is_free, "cassiopeia", 12, 13)
    assert _call(cal.cancel, atlas_id) is True
    assert _call(cal.is_free, "atlas", 12, 13)
    assert not _call(cal.is_free, "borealis", 12, 13)


def test_cancelled_and_unknown_bookings_are_inactive(new_calendar):
    cal = new_calendar()
    booking_id = _call(cal.book, "atlas", 5, 8)
    assert booking_id is not None
    assert _call(cal.cancel, booking_id) is True
    assert _call(cal.cancel, booking_id) is False
    assert _call(cal.move, booking_id, 20, 21) is False
    assert _call(cal.is_free, "atlas", 5, 8)
    assert _call(cal.bookings, "atlas") == []

    replacement = _call(cal.book, "atlas", 5, 8)
    assert replacement is not None
    assert replacement != booking_id
    assert _call(cal.cancel, replacement) is True
    assert _call(cal.cancel, replacement) is False


def test_cancel_updates_only_its_own_booking(new_calendar):
    cal = new_calendar()
    first = _call(cal.book, "atlas", 0, 10)
    second = _call(cal.book, "atlas", 10, 20)
    assert first is not None and second is not None and first != second
    assert _call(cal.cancel, first) is True
    assert _call(cal.bookings, "atlas") == [(10, 20, second)]
    assert not _call(cal.is_free, "atlas", 10, 11)
    assert _call(cal.is_free, "atlas", 0, 10)


def test_move_can_use_back_to_back_space_and_ignores_itself(new_calendar):
    cal = new_calendar()
    booking_id = _call(cal.book, "atlas", 10, 20)
    neighbour = _call(cal.book, "atlas", 20, 30)
    assert booking_id is not None and neighbour is not None

    assert _call(cal.move, booking_id, 0, 10) is True
    assert _call(cal.move, booking_id, 5, 20) is True
    assert _call(cal.move, booking_id, 5, 20) is True
    assert _call(cal.bookings, "atlas") == [
        (5, 20, booking_id),
        (20, 30, neighbour),
    ]


def test_failed_move_is_atomic(new_calendar):
    cal = new_calendar()
    booking_id = _call(cal.book, "atlas", 10, 20)
    blocker = _call(cal.book, "atlas", 30, 40)
    assert booking_id is not None and blocker is not None

    assert _call(cal.move, booking_id, 35, 45) is False
    assert _call(cal.bookings, "atlas") == [
        (10, 20, booking_id),
        (30, 40, blocker),
    ]
    assert not _call(cal.is_free, "atlas", 10, 20)
    assert not _call(cal.is_free, "atlas", 30, 40)
    assert _call(cal.is_free, "atlas", 20, 30)


def test_move_does_not_change_room_or_another_booking(new_calendar):
    cal = new_calendar()
    moved = _call(cal.book, "atlas", 1, 4)
    untouched = _call(cal.book, "borealis", 10, 20)
    assert moved is not None and untouched is not None

    assert _call(cal.move, moved, 10, 20) is True
    assert _call(cal.bookings, "atlas") == [(10, 20, moved)]
    assert _call(cal.bookings, "borealis") == [(10, 20, untouched)]
    assert _call(cal.book, "atlas", 20, 21) is not None


def test_bookings_are_sorted_and_returned_as_a_new_list(new_calendar):
    cal = new_calendar()
    latest = _call(cal.book, "atlas", 30, 40)
    earliest = _call(cal.book, "atlas", -10, 0)
    middle = _call(cal.book, "atlas", 10, 20)
    assert latest is not None and earliest is not None and middle is not None

    expected = [(-10, 0, earliest), (10, 20, middle), (30, 40, latest)]
    result = _call(cal.bookings, "atlas")
    assert result == expected
    result.clear()
    assert _call(cal.bookings, "atlas") == expected


def test_ids_are_hashable_unique_and_never_reused(new_calendar):
    cal = new_calendar()
    first = _call(cal.book, "atlas", 0, 1)
    second = _call(cal.book, "atlas", 1, 2)
    assert first is not None and second is not None
    assert len({first, second}) == 2
    assert _call(cal.cancel, first) is True
    third = _call(cal.book, "atlas", 2, 3)
    assert third is not None
    assert len({first, second, third}) == 3


def test_invalid_intervals_raise_before_other_work(new_calendar):
    cal = new_calendar()
    active = _call(cal.book, "atlas", 10, 20)
    inactive = _call(cal.book, "atlas", 30, 40)
    assert active is not None and inactive is not None
    assert _call(cal.cancel, inactive) is True

    for start, end in ((5, 5), (9, 4)):
        _expect_value_error(cal.book, "atlas", start, end)
        _expect_value_error(cal.is_free, "atlas", start, end)
        _expect_value_error(cal.move, active, start, end)
        _expect_value_error(cal.move, inactive, start, end)

    assert _call(cal.bookings, "atlas") == [(10, 20, active)]
    assert _call(cal.move, active, 20, 30) is True
