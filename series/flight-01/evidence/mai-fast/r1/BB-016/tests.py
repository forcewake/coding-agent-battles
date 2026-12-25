"""Contract tests for the booking calendar."""


def test_half_open_overlap_and_rooms(new_calendar):
    cal = new_calendar()

    first = cal.book("atlas", 9, 10)
    assert first is not None
    assert cal.book("atlas", 10, 11) is not None

    assert cal.book("atlas", 9, 10) is None
    assert cal.book("atlas", 9, 11) is None
    assert cal.book("atlas", 9, 9 + 1) is None

    assert cal.book("atlas", 11, 12) is not None
    assert cal.book("galaxy", 9, 10) is not None


def test_back_to_back_and_partial_overlap(new_calendar):
    cal = new_calendar()

    assert cal.book("r", 10, 20) is not None
    assert cal.book("r", 20, 30) is not None
    assert cal.book("r", 30, 40) is not None
    assert cal.book("r", 19, 21) is None
    assert cal.book("r", 5, 10) is not None
    assert cal.book("r", 40, 41) is not None

    assert not cal.is_free("r", 19, 21)
    assert cal.is_free("r", 41, 42)


def test_cancel_and_rebooking(new_calendar):
    cal = new_calendar()

    booking_id = cal.book("room", 100, 200)
    assert booking_id is not None
    assert cal.cancel(booking_id) is True
    assert cal.cancel(booking_id) is False
    assert cal.cancel(object()) is False

    assert cal.is_free("room", 100, 200)
    assert cal.book("room", 100, 200) is not None
    assert cal.move(booking_id, 300, 400) is False


def test_move_active_booking(new_calendar):
    cal = new_calendar()

    moving = cal.book("room", 10, 20)
    neighbour = cal.book("room", 30, 40)
    assert moving is not None and neighbour is not None

    assert cal.move(moving, 10, 20) is True
    assert cal.move(moving, 20, 30) is True
    assert cal.move(moving, 29, 31) is False

    rows = cal.bookings("room")
    assert any(row[0] == 20 and row[1] == 30 and row[2] == moving for row in rows)
    assert any(row[0] == 30 and row[1] == 40 and row[2] == neighbour for row in rows)


def test_move_does_not_conflict_with_self(new_calendar):
    cal = new_calendar()

    first = cal.book("r", 1, 5)
    second = cal.book("r", 10, 15)
    assert first is not None and second is not None

    assert cal.move(first, 2, 4) is True
    assert cal.move(first, 2, 4) is True
    assert cal.move(second, 4, 10) is True


def test_move_unknown_and_cancelled(new_calendar):
    cal = new_calendar()

    booking_id = cal.book("r", 1, 2)
    assert booking_id is not None
    assert cal.cancel(booking_id) is True

    assert cal.move(booking_id, 3, 4) is False
    assert cal.move(object(), 3, 4) is False
    assert cal.book("r", 1, 2) is not None


def test_invalid_ranges_raise_before_other_rules(new_calendar):
    cal = new_calendar()

    active = cal.book("r", 10, 20)
    assert active is not None
    before = cal.bookings("r")

    for call in (
        lambda: cal.book("r", 20, 20),
        lambda: cal.book("r", 21, 20),
        lambda: cal.is_free("r", 20, 20),
        lambda: cal.is_free("r", 21, 20),
        lambda: cal.move(active, 20, 20),
        lambda: cal.move(object(), 21, 20),
    ):
        try:
            call()
        except ValueError:
            pass
        except Exception as exc:
            raise AssertionError("invalid range raised the wrong exception") from exc
        else:
            raise AssertionError("invalid range did not raise ValueError")

    assert cal.bookings("r") == before


def test_is_free_covers_empty_and_moved_intervals(new_calendar):
    cal = new_calendar()

    assert cal.is_free("r", -100, 100)

    booking_id = cal.book("r", 5, 15)
    assert booking_id is not None
    assert cal.is_free("r", 4, 5)
    assert not cal.is_free("r", 14, 16)
    assert cal.is_free("r", 15, 16)

    assert cal.move(booking_id, 20, 25) is True
    assert cal.is_free("r", 5, 15)
    assert not cal.is_free("r", 20, 25)


def test_bookings_sorted_active_only_and_returns_copy(new_calendar):
    cal = new_calendar()

    later = cal.book("r", 30, 35)
    earlier = cal.book("r", 5, 8)
    middle = cal.book("r", 12, 20)
    assert later is not None and earlier is not None and middle is not None

    cancelled = cal.book("r", 40, 45)
    assert cancelled is not None
    assert cal.cancel(cancelled) is True

    rows = cal.bookings("r")
    assert len(rows) == 3
    assert all(len(row) == 3 for row in rows)
    assert all(rows[i][0] <= rows[i + 1][0] for i in range(len(rows) - 1))

    row_ids = {row[2] for row in rows}
    assert row_ids == {later, earlier, middle}

    rows.clear()
    fresh = cal.bookings("r")
    assert len(fresh) == 3
    assert cancelled not in {row[2] for row in fresh}


def test_ids_are_unique_hashable_and_not_reused(new_calendar):
    cal = new_calendar()

    first = cal.book("r", 1, 2)
    second = cal.book("r", 3, 4)
    assert first is not None and second is not None
    assert first != second
    hash(first)
    hash(second)

    assert cal.cancel(first) is True
    third = cal.book("r", 1, 2)
    assert third is not None
    assert third != first
    assert third != second
    hash(third)


def test_move_overlap_atomic_and_room_specific(new_calendar):
    cal = new_calendar()

    one = cal.book("left", 0, 10)
    two = cal.book("left", 20, 30)
    right = cal.book("right", 0, 30)
    assert one is not None and two is not None and right is not None

    before_left = cal.bookings("left")
    before_right = cal.bookings("right")

    assert cal.move(one, 25, 35) is False
    assert cal.bookings("left") == before_left
    assert cal.bookings("right") == before_right

    assert cal.move(one, 10, 20) is True
    assert cal.move(right, 5, 25) is True
