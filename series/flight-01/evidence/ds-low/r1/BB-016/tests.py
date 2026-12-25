"""Contract tests for the booking calendar."""


def run_check(check, new_calendar):
    try:
        check(new_calendar)
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected exception")


def raises_value_error(call):
    try:
        call()
    except ValueError:
        return True
    except Exception:
        return False
    return False


def check_booking_ids(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 0, 10)
    second = cal.book("atlas", 10, 20)
    third = cal.book("borealis", 0, 10)
    assert first is not None
    assert second is not None
    assert third is not None
    assert first != second
    assert first != third
    assert second != third
    assert cal.book("atlas", 0, 10) is None
    assert cal.cancel(first) is True
    replacement = cal.book("atlas", 0, 10)
    assert replacement is not None
    assert replacement != first
    assert replacement != second
    assert replacement != third


def check_book_adjacent(new_calendar):
    cal = new_calendar()
    middle = cal.book("atlas", 9, 10)
    after = cal.book("atlas", 10, 11)
    before = cal.book("atlas", 8, 9)
    assert middle is not None
    assert after is not None
    assert before is not None
    assert cal.bookings("atlas") == [
        (8, 9, before),
        (9, 10, middle),
        (10, 11, after),
    ]


def check_book_overlap_rejected(new_calendar):
    cal = new_calendar()
    held = cal.book("atlas", 10, 20)
    assert held is not None
    assert cal.book("atlas", 15, 25) is None
    assert cal.book("atlas", 5, 15) is None
    assert cal.book("atlas", 12, 18) is None
    assert cal.book("atlas", 9, 21) is None
    assert cal.book("atlas", 10, 20) is None
    assert cal.bookings("atlas") == [(10, 20, held)]
    assert cal.is_free("atlas", 10, 20) is False
    later = cal.book("atlas", 20, 25)
    assert later is not None
    assert later != held


def check_book_invalid_intervals(new_calendar):
    cal = new_calendar()
    assert raises_value_error(lambda: cal.book("atlas", 5, 5))
    assert raises_value_error(lambda: cal.book("atlas", 6, 3))
    assert cal.bookings("atlas") == []
    held = cal.book("atlas", 10, 20)
    assert held is not None
    assert raises_value_error(lambda: cal.book("atlas", 15, 15))
    assert raises_value_error(lambda: cal.book("atlas", 25, 21))
    assert raises_value_error(lambda: cal.book("atlas", 10, 10))
    assert cal.bookings("atlas") == [(10, 20, held)]
    assert cal.is_free("atlas", 20, 30) is True


def check_room_independence(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 0, 10)
    second = cal.book("borealis", 0, 10)
    third = cal.book("", 0, 10)
    assert first is not None
    assert second is not None
    assert third is not None
    assert first != second
    assert first != third
    assert second != third
    assert cal.is_free("atlas", 5, 6) is False
    assert cal.is_free("borealis", 5, 6) is False
    assert cal.is_free("", 5, 6) is False
    assert cal.cancel(second) is True
    assert cal.is_free("borealis", 5, 6) is True
    assert cal.book("atlas", 5, 6) is None
    assert cal.is_free("atlas", 5, 6) is False
    assert cal.bookings("atlas") == [(0, 10, first)]
    assert cal.bookings("borealis") == []
    assert cal.bookings("") == [(0, 10, third)]
    replacement = cal.book("borealis", 5, 6)
    assert replacement is not None
    assert replacement != second
    assert replacement != first
    assert replacement != third


def check_cancel_semantics(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 0, 10)
    second = cal.book("atlas", 20, 30)
    assert first is not None
    assert second is not None
    assert cal.cancel(first) is True
    assert cal.cancel(first) is False
    assert cal.cancel(object()) is False
    assert cal.bookings("atlas") == [(20, 30, second)]
    assert cal.is_free("atlas", 0, 10) is True
    assert cal.is_free("atlas", 5, 6) is True
    assert cal.cancel(second) is True
    assert cal.cancel(second) is False
    assert cal.bookings("atlas") == []
    empty = new_calendar()
    assert empty.cancel(object()) is False


