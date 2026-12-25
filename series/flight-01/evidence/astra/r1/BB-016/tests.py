"""Contract checks for the public room calendar."""


def checked(operation, *args):
    try:
        return operation(*args)
    except Exception:
        raise AssertionError("Unexpected exception on a valid call")


def invalid(operation, *args):
    try:
        operation(*args)
    except ValueError:
        return
    except Exception:
        raise AssertionError("Expected ValueError")
    raise AssertionError("Invalid interval accepted")


def reserve(cal, room, start, end):
    key = checked(cal.book, room, start, end)
    assert key is not None
    try:
        assert key in {key}
    except Exception:
        raise AssertionError("Booking identifiers must be hashable")
    return key


def test_overlap_boundaries(new_calendar):
    for start in range(-5, 6):
        for end in range(start + 1, 7):
            cal = new_calendar()
            key = reserve(cal, "A", -2, 3)
            free = end <= -2 or start >= 3
            assert checked(cal.is_free, "A", start, end) is free
            assert checked(cal.bookings, "A") == [(-2, 3, key)]
            if free:
                other = reserve(cal, "A", start, end)
                assert key != other
                expected = sorted([(-2, 3, key), (start, end, other)])
            else:
                assert checked(cal.book, "A", start, end) is None
                expected = [(-2, 3, key)]
            assert checked(cal.bookings, "A") == expected


def test_gaps_and_multiple_conflicts(new_calendar):
    cal = new_calendar()
    late = reserve(cal, "A", 20, 30)
    first = reserve(cal, "A", 0, 10)
    assert checked(cal.is_free, "A", 10, 20) is True
    for start, end in [(9, 20), (10, 21), (1, 29), (-1, 31), (22, 23)]:
        assert checked(cal.is_free, "A", start, end) is False
        assert checked(cal.book, "A", start, end) is None
    middle = reserve(cal, "A", 10, 20)
    assert checked(cal.bookings, "A") == [(0, 10, first), (10, 20, middle), (20, 30, late)]
    assert checked(cal.cancel, middle) is True
    assert checked(cal.is_free, "A", 10, 20) is True
    assert checked(cal.is_free, "A", 9, 21) is False
    assert checked(cal.bookings, "A") == [(0, 10, first), (20, 30, late)]


def test_independent_rooms(new_calendar):
    cal = new_calendar()
    a = reserve(cal, "Atlas", 1, 5)
    assert checked(cal.bookings, "atlas") == []
    assert checked(cal.is_free, "atlas", 1, 5) is True
    b = reserve(cal, "atlas", 1, 5)
    c = reserve(cal, "B", 5, 9)
    assert len({a, b, c}) == 3
    assert checked(cal.move, a, 5, 9) is True
    assert checked(cal.bookings, "Atlas") == [(5, 9, a)]
    assert checked(cal.bookings, "atlas") == [(1, 5, b)]
    assert checked(cal.is_free, "Atlas", 1, 5) is True
    assert checked(cal.is_free, "atlas", 1, 5) is False
    assert checked(cal.cancel, a) is True
    assert checked(cal.is_free, "B", 5, 9) is False
    assert checked(cal.bookings, "B") == [(5, 9, c)]
    assert checked(cal.bookings, "Atlas") == []


def test_inactive_and_retired_ids(new_calendar):
    cal = new_calendar()
    assert checked(cal.cancel, "unissued") is False
    assert checked(cal.move, "unissued", 1, 2) is False
    assert checked(cal.bookings, "A") == []
    retired = set()
    for _ in range(6):
        key = reserve(cal, "A", 1, 2)
        assert key not in retired
        for old in retired:
            assert checked(cal.cancel, old) is False
            assert checked(cal.move, old, 4, 8) is False
        assert checked(cal.bookings, "A") == [(1, 2, key)]
        assert checked(cal.cancel, key) is True
        assert checked(cal.cancel, key) is False
        assert checked(cal.move, key, 2, 3) is False
        assert checked(cal.bookings, "A") == []
        assert checked(cal.is_free, "A", 1, 2) is True
        retired.add(key)


