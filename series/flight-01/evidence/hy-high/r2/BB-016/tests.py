"""Behavioural tests for the room booking calendar contract."""

UNKNOWN = "no-such-booking-7c4a9e21f6b3d805"


def safe_call(fn, *args):
    try:
        return fn(*args)
    except Exception:
        return "UNEXPECTED_EXCEPTION"


def expect_value_error(fn):
    raised = False
    try:
        fn()
    except ValueError:
        raised = True
    except Exception:
        raised = False
    assert raised


def test_invalid_intervals_raise_before_anything_else(new_calendar):
    cal = new_calendar()
    key = safe_call(cal.book, "atlas", 10, 20)
    assert key is not None

    expect_value_error(lambda: cal.book("atlas", 10, 10))
    expect_value_error(lambda: cal.book("atlas", 20, 10))
    expect_value_error(lambda: cal.book("empty-room", 5, 5))
    expect_value_error(lambda: cal.move(key, 10, 10))
    expect_value_error(lambda: cal.move(key, 20, 10))
    expect_value_error(lambda: cal.move(UNKNOWN, 7, 7))
    expect_value_error(lambda: cal.is_free("atlas", 10, 10))
    expect_value_error(lambda: cal.is_free("atlas", 20, 10))
    expect_value_error(lambda: cal.is_free("empty-room", 10, 10))

    assert safe_call(cal.bookings, "atlas") == [(10, 20, key)]
    assert safe_call(cal.is_free, "atlas", 0, 10) is True
    assert safe_call(cal.is_free, "atlas", 20, 30) is True
    later = safe_call(cal.book, "atlas", 20, 30)
    assert later is not None and later != key


def test_half_open_endpoints_and_overlap(new_calendar):
    cal = new_calendar()
    first = safe_call(cal.book, "atlas", 10, 20)
    third = safe_call(cal.book, "atlas", 20, 30)
    zero = safe_call(cal.book, "atlas", 0, 10)
    assert first is not None and third is not None and zero is not None
    assert safe_call(cal.book, "atlas", 10, 20) is None
    assert safe_call(cal.book, "atlas", 19, 21) is None
    assert safe_call(cal.book, "atlas", 0, 100) is None

    assert safe_call(cal.is_free, "atlas", 30, 40) is True
    assert safe_call(cal.is_free, "atlas", -10, 0) is True
    assert safe_call(cal.is_free, "atlas", 19, 20) is False
    assert safe_call(cal.is_free, "atlas", 20, 21) is False
    assert safe_call(cal.is_free, "atlas", 9, 11) is False

    assert safe_call(cal.cancel, first) is True
    assert safe_call(cal.is_free, "atlas", 10, 20) is True
    rebooked = safe_call(cal.book, "atlas", 10, 20)
    assert rebooked is not None and rebooked != first
    assert safe_call(cal.bookings, "atlas") == [
        (0, 10, zero), (10, 20, rebooked), (20, 30, third)
    ]


def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    left = safe_call(cal.book, "x", 10, 20)
    right = safe_call(cal.book, "y", 10, 20)
    assert left is not None and right is not None and left != right
    assert safe_call(cal.is_free, "z", 0, 100) is True
    assert safe_call(cal.is_free, "y", 15, 16) is False
    assert safe_call(cal.bookings, "z") == []

    assert safe_call(cal.move, left, 30, 40) is True
    assert safe_call(cal.is_free, "x", 10, 20) is True
    assert safe_call(cal.is_free, "y", 10, 20) is False
    assert safe_call(cal.is_free, "y", 30, 40) is True
    assert safe_call(cal.bookings, "x") == [(30, 40, left)]
    assert safe_call(cal.bookings, "y") == [(10, 20, right)]

    assert safe_call(cal.cancel, left) is True
    assert safe_call(cal.is_free, "x", 30, 40) is True
    assert safe_call(cal.is_free, "y", 10, 20) is False
    assert safe_call(cal.bookings, "y") == [(10, 20, right)]


def test_ids_are_opaque_hashable_and_never_reused(new_calendar):
    cal = new_calendar()
    seen = set()
    try:
        for room in ("a", "b"):
            for start in range(0, 60, 10):
                key = safe_call(cal.book, room, start, start + 10)
                assert key is not None
                assert key not in seen
                seen.add(key)
                if start % 20 == 0:
                    assert safe_call(cal.cancel, key) is True
    except TypeError:
        assert False
    assert len(seen) == 12


def test_cancel_semantics(new_calendar):
    cal = new_calendar()
    keep = safe_call(cal.book, "r", 20, 30)
    drop = safe_call(cal.book, "r", 0, 10)
    assert keep is not None and drop is not None and keep != drop

    assert safe_call(cal.cancel, drop) is True
    assert safe_call(cal.cancel, drop) is False
    assert safe_call(cal.cancel, UNKNOWN) is False
    assert safe_call(cal.move, drop, 40, 50) is False
    assert safe_call(cal.bookings, "r") == [(20, 30, keep)]
    assert safe_call(cal.is_free, "r", 0, 10) is True
    assert safe_call(cal.is_free, "r", 20, 30) is False

    again = safe_call(cal.book, "r", 0, 10)
    assert again is not None and again != drop and again != keep
    assert safe_call(cal.cancel, keep) is True
    assert safe_call(cal.bookings, "r") == [(0, 10, again)]


