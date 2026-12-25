"""Contract tests for the room booking calendar."""


def raises_value_error(function, *arguments):
    try:
        function(*arguments)
    except ValueError:
        return True
    except Exception:
        return False
    return False


def run_guarded(scenario, new_calendar):
    try:
        scenario(new_calendar)
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected exception")


def check_basic_booking_and_rooms(new_calendar):
    cal = new_calendar()
    assert cal.bookings("north") == []
    assert cal.bookings("") == []

    first = cal.book("north", 20, 30)
    second = cal.book("north", 5, 10)
    third = cal.book("north", 10, 20)
    empty_room = cal.book("", -5, 0)
    south = cal.book("south", 5, 10)

    assert first is not None
    assert second is not None
    assert third is not None
    assert empty_room is not None
    assert south is not None

    assert len({first, second, third, empty_room, south}) == 5
    assert cal.bookings("north") == [
        (5, 10, second),
        (10, 20, third),
        (20, 30, first),
    ]
    assert cal.bookings("") == [(-5, 0, empty_room)]
    assert cal.bookings("south") == [(5, 10, south)]
    assert cal.bookings("unknown") == []


def check_boundaries_and_overlap(new_calendar):
    cal = new_calendar()
    first = cal.book("r", 10, 20)
    assert first is not None

    assert cal.is_free("r", 0, 10) is True
    assert cal.is_free("r", 9, 10) is True
    assert cal.is_free("r", 20, 21) is True
    assert cal.is_free("r", 20, 30) is True

    assert cal.is_free("r", 10, 20) is False
    assert cal.is_free("r", 12, 18) is False
    assert cal.is_free("r", 5, 15) is False
    assert cal.is_free("r", 15, 25) is False
    assert cal.is_free("r", 0, 30) is False
    assert cal.is_free("r", 19, 20) is False
    assert cal.is_free("other", 10, 20) is True

    assert cal.book("r", 10, 20) is None
    assert cal.book("r", 12, 18) is None
    assert cal.book("r", 5, 15) is None
    assert cal.book("r", 15, 25) is None
    assert cal.book("r", 0, 30) is None
    assert cal.book("r", 19, 20) is None

    before = cal.book("r", 9, 10)
    after = cal.book("r", 20, 21)
    assert before is not None
    assert after is not None
    assert before != first
    assert after != first
    assert after != before
    assert cal.book("r", 10, 11) is None

    assert cal.bookings("r") == [
        (9, 10, before),
        (10, 20, first),
        (20, 21, after),
    ]


def check_failed_booking_and_cancel_rebook(new_calendar):
    cal = new_calendar()
    first = cal.book("r", 10, 20)
    assert first is not None

    assert cal.book("r", 15, 25) is None
    assert cal.bookings("r") == [(10, 20, first)]
    assert cal.is_free("r", 15, 25) is False

    assert cal.cancel(first) is True
    assert cal.cancel(first) is False
    assert cal.bookings("r") == []
    assert cal.is_free("r", 10, 20) is True

    replacement = cal.book("r", 10, 20)
    assert replacement is not None
    assert replacement != first
    assert cal.bookings("r") == [(10, 20, replacement)]


def check_cancel_specific_bookings(new_calendar):
    cal = new_calendar()
    first = cal.book("r", 0, 10)
    second = cal.book("r", 10, 20)
    third = cal.book("s", 0, 10)
    fourth = cal.book("", 5, 6)

    assert first is not None
    assert second is not None
    assert third is not None
    assert fourth is not None
    assert len({first, second, third, fourth}) == 4

    assert cal.cancel(second) is True
    assert cal.cancel(second) is False
    assert cal.bookings("r") == [(0, 10, first)]
    assert cal.bookings("s") == [(0, 10, third)]
    assert cal.is_free("r", 10, 20) is True
    assert cal.is_free("r", 0, 10) is False

    fifth = cal.book("r", 20, 30)
    assert fifth is not None
    assert len({first, second, third, fourth, fifth}) == 5

    assert cal.cancel(first) is True
    assert cal.bookings("r") == [(20, 30, fifth)]

    sixth = cal.book("r", 0, 10)
    assert sixth is not None
    assert len({first, second, third, fourth, fifth, sixth}) == 6

    assert cal.cancel(fourth) is True
    assert cal.bookings("") == []
    assert cal.cancel(third) is True
    assert cal.bookings("s") == []
    assert cal.bookings("r") == [(0, 10, sixth), (20, 30, fifth)]


