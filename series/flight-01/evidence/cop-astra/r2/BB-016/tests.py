"""Contract tests for the room booking calendar."""


def book(cal, room, start, end):
    key = cal.book(room, start, end)
    assert key is not None
    return key


def invalid(operation, *args):
    try:
        operation(*args)
    except ValueError:
        return
    except Exception as exc:
        raise AssertionError('Expected ValueError') from exc
    raise AssertionError('Invalid interval accepted')


def test_overlap_and_touching_endpoints(new_calendar):
    cal = new_calendar()
    assert cal.bookings('a') == []
    assert cal.is_free('a', 0, 10)
    middle = book(cal, 'a', 0, 10)
    for start, end in [(-1, 1), (9, 11), (0, 10), (2, 4), (-1, 12), (0, 1), (9, 10)]:
        assert not cal.is_free('a', start, end)
        assert cal.book('a', start, end) is None
        assert cal.bookings('a') == [(0, 10, middle)]
    assert cal.is_free('a', -5, 0)
    assert cal.is_free('a', 10, 15)
    last = book(cal, 'a', 10, 15)
    first = book(cal, 'a', -5, 0)
    assert cal.bookings('a') == [(-5, 0, first), (0, 10, middle), (10, 15, last)]
    assert not cal.is_free('a', 14, 20)
    assert cal.book('a', 14, 20) is None
    assert not cal.is_free('a', -6, -3)
    assert cal.book('a', -6, -3) is None


def test_rooms_and_lifetime_ids(new_calendar):
    cal = new_calendar()
    a = book(cal, 'Room', 1, 4)
    assert cal.is_free('room', 1, 4)
    b = book(cal, 'room', 1, 4)
    c = book(cal, 'Room', 6, 8)
    assert len({a, b, c}) == 3
    assert cal.bookings('room') == [(1, 4, b)]
    assert cal.cancel(a) is True
    assert cal.cancel(a) is False
    assert cal.is_free('Room', 1, 4)
    assert not cal.is_free('room', 1, 4)
    assert cal.bookings('Room') == [(6, 8, c)]
    d = book(cal, 'Room', 1, 4)
    assert len({a, b, c, d}) == 4
    assert cal.move(a, 9, 11) is False
    assert cal.cancel(a) is False
    assert cal.bookings('Room') == [(1, 4, d), (6, 8, c)]
    assert cal.bookings('room') == [(1, 4, b)]
    assert cal.cancel(d) is True
    assert cal.cancel(c) is True
    assert cal.cancel(b) is True
    e = book(cal, 'room', 1, 4)
    assert len({a, b, c, d, e}) == 5


def test_move_self_reorder_and_cancel(new_calendar):
    cal = new_calendar()
    a = book(cal, 'a', 2, 6)
    b = book(cal, 'a', 8, 10)
    other = book(cal, 'b', 10, 12)
    assert cal.move(a, 2, 6) is True
    assert cal.move(a, 3, 8) is True
    assert cal.is_free('a', 2, 3)
    assert not cal.is_free('a', 6, 8)
    assert cal.bookings('a') == [(3, 8, a), (8, 10, b)]
    assert cal.move(a, 10, 12) is True
    assert cal.bookings('a') == [(8, 10, b), (10, 12, a)]
    assert cal.bookings('b') == [(10, 12, other)]
    assert cal.is_free('a', 3, 8)
    assert cal.book('a', 11, 13) is None
    replacement = book(cal, 'a', 3, 8)
    assert cal.cancel(a) is True
    assert cal.is_free('a', 10, 12)
    assert cal.bookings('a') == [(3, 8, replacement), (8, 10, b)]
    assert not cal.is_free('b', 10, 12)
    assert cal.move(b, 10, 12) is True


def test_rejected_moves_are_atomic(new_calendar):
    cal = new_calendar()
    assert cal.cancel('unknown') is False
    assert cal.move('unknown', 1, 2) is False
    assert cal.bookings('a') == []
    a = book(cal, 'a', 0, 3)
    b = book(cal, 'a', 5, 9)
    for start, end in [(2, 6), (4, 10), (6, 8), (5, 9), (8, 11)]:
        assert cal.move(a, start, end) is False
        assert cal.bookings('a') == [(0, 3, a), (5, 9, b)]
        assert not cal.is_free('a', 0, 3)
        assert cal.is_free('a', 3, 5)
        assert cal.is_free('a', 9, 11)
    assert cal.move(b, -1, 1) is False
    assert cal.cancel(b) is True
    assert cal.move(a, 5, 9) is True
    assert cal.bookings('a') == [(5, 9, a)]


def test_validation_precedes_conflict_and_lookup(new_calendar):
    cal = new_calendar()
    active = book(cal, 'a', 1, 10)
    gone = book(cal, 'a', 11, 12)
    assert cal.cancel(gone) is True
    for start, end in [(5, 5), (7, 3), (20, 20), (22, 20)]:
        invalid(cal.book, 'a', start, end)
        invalid(cal.is_free, 'a', start, end)
        invalid(cal.move, active, start, end)
        invalid(cal.move, gone, start, end)
        invalid(cal.move, 'unknown', start, end)
        assert cal.bookings('a') == [(1, 10, active)]
        assert not cal.is_free('a', 1, 10)
        assert cal.is_free('a', 10, 23)
    assert cal.cancel(active) is True


def test_independent_booking_lists(new_calendar):
    cal = new_calendar()
    empty = cal.bookings('a')
    assert empty is not cal.bookings('a')
    later = book(cal, 'a', 7, 9)
    earlier = book(cal, 'a', 1, 2)
    expected = [(1, 2, earlier), (7, 9, later)]
    saved = cal.bookings('a')
    copy = cal.bookings('a')
    assert saved == copy == expected
    assert saved is not copy
    copy.clear()
    assert cal.bookings('a') == expected
    assert cal.move(later, -2, 0) is True
    assert cal.cancel(earlier) is True
    assert cal.bookings('a') == [(-2, 0, later)]
    assert saved == expected
    assert empty == []