def test_move_allows_self_overlap_and_touching(new_calendar):
    cal = new_calendar()
    first = safe_call(cal.book, "r", 10, 20)
    second = safe_call(cal.book, "r", 30, 40)
    assert first is not None and second is not None

    assert safe_call(cal.move, first, 15, 25) is True
    assert safe_call(cal.bookings, "r") == [(15, 25, first), (30, 40, second)]
    assert safe_call(cal.is_free, "r", 10, 15) is True
    assert safe_call(cal.is_free, "r", 15, 25) is False

    assert safe_call(cal.move, first, 15, 25) is True
    assert safe_call(cal.move, first, 0, 30) is True
    assert safe_call(cal.bookings, "r") == [(0, 30, first), (30, 40, second)]
    assert safe_call(cal.move, first, 20, 50) is False
    assert safe_call(cal.bookings, "r") == [(0, 30, first), (30, 40, second)]
    assert safe_call(cal.move, second, 40, 50) is True
    assert safe_call(cal.bookings, "r") == [(0, 30, first), (40, 50, second)]
    assert safe_call(cal.is_free, "r", 30, 40) is True
    assert safe_call(cal.is_free, "r", 40, 50) is False


def test_failed_move_changes_nothing(new_calendar):
    cal = new_calendar()
    a = safe_call(cal.book, "r", 0, 10)
    b = safe_call(cal.book, "r", 20, 30)
    c = safe_call(cal.book, "r", 40, 50)
    expected = [(0, 10, a), (20, 30, b), (40, 50, c)]

    assert safe_call(cal.move, a, 5, 45) is False
    assert safe_call(cal.move, a, 20, 30) is False
    assert safe_call(cal.move, a, 39, 41) is False
    assert safe_call(cal.move, c, -5, 25) is False
    assert safe_call(cal.move, UNKNOWN, 100, 110) is False
    assert safe_call(cal.bookings, "r") == expected
    assert safe_call(cal.is_free, "r", 0, 10) is False
    assert safe_call(cal.is_free, "r", 10, 20) is True
    assert safe_call(cal.is_free, "r", 20, 30) is False
    assert safe_call(cal.is_free, "r", 30, 40) is True
    assert safe_call(cal.is_free, "r", 40, 50) is False
    assert safe_call(cal.move, a, 10, 20) is True
    assert safe_call(cal.bookings, "r") == [(10, 20, a), (20, 30, b), (40, 50, c)]


def test_bookings_sorted_by_start_and_returned_list_is_fresh(new_calendar):
    cal = new_calendar()
    intervals = [(50, 60), (10, 20), (30, 40), (0, 5), (20, 30)]
    keys = {}
    for start, end in intervals:
        key = safe_call(cal.book, "r", start, end)
        assert key is not None
        keys[(start, end)] = key

    expected = [(start, end, keys[(start, end)]) for start, end in sorted(intervals)]
    result = safe_call(cal.bookings, "r")
    assert isinstance(result, list)
    assert result == expected
    result.append((999, 1000, UNKNOWN))
    assert safe_call(cal.bookings, "r") == expected


def test_is_free_overlap_shapes(new_calendar):
    cal = new_calendar()
    key = safe_call(cal.book, "r", 10, 20)
    assert key is not None
    assert safe_call(cal.is_free, "r", 0, 10) is True
    assert safe_call(cal.is_free, "r", 20, 30) is True
    assert safe_call(cal.is_free, "r", 10, 20) is False
    assert safe_call(cal.is_free, "r", 0, 11) is False
    assert safe_call(cal.is_free, "r", 19, 30) is False
    assert safe_call(cal.is_free, "r", 12, 18) is False
    assert safe_call(cal.is_free, "r", 0, 100) is False
    assert safe_call(cal.cancel, key) is True
    assert safe_call(cal.is_free, "r", 10, 20) is True
    assert safe_call(cal.is_free, "r", 0, 100) is True


def test_negative_and_large_times(new_calendar):
    cal = new_calendar()
    big = 10 ** 12
    a = safe_call(cal.book, "r", -100, -50)
    b = safe_call(cal.book, "r", -50, 0)
    c = safe_call(cal.book, "r", big, big + 10)
    assert a is not None and b is not None and c is not None
    assert safe_call(cal.bookings, "r") == [(-100, -50, a), (-50, 0, b), (big, big + 10, c)]
    assert safe_call(cal.is_free, "r", -200, -100) is True
    assert safe_call(cal.is_free, "r", -51, -49) is False
    assert safe_call(cal.is_free, "r", 0, big) is True
    assert safe_call(cal.is_free, "r", big + 9, big + 11) is False
    expect_value_error(lambda: cal.is_free("r", -5, -5))
    assert safe_call(cal.move, a, -1000, -900) is True
    assert safe_call(cal.bookings, "r") == [(-1000, -900, a), (-50, 0, b), (big, big + 10, c)]


def test_cancelled_interval_can_be_rebooked_or_moved_into(new_calendar):
    cal = new_calendar()
    a = safe_call(cal.book, "r", 0, 10)
    b = safe_call(cal.book, "r", 20, 30)
    assert a is not None and b is not None
    assert safe_call(cal.cancel, a) is True
    assert safe_call(cal.move, b, 0, 10) is True
    assert safe_call(cal.book, "r", 0, 10) is None
    assert safe_call(cal.bookings, "r") == [(0, 10, b)]
    assert safe_call(cal.cancel, b) is True
    c = safe_call(cal.book, "r", 0, 10)
    assert c is not None and c != a and c != b