def check_move_self_and_adjacent(new_calendar):
    cal = new_calendar()
    first = cal.book("r", 10, 20)
    second = cal.book("r", 40, 50)
    third = cal.book("r", 0, 5)

    assert first is not None
    assert second is not None
    assert third is not None
    assert cal.bookings("r") == [
        (0, 5, third),
        (10, 20, first),
        (40, 50, second),
    ]

    assert cal.move(first, 15, 25) is True
    assert cal.is_free("r", 10, 15) is True
    assert cal.is_free("r", 15, 25) is False
    assert cal.bookings("r") == [
        (0, 5, third),
        (15, 25, first),
        (40, 50, second),
    ]

    assert cal.move(first, 15, 25) is True
    assert cal.move(first, 25, 35) is True
    assert cal.is_free("r", 15, 25) is True
    assert cal.is_free("r", 25, 35) is False
    assert cal.bookings("r") == [
        (0, 5, third),
        (25, 35, first),
        (40, 50, second),
    ]

    assert cal.move(second, 35, 40) is True
    assert cal.bookings("r") == [
        (0, 5, third),
        (25, 35, first),
        (35, 40, second),
    ]

    assert cal.move(third, 5, 25) is True
    assert cal.bookings("r") == [
        (5, 25, third),
        (25, 35, first),
        (35, 40, second),
    ]
    assert cal.is_free("r", 0, 5) is True


def check_move_conflicts_and_inactive(new_calendar):
    cal = new_calendar()
    first = cal.book("r", 10, 20)
    second = cal.book("r", 30, 40)
    other = cal.book("s", 100, 200)

    assert first is not None
    assert second is not None
    assert other is not None
    assert len({first, second, other}) == 3

    assert cal.move(first, 25, 35) is False
    assert cal.bookings("r") == [(10, 20, first), (30, 40, second)]
    assert cal.is_free("r", 10, 20) is False
    assert cal.is_free("r", 30, 40) is False
    assert cal.is_free("r", 20, 30) is True

    assert cal.move(first, 0, 10) is True
    assert cal.bookings("r") == [(0, 10, first), (30, 40, second)]

    assert cal.move(first, 110, 120) is True
    assert cal.bookings("r") == [(30, 40, second), (110, 120, first)]
    assert cal.bookings("s") == [(100, 200, other)]
    assert cal.is_free("r", 110, 120) is False
    assert cal.is_free("r", 100, 110) is True

    assert cal.cancel(first) is True
    assert cal.bookings("r") == [(30, 40, second)]
    assert cal.move(first, 0, 5) is False
    assert cal.move(first, 30, 40) is False
    assert cal.bookings("r") == [(30, 40, second)]
    assert cal.is_free("r", 0, 5) is True


def check_invalid_intervals(new_calendar):
    cal = new_calendar()
    active = cal.book("r", 10, 20)
    other = cal.book("s", 0, 100)
    assert active is not None
    assert other is not None

    assert raises_value_error(cal.book, "r", 10, 10) is True
    assert raises_value_error(cal.book, "r", 15, 15) is True
    assert raises_value_error(cal.book, "r", 15, 12) is True
    assert raises_value_error(cal.book, "r", 20, 10) is True
    assert raises_value_error(cal.book, "empty", 5, 5) is True
    assert raises_value_error(cal.book, "empty", -2, -3) is True

    assert raises_value_error(cal.is_free, "r", 10, 10) is True
    assert raises_value_error(cal.is_free, "r", 15, 12) is True
    assert raises_value_error(cal.is_free, "empty", 0, 0) is True
    assert raises_value_error(cal.is_free, "empty", 1, 0) is True

    assert raises_value_error(cal.move, active, 15, 15) is True
    assert raises_value_error(cal.move, active, 5, 5) is True
    assert raises_value_error(cal.move, active, 20, 10) is True
    assert raises_value_error(cal.move, active, 15, 12) is True

    assert cal.bookings("r") == [(10, 20, active)]
    assert cal.bookings("s") == [(0, 100, other)]
    assert cal.is_free("r", 10, 20) is False
    assert cal.is_free("empty", 0, 1) is True

    assert cal.cancel(active) is True
    assert cal.bookings("r") == []
    assert raises_value_error(cal.move, active, 5, 5) is True
    assert raises_value_error(cal.move, active, 10, 9) is True
    assert cal.bookings("r") == []
    assert cal.move(active, 0, 1) is False


