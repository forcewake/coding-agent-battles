"""Behavioural tests for booking calendar implementations."""


def test_booking_ids_are_opaque_unique_and_never_reused(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 1, 3)
    second = cal.book("atlas", 3, 5)
    assert first is not None
    assert second is not None
    assert first != second
    assert len({first, second}) == 2
    assert cal.cancel(first) is True
    third = cal.book("atlas", 1, 3)
    assert third is not None
    assert third != first
    assert third != second
    assert len({first, second, third}) == 3


def test_half_open_boundaries_and_room_isolation(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 10, 20)
    assert first is not None
    assert cal.is_free("atlas", 20, 25) is True
    assert cal.is_free("atlas", 5, 10) is True
    assert cal.is_free("atlas", 19, 21) is False
    assert cal.is_free("borealis", 10, 20) is True
    before = cal.book("atlas", 5, 10)
    after = cal.book("atlas", 20, 25)
    other = cal.book("borealis", 10, 20)
    assert before is not None
    assert after is not None
    assert other is not None
    assert cal.book("atlas", 19, 21) is None


def test_cancel_only_cancels_an_active_booking(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", 4, 8)
    assert booking is not None
    assert cal.cancel(booking) is True
    assert cal.cancel(booking) is False
    assert cal.cancel("unknown booking") is False
    assert cal.bookings("atlas") == []
    replacement = cal.book("atlas", 4, 8)
    assert replacement is not None
    assert replacement != booking


def test_move_can_reuse_its_own_interval_and_failed_move_is_atomic(new_calendar):
    cal = new_calendar()
    moving = cal.book("atlas", 10, 20)
    blocker = cal.book("atlas", 30, 40)
    assert moving is not None
    assert blocker is not None
    assert cal.move(moving, 12, 18) is True
    assert cal.move(moving, 18, 32) is False
    assert cal.bookings("atlas") == [(12, 18, moving), (30, 40, blocker)]
    assert cal.move(moving, 20, 30) is True
    assert cal.bookings("atlas") == [(20, 30, moving), (30, 40, blocker)]
    assert cal.move("unknown booking", 1, 2) is False


def test_bookings_are_sorted_and_return_a_fresh_list(new_calendar):
    cal = new_calendar()
    late = cal.book("atlas", 50, 60)
    early = cal.book("atlas", 10, 20)
    middle = cal.book("atlas", 30, 40)
    assert late is not None and early is not None and middle is not None
    expected = [(10, 20, early), (30, 40, middle), (50, 60, late)]
    first_read = cal.bookings("atlas")
    assert first_read == expected
    first_read.clear()
    assert cal.bookings("atlas") == expected
    assert cal.bookings("empty room") == []


def test_invalid_intervals_raise_without_changing_calendar(new_calendar):
    cal = new_calendar()
    active = cal.book("atlas", 10, 20)
    assert active is not None
    for start, end in [(5, 5), (9, 3)]:
        try:
            cal.book("atlas", start, end)
        except ValueError:
            pass
        else:
            assert False
        try:
            cal.move(active, start, end)
        except ValueError:
            pass
        else:
            assert False
        try:
            cal.is_free("atlas", start, end)
        except ValueError:
            pass
        else:
            assert False
    try:
        cal.move("unknown booking", 8, 8)
    except ValueError:
        pass
    else:
        assert False
    assert cal.bookings("atlas") == [(10, 20, active)]
    assert cal.is_free("atlas", 20, 21) is True
