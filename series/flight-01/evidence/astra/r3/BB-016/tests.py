"""Public contract tests for room bookings."""


def call(operation, *args):
    try:
        return operation(*args)
    except Exception as exc:
        raise AssertionError("Unexpected calendar exception") from exc


def invalid(operation, *args):
    try:
        operation(*args)
    except ValueError:
        return
    except Exception as exc:
        raise AssertionError("Expected ValueError") from exc
    raise AssertionError("Invalid interval accepted")


def reserve(cal, room, start, end):
    key = call(cal.book, room, start, end)
    assert key is not None
    try:
        assert key in {key}
    except Exception as exc:
        raise AssertionError("Booking IDs must be hashable") from exc
    return key


def check_room(cal, room, expected):
    assert call(cal.bookings, room) == expected
    for start, end, key in expected:
        assert call(cal.is_free, room, start, end) is False


def test_overlap_boundaries(new_calendar):
    for start in range(-4, 6):
        for end in range(start + 1, 7):
            cal = new_calendar()
            key = reserve(cal, "A", -2, 3)
            free = end <= -2 or start >= 3
            assert call(cal.is_free, "A", start, end) is free
            expected = [(-2, 3, key)]
            check_room(cal, "A", expected)
            if free:
                second = reserve(cal, "A", start, end)
                assert second != key
                expected.append((start, end, second))
                expected.sort()
            else:
                assert call(cal.book, "A", start, end) is None
            check_room(cal, "A", expected)


def test_gaps_and_multiple_conflicts(new_calendar):
    cal = new_calendar()
    check_room(cal, "A", [])
    assert call(cal.is_free, "A", 0, 10) is True
    late = reserve(cal, "A", 8, 10)
    early = reserve(cal, "A", 0, 2)
    middle = reserve(cal, "A", 4, 6)
    rows = [(0, 2, early), (4, 6, middle), (8, 10, late)]
    for start, end in [(1, 3), (3, 5), (5, 7), (7, 9), (2, 8), (-1, 11)]:
        assert call(cal.is_free, "A", start, end) is False
        assert call(cal.book, "A", start, end) is None
        check_room(cal, "A", rows)
    assert call(cal.is_free, "A", 2, 4) is True
    gap = reserve(cal, "A", 2, 4)
    check_room(cal, "A", [rows[0], (2, 4, gap), *rows[1:]])
    assert call(cal.is_free, "A", 6, 8) is True


def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    first = reserve(cal, "Atlas", 10, 20)
    assert call(cal.is_free, "atlas", 10, 20) is True
    check_room(cal, "atlas", [])
    second = reserve(cal, "atlas", 10, 20)
    third = reserve(cal, "atlas", 25, 30)
    assert len({first, second, third}) == 3
    assert call(cal.move, first, 25, 30) is True
    check_room(cal, "Atlas", [(25, 30, first)])
    check_room(cal, "atlas", [(10, 20, second), (25, 30, third)])
    assert call(cal.is_free, "Atlas", 10, 20) is True
    assert call(cal.cancel, third) is True
    assert call(cal.is_free, "atlas", 25, 30) is True
    check_room(cal, "Atlas", [(25, 30, first)])
    check_room(cal, "atlas", [(10, 20, second)])


def test_move_self_overlap_and_reordering(new_calendar):
    cal = new_calendar()
    key = reserve(cal, "A", 2, 5)
    other = reserve(cal, "A", 8, 10)
    for start, end in [(2, 5), (3, 4), (1, 6), (4, 8), (0, 5), (10, 12), (-3, 0)]:
        assert call(cal.move, key, start, end) is True
        check_room(cal, "A", sorted([(start, end, key), (8, 10, other)]))
        for t in range(-3, 13):
            free = not (start <= t < end or 8 <= t < 10)
            assert call(cal.is_free, "A", t, t + 1) is free
    replacement = reserve(cal, "A", 2, 5)
    assert replacement != key
    assert call(cal.cancel, key) is True
    check_room(cal, "A", [(2, 5, replacement), (8, 10, other)])