def check_negative_and_large_times(new_calendar):
    cal = new_calendar()
    first = cal.book("neg", -20, -10)
    second = cal.book("neg", -10, 0)

    assert first is not None
    assert second is not None
    assert first != second
    assert cal.bookings("neg") == [(-20, -10, first), (-10, 0, second)]
    assert cal.is_free("neg", -30, -20) is True
    assert cal.is_free("neg", -20, -10) is False
    assert cal.is_free("neg", -10, 0) is False
    assert cal.is_free("neg", 0, 10) is True
    assert cal.book("neg", -15, -5) is None

    base = 10 ** 18
    big_first = cal.book("big", base, base + 100)
    big_second = cal.book("big", base + 100, base + 200)

    assert big_first is not None
    assert big_second is not None
    assert big_first != big_second
    assert cal.bookings("big") == [
        (base, base + 100, big_first),
        (base + 100, base + 200, big_second),
    ]
    assert cal.is_free("big", base - 10, base) is True
    assert cal.is_free("big", base + 50, base + 150) is False
    assert cal.book("big", base + 150, base + 250) is None


def check_bookings_returns_new_list(new_calendar):
    cal = new_calendar()
    first = cal.book("r", 10, 20)
    second = cal.book("r", 30, 40)
    assert first is not None
    assert second is not None

    listing = cal.bookings("r")
    assert listing == [(10, 20, first), (30, 40, second)]
    listing.clear()
    assert cal.bookings("r") == [(10, 20, first), (30, 40, second)]

    another_listing = cal.bookings("r")
    assert another_listing == [(10, 20, first), (30, 40, second)]
    assert another_listing is not listing
    another_listing.clear()
    assert cal.bookings("r") == [(10, 20, first), (30, 40, second)]

    assert cal.move(second, 0, 10) is True
    assert cal.bookings("r") == [(0, 10, second), (10, 20, first)]
    assert cal.cancel(first) is True
    assert cal.bookings("r") == [(0, 10, second)]

    empty_one = cal.bookings("missing")
    assert empty_one == []
    empty_one.clear()
    empty_two = cal.bookings("missing")
    assert empty_two == []
    assert empty_two is not empty_one


def test_basic_booking_and_rooms(new_calendar):
    run_guarded(check_basic_booking_and_rooms, new_calendar)


def test_boundaries_and_overlap(new_calendar):
    run_guarded(check_boundaries_and_overlap, new_calendar)


def test_failed_booking_and_cancel_rebook(new_calendar):
    run_guarded(check_failed_booking_and_cancel_rebook, new_calendar)


def test_cancel_specific_bookings(new_calendar):
    run_guarded(check_cancel_specific_bookings, new_calendar)


def test_move_self_and_adjacent(new_calendar):
    run_guarded(check_move_self_and_adjacent, new_calendar)


def test_move_conflicts_and_inactive(new_calendar):
    run_guarded(check_move_conflicts_and_inactive, new_calendar)


def test_invalid_intervals(new_calendar):
    run_guarded(check_invalid_intervals, new_calendar)


def test_negative_and_large_times(new_calendar):
    run_guarded(check_negative_and_large_times, new_calendar)


def test_bookings_returns_new_list(new_calendar):
    run_guarded(check_bookings_returns_new_list, new_calendar)
