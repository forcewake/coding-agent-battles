"""Contract tests for the room booking calendar."""


def expect_value_error(operation):
    try:
        operation()
    except ValueError:
        return
    except Exception:
        raise AssertionError("expected ValueError")
    raise AssertionError("expected ValueError")


def test_cancel_and_free_state(new_calendar):
    cal = new_calendar()
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 100) is True

    booking_id = cal.book("atlas", 9, 10)
    assert booking_id is not None
    assert cal.is_free("atlas", 9, 10) is False
    assert cal.cancel(booking_id) is True
    assert cal.cancel(booking_id) is False
    assert cal.move(booking_id, 11, 12) is False
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 9, 10) is True


def test_boundaries_back_to_back_and_sorted_bookings(new_calendar):
    cal = new_calendar()

    later = cal.book("atlas", 20, 30)
    first = cal.book("atlas", 0, 10)
    middle = cal.book("atlas", 10, 20)

    assert later is not None
    assert first is not None
    assert middle is not None
    assert cal.book("atlas", 9, 11) is None
    assert cal.book("atlas", 30, 31) is not None

    rows = cal.bookings("atlas")
    assert [row[0] for row in rows] == sorted(row[0] for row in rows)
    assert len(rows) == 4
    assert all(row[2] in (later, first, middle) or row[2] is not None for row in rows)

    copy = cal.bookings("atlas")
    copy.append((999, 1000, "not-a-real-booking"))
    assert len(cal.bookings("atlas")) == 4


def test_half_open_overlap_queries(new_calendar):
    cal = new_calendar()
    existing = cal.book("north", 10, 20)
    assert existing is not None

    assert cal.is_free("north", 0, 10) is True
    assert cal.is_free("north", 20, 30) is True
    assert cal.is_free("north", 9, 10) is True
    assert cal.is_free("north", 20, 21) is True
    assert cal.is_free("north", 9, 11) is False
    assert cal.is_free("north", 19, 21) is False
    assert cal.is_free("north", 10, 20) is False
    assert cal.is_free("north", 11, 19) is False


def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    left = cal.book("left", 10, 20)
    right = cal.book("right", 10, 20)

    assert left is not None
    assert right is not None
    assert cal.is_free("left", 10, 20) is False
    assert cal.is_free("right", 10, 20) is False
    assert cal.is_free("other", 10, 20) is True
    assert cal.cancel(left) is True
    assert cal.is_free("left", 10, 20) is True
    assert cal.is_free("right", 10, 20) is False


def test_invalid_intervals_raise_before_any_change(new_calendar):
    cal = new_calendar()
    existing = cal.book("r", 5, 10)
    assert existing is not None
    before = cal.bookings("r")

    expect_value_error(lambda: cal.book("r", 5, 5))
    expect_value_error(lambda: cal.book("r", 11, 10))
    expect_value_error(lambda: cal.move(existing, 5, 5))
    expect_value_error(lambda: cal.move(existing, 12, 11))
    expect_value_error(lambda: cal.move("not-an-active-id", 7, 7))
    expect_value_error(lambda: cal.is_free("r", 5, 5))
    expect_value_error(lambda: cal.is_free("r", 12, 11))

    assert cal.bookings("r") == before
    assert cal.is_free("r", 5, 10) is False


def test_move_excludes_self_and_is_atomic(new_calendar):
    cal = new_calendar()
    first = cal.book("r", 10, 20)
    second = cal.book("r", 30, 40)
    assert first is not None
    assert second is not None

    assert cal.move(first, 20, 30) is True
    assert cal.move(first, 20, 30) is True
    assert cal.move(first, 35, 36) is False

    before = cal.bookings("r")
    assert cal.move(first, 29, 31) is False
    assert cal.bookings("r") == before

    assert cal.cancel(second) is True
    assert cal.move(first, 30, 40) is True
    assert cal.bookings("r") == [(30, 40, first)]


def test_move_to_conflict_and_cancelled_slots(new_calendar):
    cal = new_calendar()
    moving = cal.book("room", 10, 20)
    blocker = cal.book("room", 30, 40)
    assert moving is not None
    assert blocker is not None

    before = cal.bookings("room")
    assert cal.move(moving, 25, 35) is False
    assert cal.bookings("room") == before

    assert cal.cancel(blocker) is True
    assert cal.move(moving, 30, 50) is True
    assert cal.is_free("room", 20, 30) is True
    assert cal.is_free("room", 30, 50) is False


def test_cancelled_booking_can_be_replaced(new_calendar):
    cal = new_calendar()
    first = cal.book("room", 1, 5)
    assert first is not None
    assert cal.cancel(first) is True

    replacement = cal.book("room", 1, 5)
    assert replacement is not None
    assert replacement != first
    assert cal.cancel(first) is False
    assert cal.move(first, 6, 7) is False
    assert cal.cancel(replacement) is True


def test_ids_are_unique_and_hashable(new_calendar):
    cal = new_calendar()
    ids = []
    for start in range(5):
        booking_id = cal.book("r", start * 10, start * 10 + 1)
        assert booking_id is not None
        ids.append(booking_id)

    assert len(set(ids)) == len(ids)
    assert cal.cancel(ids[2]) is True

    replacement = cal.book("r", 20, 21)
    assert replacement is not None
    assert len(set(ids + [replacement])) == len(ids) + 1


def test_bookings_only_active_and_room_specific(new_calendar):
    cal = new_calendar()
    first = cal.book("a", 40, 50)
    second = cal.book("a", 5, 8)
    third = cal.book("b", 1, 3)

    assert first is not None
    assert second is not None
    assert third is not None
    assert cal.cancel(first) is True

    assert cal.bookings("a") == [(5, 8, second)]
    assert cal.bookings("b") == [(1, 3, third)]
    assert cal.bookings("missing") == []


def test_move_on_canceled_and_unknown_ids_is_false(new_calendar):
    cal = new_calendar()
    active = cal.book("r", 1, 2)
    canceled = cal.book("r", 3, 4)
    assert active is not None
    assert canceled is not None
    assert cal.cancel(canceled) is True

    before = cal.bookings("r")
    assert cal.move(canceled, 5, 6) is False
    assert cal.move("unknown", 5, 6) is False
    assert cal.bookings("r") == before