def test_rejected_moves_are_atomic(new_calendar):
    cal = new_calendar()
    left = reserve(cal, "A", 0, 4)
    right = reserve(cal, "A", 12, 16)
    key = reserve(cal, "A", 6, 9)
    rows = [(0, 4, left), (6, 9, key), (12, 16, right)]
    for start, end in [(0, 4), (1, 2), (-1, 1), (3, 7), (8, 13), (11, 17), (15, 20), (-1, 20)]:
        assert call(cal.move, key, start, end) is False
        check_room(cal, "A", rows)
        assert call(cal.is_free, "A", 4, 6) is True
        assert call(cal.is_free, "A", 9, 12) is True
        assert call(cal.book, "A", 6, 9) is None
    assert call(cal.move, key, 4, 12) is True
    check_room(cal, "A", [(0, 4, left), (4, 12, key), (12, 16, right)])


def test_inactive_and_never_reused_ids(new_calendar):
    cal = new_calendar()
    assert call(cal.cancel, "unknown") is False
    assert call(cal.move, "unknown", 1, 3) is False
    check_room(cal, "A", [])
    first = reserve(cal, "A", 1, 3)
    keep = reserve(cal, "A", 4, 5)
    assert call(cal.cancel, first) is True
    assert call(cal.cancel, first) is False
    assert call(cal.move, first, 1, 3) is False
    assert call(cal.is_free, "A", 1, 3) is True
    check_room(cal, "A", [(4, 5, keep)])
    seen = {first, keep}
    for room in ["A", "B", "A"]:
        key = reserve(cal, room, 1, 3)
        assert key not in seen
        seen.add(key)
        assert call(cal.cancel, first) is False
        assert call(cal.move, first, 7, 8) is False
        assert call(cal.is_free, room, 1, 3) is False
        assert call(cal.cancel, key) is True
        assert call(cal.is_free, room, 1, 3) is True
    assert call(cal.cancel, keep) is True
    check_room(cal, "A", [])
    check_room(cal, "B", [])
    assert reserve(cal, "A", 1, 3) not in seen


def test_validation_precedes_lookup_and_conflicts(new_calendar):
    cal = new_calendar()
    active = reserve(cal, "A", 0, 10)
    gone = reserve(cal, "A", 20, 30)
    assert call(cal.cancel, gone) is True
    for start, end in [(5, 5), (7, 3), (12, 12), (16, 11), (0, 0), (-1, -3)]:
        for operation, target in [(cal.book, "A"), (cal.is_free, "A"),
                                  (cal.book, "B"), (cal.is_free, "B"),
                                  (cal.move, active), (cal.move, gone)]:
            invalid(operation, target, start, end)
            check_room(cal, "A", [(0, 10, active)])
            check_room(cal, "B", [])
            assert call(cal.is_free, "A", 10, 30) is True
    assert call(cal.move, active, 10, 20) is True
    check_room(cal, "A", [(10, 20, active)])


def test_booking_lists_are_independent_snapshots(new_calendar):
    cal = new_calendar()
    empty = call(cal.bookings, "A")
    assert empty == []
    assert empty is not call(cal.bookings, "A")
    late = reserve(cal, "A", 9, 10)
    early = reserve(cal, "A", 1, 2)
    expected = [(1, 2, early), (9, 10, late)]
    saved = call(cal.bookings, "A")
    editable = call(cal.bookings, "A")
    assert saved == editable == expected
    assert saved is not editable
    try:
        editable.clear()
        editable.append((4, 5, early))
    except Exception as exc:
        raise AssertionError("Expected a mutable list") from exc
    check_room(cal, "A", expected)
    assert call(cal.is_free, "A", 4, 5) is True
    assert call(cal.move, late, 4, 5) is True
    assert call(cal.cancel, early) is True
    check_room(cal, "A", [(4, 5, late)])
    assert saved == expected
    assert empty == []
