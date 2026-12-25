"""Contract tests for room bookings, using only public calendar operations."""


def call(operation, *args):
    try:
        return operation(*args)
    except Exception as error:
        raise AssertionError("Unexpected exception on valid input") from error


def invalid(operation, *args):
    try:
        operation(*args)
    except ValueError:
        return
    except Exception as error:
        raise AssertionError("Expected ValueError") from error
    raise AssertionError("Invalid interval accepted")


def reserve(cal, room, start, end):
    key = call(cal.book, room, start, end)
    assert key is not None
    call(hash, key)
    return key


def test_overlap_and_adjacency(new_calendar):
    cal = new_calendar()
    assert call(cal.bookings, 'A') == []
    assert call(cal.is_free, 'A', 0, 10)
    middle = reserve(cal, 'A', 0, 10)
    for start, end in [(0, 10), (0, 3), (6, 10), (2, 4), (-1, 11), (-5, 1), (9, 12)]:
        assert not call(cal.is_free, 'A', start, end)
        assert call(cal.book, 'A', start, end) is None
        assert call(cal.bookings, 'A') == [(0, 10, middle)]
    assert call(cal.is_free, 'A', -3, 0)
    assert call(cal.is_free, 'A', 10, 11)
    right = reserve(cal, 'A', 10, 11)
    left = reserve(cal, 'A', -3, 0)
    assert call(cal.bookings, 'A') == [(-3, 0, left), (0, 10, middle), (10, 11, right)]
    assert not call(cal.is_free, 'A', 10, 11)
    assert call(cal.book, 'A', -3, -2) is None


def test_room_isolation(new_calendar):
    cal = new_calendar()
    first = reserve(cal, 'Hall', 1, 6)
    assert call(cal.is_free, 'hall', 1, 6)
    assert call(cal.bookings, 'hall') == []
    second = reserve(cal, 'hall', 1, 6)
    third = reserve(cal, 'hall', 8, 12)
    assert len({first, second, third}) == 3
    assert call(cal.move, first, 8, 12) is True
    assert call(cal.bookings, 'Hall') == [(8, 12, first)]
    assert call(cal.bookings, 'hall') == [(1, 6, second), (8, 12, third)]
    assert call(cal.cancel, third) is True
    assert call(cal.is_free, 'hall', 8, 12)
    assert not call(cal.is_free, 'Hall', 8, 12)
    assert call(cal.bookings, 'hall') == [(1, 6, second)]
    assert call(cal.bookings, 'Hall') == [(8, 12, first)]


def test_cancel_and_rebook(new_calendar):
    cal = new_calendar()
    assert call(cal.cancel, 'never booked') is False
    assert call(cal.move, 'never booked', 1, 3) is False
    old = reserve(cal, 'A', 1, 3)
    other = reserve(cal, 'A', 6, 8)
    assert call(cal.cancel, old) is True
    assert call(cal.cancel, old) is False
    assert call(cal.move, old, 4, 5) is False
    assert call(cal.bookings, 'A') == [(6, 8, other)]
    assert call(cal.is_free, 'A', 1, 3)
    replacement = reserve(cal, 'A', 1, 3)
    assert len({old, other, replacement}) == 3
    assert call(cal.cancel, old) is False
    assert call(cal.bookings, 'A') == [(1, 3, replacement), (6, 8, other)]
    assert call(cal.cancel, replacement) is True
    assert call(cal.cancel, other) is True
    assert call(cal.bookings, 'A') == []
    fresh = reserve(cal, 'A', 1, 3)
    assert fresh not in (old, other, replacement)


def test_move_self_and_reorder(new_calendar):
    cal = new_calendar()
    moving = reserve(cal, 'A', 2, 6)
    fixed = reserve(cal, 'A', 10, 15)
    for start, end in [(2, 6), (4, 9), (5, 7), (1, 10)]:
        assert call(cal.move, moving, start, end) is True
        assert call(cal.bookings, 'A') == [(start, end, moving), (10, 15, fixed)]
        assert not call(cal.is_free, 'A', start, end)
    assert call(cal.move, moving, 15, 17) is True
    assert call(cal.bookings, 'A') == [(10, 15, fixed), (15, 17, moving)]
    assert call(cal.is_free, 'A', 1, 10)
    assert call(cal.book, 'A', 16, 18) is None
    reused = reserve(cal, 'A', 1, 10)
    assert call(cal.cancel, moving) is True
    assert call(cal.is_free, 'A', 15, 17)
    assert call(cal.bookings, 'A') == [(1, 10, reused), (10, 15, fixed)]


def test_failed_move_is_atomic(new_calendar):
    cal = new_calendar()
    fixed = reserve(cal, 'A', 5, 10)
    moving = reserve(cal, 'A', 15, 20)
    for start, end in [(9, 17), (5, 10), (6, 8), (1, 12), (2, 6)]:
        assert call(cal.move, moving, start, end) is False
        assert call(cal.bookings, 'A') == [(5, 10, fixed), (15, 20, moving)]
        assert not call(cal.is_free, 'A', 15, 20)
        assert not call(cal.is_free, 'A', 5, 10)
        assert call(cal.is_free, 'A', 10, 15)
        assert call(cal.is_free, 'A', 1, 5)
    assert call(cal.move, moving, 10, 15) is True
    assert call(cal.bookings, 'A') == [(5, 10, fixed), (10, 15, moving)]


def test_bookings_are_independent_lists(new_calendar):
    cal = new_calendar()
    later = reserve(cal, 'A', 20, 30)
    earlier = reserve(cal, 'A', 1, 3)
    expected = [(1, 3, earlier), (20, 30, later)]
    before = call(cal.bookings, 'A')
    copy = call(cal.bookings, 'A')
    assert isinstance(before, list) and isinstance(copy, list)
    assert before == copy == expected and before is not copy
    copy.clear()
    assert call(cal.bookings, 'A') == expected
    assert not call(cal.is_free, 'A', 1, 3)
    assert call(cal.move, earlier, 40, 50) is True
    assert call(cal.cancel, later) is True
    assert before == expected
    assert call(cal.bookings, 'A') == [(40, 50, earlier)]


def test_invalid_intervals_take_precedence(new_calendar):
    cal = new_calendar()
    active = reserve(cal, 'A', 2, 9)
    inactive = reserve(cal, 'A', 12, 15)
    assert call(cal.cancel, inactive) is True
    for start, end in [(5, 5), (7, 4), (12, 12), (15, 11)]:
        invalid(cal.book, 'A', start, end)
        invalid(cal.is_free, 'A', start, end)
        invalid(cal.move, active, start, end)
        invalid(cal.move, inactive, start, end)
        assert call(cal.bookings, 'A') == [(2, 9, active)]
        assert not call(cal.is_free, 'A', 2, 9)
        assert call(cal.is_free, 'A', 9, 16)
    assert call(cal.cancel, active) is True
    assert call(cal.bookings, 'A') == []
