"""Behavioural tests for the booking calendar contract."""

from functools import wraps


def assertion_failures(test):
    @wraps(test)
    def checked(new_calendar):
        try:
            test(new_calendar)
        except AssertionError:
            raise
        except Exception as error:
            raise AssertionError from error
    return checked


def requires_value_error(call):
    try:
        call()
    except ValueError:
        return
    assert False, "operation did not raise ValueError"


@assertion_failures
def test_half_open_boundaries_and_all_overlap_shapes(new_calendar):
    cal = new_calendar()
    before = cal.book("atlas", 0, 10)
    middle = cal.book("atlas", 10, 20)
    after = cal.book("atlas", 20, 30)
    assert before is not None and middle is not None and after is not None

    for start, end in [(5, 11), (9, 20), (10, 20), (11, 19),
                       (19, 21), (20, 25), (0, 30)]:
        assert cal.book("atlas", start, end) is None

    assert cal.bookings("atlas") == [
        (0, 10, before), (10, 20, middle), (20, 30, after)
    ]


@assertion_failures
def test_is_free_uses_half_open_overlap_rules(new_calendar):
    cal = new_calendar()
    assert cal.book("atlas", 10, 20) is not None

    for start, end in [(0, 5), (0, 10), (20, 30), (30, 40)]:
        assert cal.is_free("atlas", start, end)
    for start, end in [(9, 11), (10, 11), (11, 12), (19, 21),
                       (10, 20), (0, 30)]:
        assert not cal.is_free("atlas", start, end)
    assert cal.is_free("zephyr", 10, 20)


@assertion_failures
def test_rooms_are_independent_and_bookings_are_start_ordered(new_calendar):
    cal = new_calendar()
    late = cal.book("atlas", 30, 40)
    early = cal.book("atlas", 5, 8)
    middle = cal.book("atlas", 10, 20)
    other = cal.book("zephyr", 10, 20)
    assert late is not None and early is not None
    assert middle is not None and other is not None

    assert cal.bookings("atlas") == [
        (5, 8, early), (10, 20, middle), (30, 40, late)
    ]
    assert cal.bookings("zephyr") == [(10, 20, other)]
    assert cal.bookings("empty") == []
    assert len({late, early, middle, other}) == 4


@assertion_failures
def test_invalid_intervals_raise_before_any_other_check(new_calendar):
    cal = new_calendar()
    booking_id = cal.book("atlas", 10, 20)
    assert booking_id is not None
    unknown = object()

    requires_value_error(lambda: cal.book("atlas", 10, 10))
    requires_value_error(lambda: cal.book("atlas", 20, 10))
    requires_value_error(lambda: cal.move(booking_id, 10, 10))
    requires_value_error(lambda: cal.move(booking_id, 30, 20))
    requires_value_error(lambda: cal.move(unknown, 0, 0))
    requires_value_error(lambda: cal.is_free("atlas", 10, 10))
    requires_value_error(lambda: cal.is_free("atlas", 20, 10))

    assert cal.bookings("atlas") == [(10, 20, booking_id)]


@assertion_failures
def test_cancel_is_idempotent_and_does_not_cancel_other_rooms(new_calendar):
    cal = new_calendar()
    booking_id = cal.book("atlas", 10, 20)
    other = cal.book("zephyr", 10, 20)
    assert booking_id is not None and other is not None

    assert cal.cancel(booking_id)
    assert not cal.cancel(booking_id)
    assert not cal.cancel(object())
    assert cal.is_free("atlas", 10, 20)
    assert cal.bookings("atlas") == []
    assert cal.bookings("zephyr") == [(10, 20, other)]

    replacement = cal.book("atlas", 10, 20)
    assert replacement is not None and replacement != booking_id


@assertion_failures
def test_move_allows_self_and_updates_the_same_booking(new_calendar):
    cal = new_calendar()
    booking_id = cal.book("atlas", 10, 20)
    other = cal.book("zephyr", 10, 20)
    assert booking_id is not None and other is not None

    assert cal.move(booking_id, 10, 20)
    assert cal.move(booking_id, 20, 25)
    assert cal.bookings("atlas") == [(20, 25, booking_id)]
    assert cal.bookings("zephyr") == [(10, 20, other)]
    assert cal.is_free("atlas", 10, 20)
    assert not cal.is_free("atlas", 24, 26)

    old_interval = cal.book("atlas", 10, 20)
    assert old_interval is not None
    assert old_interval not in {booking_id, other}


@assertion_failures
def test_rejected_move_is_atomic_and_preserves_room(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 10, 20)
    second = cal.book("atlas", 30, 40)
    other_room = cal.book("zephyr", 35, 45)
    assert first is not None and second is not None and other_room is not None

    assert not cal.move(first, 35, 45)
    assert cal.bookings("atlas") == [(10, 20, first), (30, 40, second)]
    assert cal.bookings("zephyr") == [(35, 45, other_room)]
    assert not cal.is_free("atlas", 10, 20)
    assert cal.is_free("atlas", 40, 50)

    assert not cal.move(first, 25, 35)
    assert cal.bookings("atlas") == [(10, 20, first), (30, 40, second)]


@assertion_failures
def test_inactive_and_unknown_bookings_cannot_move(new_calendar):
    cal = new_calendar()
    booking_id = cal.book("atlas", 10, 20)
    assert booking_id is not None
    assert cal.cancel(booking_id)

    assert not cal.move(booking_id, 30, 40)
    assert not cal.move(object(), 30, 40)
    assert cal.bookings("atlas") == []
    replacement = cal.book("atlas", 30, 40)
    assert replacement is not None and replacement != booking_id
    assert cal.bookings("atlas") == [(30, 40, replacement)]


@assertion_failures
def test_bookings_returns_a_fresh_detached_list(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 10, 20)
    second = cal.book("atlas", 30, 40)
    assert first is not None and second is not None
    expected = [(10, 20, first), (30, 40, second)]

    result = cal.bookings("atlas")
    result.append((0, 1, object()))
    result.clear()
    another = cal.bookings("atlas")
    assert another == expected
    assert cal.bookings("atlas") is not another


@assertion_failures
def test_ids_remain_unique_after_failures_moves_and_cancellation(new_calendar):
    cal = new_calendar()
    ids = set()
    first = cal.book("atlas", 10, 20)
    second = cal.book("zephyr", 10, 20)
    assert first is not None and second is not None
    ids.update((first, second))

    assert cal.book("atlas", 15, 25) is None
    assert cal.move(first, 30, 40)
    assert cal.cancel(second)
    for room, start, end in [("atlas", 0, 5), ("atlas", 10, 20),
                             ("zephyr", 10, 20), ("third", 50, 60)]:
        booking_id = cal.book(room, start, end)
        assert booking_id is not None and booking_id not in ids
        ids.add(booking_id)
    assert len(ids) == 6