def check_move_basic(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", 10, 20)
    assert booking is not None
    assert cal.move(booking, 10, 30) is True
    assert cal.bookings("atlas") == [(10, 30, booking)]
    assert cal.move(booking, 15, 20) is True
    assert cal.bookings("atlas") == [(15, 20, booking)]
    assert cal.move(booking, 15, 20) is True
    assert cal.bookings("atlas") == [(15, 20, booking)]
    assert cal.move(booking, 20, 25) is True
    assert cal.bookings("atlas") == [(20, 25, booking)]


def check_move_conflict_unchanged(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 0, 10)
    second = cal.book("atlas", 20, 30)
    assert first is not None
    assert second is not None
    assert cal.move(first, 25, 35) is False
    assert cal.move(first, 5, 25) is False
    assert cal.bookings("atlas") == [(0, 10, first), (20, 30, second)]
    assert cal.is_free("atlas", 10, 20) is True
    assert cal.move(first, 5, 20) is True
    assert cal.bookings("atlas") == [(5, 20, first), (20, 30, second)]


def check_move_inactive(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", 0, 10)
    assert booking is not None
    assert cal.cancel(booking) is True
    assert cal.move(booking, 1, 2) is False
    assert cal.move(object(), 5, 8) is False
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 10) is True
    other = cal.book("atlas", 0, 10)
    assert other is not None
    assert cal.move(booking, 20, 30) is False
    assert cal.bookings("atlas") == [(0, 10, other)]


def check_move_invalid_intervals(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 10, 20)
    second = cal.book("atlas", 30, 40)
    assert first is not None
    assert second is not None
    unchanged = [(10, 20, first), (30, 40, second)]
    assert raises_value_error(lambda: cal.move(first, 5, 5))
    assert cal.bookings("atlas") == unchanged
    assert raises_value_error(lambda: cal.move(first, 15, 10))
    assert cal.bookings("atlas") == unchanged
    assert raises_value_error(lambda: cal.move(first, 35, 35))
    assert cal.bookings("atlas") == unchanged
    assert raises_value_error(lambda: cal.move(second, 30, 30))
    assert cal.bookings("atlas") == unchanged
    unknown = object()
    assert raises_value_error(lambda: cal.move(unknown, 4, 4))
    assert raises_value_error(lambda: cal.move(unknown, 6, 2))
    assert cal.bookings("atlas") == unchanged


def check_is_free_behavior(new_calendar):
    cal = new_calendar()
    assert cal.is_free("atlas", 0, 10) is True
    booking = cal.book("atlas", 10, 20)
    assert booking is not None
    assert cal.is_free("atlas", 0, 9) is True
    assert cal.is_free("atlas", 0, 10) is True
    assert cal.is_free("atlas", 20, 30) is True
    assert cal.is_free("atlas", 10, 20) is False
    assert cal.is_free("atlas", 15, 16) is False
    assert cal.is_free("atlas", 5, 15) is False
    assert cal.is_free("atlas", 15, 25) is False
    assert cal.is_free("atlas", 8, 22) is False
    assert cal.is_free("borealis", 10, 20) is True
    assert cal.cancel(booking) is True
    assert cal.is_free("atlas", 10, 20) is True


def check_is_free_invalid_intervals(new_calendar):
    cal = new_calendar()
    assert raises_value_error(lambda: cal.is_free("atlas", 3, 3))
    assert raises_value_error(lambda: cal.is_free("atlas", 8, 2))
    booking = cal.book("atlas", 10, 20)
    assert booking is not None
    assert raises_value_error(lambda: cal.is_free("atlas", 15, 15))
    assert raises_value_error(lambda: cal.is_free("atlas", 25, 20))
    assert raises_value_error(lambda: cal.is_free("borealis", 7, 7))
    assert cal.bookings("atlas") == [(10, 20, booking)]


def check_bookings_list(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 20, 30)
    second = cal.book("atlas", 0, 5)
    third = cal.book("atlas", 10, 15)
    fourth = cal.book("borealis", 1, 2)
    fifth = cal.book("atlas", -10, -5)
    assert first is not None
    assert second is not None
    assert third is not None
    assert fourth is not None
    assert fifth is not None
    assert cal.cancel(third) is True
    expected = [(-10, -5, fifth), (0, 5, second), (20, 30, first)]
    assert cal.bookings("atlas") == expected
    assert cal.bookings("borealis") == [(1, 2, fourth)]
    assert cal.bookings("missing") == []
    snapshot = cal.bookings("atlas")
    snapshot.append((100, 200, first))
    snapshot.clear()
    assert cal.bookings("atlas") == expected


def check_move_updates_order(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 20, 30)
    second = cal.book("atlas", 0, 5)
    assert first is not None
    assert second is not None
    assert cal.move(second, 40, 50) is True
    assert cal.bookings("atlas") == [(20, 30, first), (40, 50, second)]
    assert cal.move(first, -10, -5) is True
    assert cal.bookings("atlas") == [(-10, -5, first), (40, 50, second)]


def check_move_room_independence(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 0, 10)
    second = cal.book("borealis", 0, 10)
    assert first is not None
    assert second is not None
    assert cal.move(first, 5, 15) is True
    assert cal.bookings("atlas") == [(5, 15, first)]
    assert cal.bookings("borealis") == [(0, 10, second)]
    assert cal.move(second, 5, 15) is True
    assert cal.bookings("borealis") == [(5, 15, second)]


def check_cancel_after_move(new_calendar):
    cal = new_calendar()
    booking = cal.book("atlas", 0, 10)
    assert booking is not None
    assert cal.move(booking, 20, 30) is True
    assert cal.cancel(booking) is True
    assert cal.is_free("atlas", 0, 10) is True
    assert cal.is_free("atlas", 20, 30) is True
    assert cal.move(booking, 40, 50) is False
    other = cal.book("atlas", 20, 30)
    assert other is not None
    assert other != booking
    assert cal.bookings("atlas") == [(20, 30, other)]


def test_booking_ids(new_calendar):
    run_check(check_booking_ids, new_calendar)


def test_book_adjacent(new_calendar):
    run_check(check_book_adjacent, new_calendar)


def test_book_overlap_rejected(new_calendar):
    run_check(check_book_overlap_rejected, new_calendar)


def test_book_invalid_intervals(new_calendar):
    run_check(check_book_invalid_intervals, new_calendar)


def test_room_independence(new_calendar):
    run_check(check_room_independence, new_calendar)


def test_cancel_semantics(new_calendar):
    run_check(check_cancel_semantics, new_calendar)


def test_move_basic(new_calendar):
    run_check(check_move_basic, new_calendar)


def test_move_conflict_unchanged(new_calendar):
    run_check(check_move_conflict_unchanged, new_calendar)


def test_move_inactive(new_calendar):
    run_check(check_move_inactive, new_calendar)


def test_move_invalid_intervals(new_calendar):
    run_check(check_move_invalid_intervals, new_calendar)


def test_is_free_behavior(new_calendar):
    run_check(check_is_free_behavior, new_calendar)


def test_is_free_invalid_intervals(new_calendar):
    run_check(check_is_free_invalid_intervals, new_calendar)


def test_bookings_list(new_calendar):
    run_check(check_bookings_list, new_calendar)


def test_move_updates_order(new_calendar):
    run_check(check_move_updates_order, new_calendar)


def test_move_room_independence(new_calendar):
    run_check(check_move_room_independence, new_calendar)


def test_cancel_after_move(new_calendar):
    run_check(check_cancel_after_move, new_calendar)
