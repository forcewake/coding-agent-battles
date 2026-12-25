def test_half_open_boundaries_and_room_isolation(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 10, 20)
    assert first is not None
    second = cal.book("atlas", 20, 25)
    assert second is not None
    other_room = cal.book("borealis", 10, 20)
    assert other_room is not None
    assert cal.is_free("atlas", 5, 10) is True
    assert cal.is_free("atlas", 25, 30) is True
    assert cal.is_free("atlas", 19, 21) is False
    assert cal.is_free("borealis", 19, 21) is False
    assert cal.is_free("cygnus", 10, 20) is True


def test_overlap_in_either_direction_and_containment(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", 10, 30)
    assert booking is not None
    assert cal.book("atlas", 9, 11) is None
    assert cal.book("atlas", 29, 31) is None
    assert cal.book("atlas", 12, 18) is None
    assert cal.book("atlas", 8, 32) is None
    assert cal.book("atlas", 30, 35) is not None
    assert cal.book("atlas", 5, 10) is not None


def test_cancel_only_active_booking_and_reuse_slot(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", 10, 20)
    assert booking is not None
    assert cal.cancel(booking) is True
    assert cal.cancel(booking) is False
    assert cal.cancel("missing") is False
    replacement = cal.book("atlas", 10, 20)
    assert replacement is not None
    assert replacement != booking
    assert cal.bookings("atlas") == [(10, 20, replacement)]


def test_move_succeeds_and_keeps_booking_identity(new_calendar):
    cal = new_calendar()
    left = cal.book("atlas", 0, 5)
    moving = cal.book("atlas", 10, 15)
    right = cal.book("atlas", 20, 25)
    assert left is not None and moving is not None and right is not None
    assert cal.move(moving, 5, 10) is True
    assert cal.bookings("atlas") == [(0, 5, left), (5, 10, moving), (20, 25, right)]
    assert cal.cancel(moving) is True
    assert cal.cancel(moving) is False


def test_failed_move_leaves_original_booking_and_other_room_untouched(new_calendar):
    cal = new_calendar()
    moving = cal.book("atlas", 0, 10)
    blocker = cal.book("atlas", 20, 30)
    separate = cal.book("borealis", 20, 30)
    assert moving is not None and blocker is not None and separate is not None
    assert cal.move(moving, 25, 35) is False
    assert cal.bookings("atlas") == [(0, 10, moving), (20, 30, blocker)]
    assert cal.bookings("borealis") == [(20, 30, separate)]
    assert cal.move("missing", 40, 50) is False


def test_move_may_keep_own_interval_and_touch_neighbor(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 10, 20)
    second = cal.book("atlas", 20, 30)
    assert first is not None and second is not None
    assert cal.move(first, 10, 20) is True
    assert cal.move(second, 30, 40) is True
    assert cal.bookings("atlas") == [(10, 20, first), (30, 40, second)]


def test_bookings_are_sorted_and_return_a_new_list(new_calendar):
    cal = new_calendar()
    late = cal.book("atlas", 30, 40)
    early = cal.book("atlas", 0, 10)
    middle = cal.book("atlas", 15, 20)
    assert late is not None and early is not None and middle is not None
    rows = cal.bookings("atlas")
    assert rows == [(0, 10, early), (15, 20, middle), (30, 40, late)]
    rows.clear()
    assert cal.bookings("atlas") == [(0, 10, early), (15, 20, middle), (30, 40, late)]


def test_invalid_intervals_raise_value_error_before_other_checks(new_calendar):
    cal = new_calendar()
    active = cal.book("atlas", 10, 20)
    assert active is not None

    def expect_value_error(call):
        try:
            call()
        except ValueError:
            return
        raise AssertionError("expected ValueError")

    expect_value_error(lambda: cal.book("atlas", 15, 15))
    expect_value_error(lambda: cal.book("atlas", 16, 15))
    expect_value_error(lambda: cal.move("missing", 8, 8))
    expect_value_error(lambda: cal.move(active, 15, 15))
    expect_value_error(lambda: cal.is_free("atlas", 10, 10))
    assert cal.bookings("atlas") == [(10, 20, active)]
    assert cal.is_free("atlas", 20, 21) is True