def test_move_self_and_reorder(new_calendar):
    cal = new_calendar()
    a = reserve(cal, "A", 10, 20)
    b = reserve(cal, "A", 30, 40)
    for start, end in [(10, 20), (12, 18), (8, 24), (21, 30), (40, 50), (-10, 0)]:
        assert checked(cal.move, a, start, end) is True
        assert checked(cal.bookings, "A") == sorted([(start, end, a), (30, 40, b)])
        assert checked(cal.is_free, "A", start, end) is False
    assert checked(cal.is_free, "A", 10, 30) is True
    assert checked(cal.is_free, "A", 40, 50) is True
    assert checked(cal.book, "A", -5, 5) is None
    assert checked(cal.cancel, a) is True
    assert checked(cal.bookings, "A") == [(30, 40, b)]
    assert checked(cal.is_free, "A", -10, 0) is True


def test_failed_moves_are_atomic(new_calendar):
    cal = new_calendar()
    left = reserve(cal, "A", 0, 5)
    key = reserve(cal, "A", 10, 15)
    right = reserve(cal, "A", 20, 25)
    expected = [(0, 5, left), (10, 15, key), (20, 25, right)]
    for start, end in [(4, 12), (15, 21), (20, 25), (21, 23), (-1, 26), (3, 7)]:
        assert checked(cal.move, key, start, end) is False
        assert checked(cal.bookings, "A") == expected
        assert checked(cal.is_free, "A", 10, 15) is False
        assert checked(cal.is_free, "A", 5, 10) is True
        assert checked(cal.is_free, "A", 15, 20) is True
        assert checked(cal.book, "A", 10, 15) is None
    assert checked(cal.cancel, right) is True
    assert checked(cal.move, key, 20, 25) is True
    assert checked(cal.bookings, "A") == [(0, 5, left), (20, 25, key)]
    assert checked(cal.is_free, "A", 10, 15) is True


def test_validation_precedes_lookup_and_conflict(new_calendar):
    cal = new_calendar()
    invalid(cal.move, "unissued", 3, 3)
    invalid(cal.move, "unissued", 5, 2)
    a = reserve(cal, "A", 0, 10)
    old = reserve(cal, "A", 10, 12)
    assert checked(cal.cancel, old) is True
    for start, end in [(4, 4), (7, 3), (15, 15), (30, 20), (-1, -2)]:
        for operation, target in [(cal.book, "A"), (cal.is_free, "A"),
                                  (cal.move, a), (cal.move, old),
                                  (cal.book, "B"), (cal.is_free, "B")]:
            invalid(operation, target, start, end)
            assert checked(cal.bookings, "A") == [(0, 10, a)]
            assert checked(cal.bookings, "B") == []
            assert checked(cal.is_free, "A", 0, 10) is False
            assert checked(cal.is_free, "A", 10, 30) is True
    assert checked(cal.move, a, 10, 20) is True


def test_list_snapshots(new_calendar):
    cal = new_calendar()
    empty = checked(cal.bookings, "")
    assert empty == [] and empty is not checked(cal.bookings, "")
    key = reserve(cal, "", -1, 1)
    original = checked(cal.bookings, "")
    copy = checked(cal.bookings, "")
    assert empty == []
    assert original == copy == [(-1, 1, key)]
    assert original is not copy
    try:
        copy.clear()
    except Exception:
        raise AssertionError("Expected a mutable list")
    assert checked(cal.bookings, "") == [(-1, 1, key)]
    assert checked(cal.is_free, "", 0, 1) is False
    assert checked(cal.move, key, 2, 3) is True
    assert checked(cal.cancel, key) is True
    assert original == [(-1, 1, key)]
    assert checked(cal.bookings, "") == []
