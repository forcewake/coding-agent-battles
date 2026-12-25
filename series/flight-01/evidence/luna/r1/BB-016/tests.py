def test_half_open_boundaries_and_room_isolation(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 10, 20)
    other_room = cal.book("birch", 10, 20)
    adjacent = cal.book("atlas", 20, 25)
    assert first is not None and other_room is not None and adjacent is not None
    assert cal.book("atlas", 19, 21) is None
    assert cal.is_free("atlas", 20, 25) is False
    assert cal.is_free("atlas", 25, 30) is True
    assert cal.is_free("birch", 10, 20) is False


def test_cancel_only_active_booking(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", 1, 5)
    assert booking is not None
    assert cal.cancel(booking) is True
    assert cal.cancel(booking) is False
    assert cal.cancel("missing") is False
    assert cal.is_free("atlas", 1, 5) is True
    replacement = cal.book("atlas", 1, 5)
    assert replacement is not None and replacement != booking


def test_move_can_overlap_its_old_interval_and_keeps_room(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", 10, 20)
    other_room = cal.book("birch", 30, 40)
    assert booking is not None and other_room is not None
    assert cal.move(booking, 15, 25) is True
    assert cal.bookings("atlas") == [(15, 25, booking)]
    assert cal.bookings("birch") == [(30, 40, other_room)]


def test_failed_move_changes_nothing(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 0, 10)
    second = cal.book("atlas", 20, 30)
    assert first is not None and second is not None
    before = cal.bookings("atlas")
    assert cal.move(first, 25, 35) is False
    assert cal.bookings("atlas") == before
    assert cal.move("missing", 1, 2) is False


def test_bookings_are_sorted_and_return_fresh_lists(new_calendar):
    cal = new_calendar()
    later = cal.book("atlas", 30, 40)
    earlier = cal.book("atlas", 10, 20)
    assert later is not None and earlier is not None
    rows = cal.bookings("atlas")
    assert rows == [(10, 20, earlier), (30, 40, later)]
    rows.clear()
    assert cal.bookings("atlas") == [(10, 20, earlier), (30, 40, later)]


def test_ids_are_unique_and_not_reused_after_cancel(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 0, 1)
    second = cal.book("atlas", 1, 2)
    assert first is not None and second is not None and first != second
    assert cal.cancel(first) is True
    third = cal.book("atlas", 0, 1)
    assert third is not None and third != first and third != second


def test_invalid_intervals_raise_value_error_without_changing_calendar(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", 0, 10)
    assert booking is not None
    before = cal.bookings("atlas")
    for operation in (
        lambda: cal.book("atlas", 5, 5),
        lambda: cal.book("atlas", 7, 6),
        lambda: cal.move(booking, 3, 3),
        lambda: cal.move("missing", 4, 4),
        lambda: cal.is_free("atlas", 2, 2),
    ):
        raised = False
        try:
            operation()
        except ValueError:
            raised = True
        assert raised
        assert cal.bookings("atlas") == before
