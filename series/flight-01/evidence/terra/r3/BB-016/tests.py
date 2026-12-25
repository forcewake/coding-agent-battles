"""Behavioral tests for the booking calendar contract."""


def guard(fn):
    def run(new_calendar):
        try:
            fn(new_calendar)
        except AssertionError:
            raise
        except Exception:
            raise AssertionError('unexpected exception')
    return run


def invalid(call):
    raised = False
    try:
        call()
    except ValueError:
        raised = True
    assert raised


@guard
def test_overlap_and_boundaries(new_calendar):
    c = new_calendar()
    a = c.book('a', 10, 20)
    assert a is not None
    for start, end in [(10, 20), (9, 11), (19, 21), (11, 19), (9, 21), (10, 11), (19, 20)]:
        assert c.is_free('a', start, end) is False
        assert c.book('a', start, end) is None
    assert c.is_free('a', 0, 10) is True
    assert c.is_free('a', 20, 30) is True
    b = c.book('a', 0, 10)
    d = c.book('a', 20, 30)
    assert b is not None and d is not None
    assert c.bookings('a') == [(0, 10, b), (10, 20, a), (20, 30, d)]
    other = c.book('b', 10, 20)
    assert other is not None
    assert c.bookings('b') == [(10, 20, other)]
    assert c.is_free('missing', 10, 20) is True
    assert c.bookings('missing') == []


@guard
def test_cancel_and_unique_ids(new_calendar):
    c = new_calendar()
    a = c.book('a', 1, 5)
    b = c.book('b', 1, 5)
    assert a is not None and b is not None and a != b
    assert c.cancel(a) is True
    assert c.cancel(a) is False
    assert c.is_free('a', 1, 5) is True
    assert c.is_free('b', 1, 5) is False
    assert c.bookings('a') == []
    assert c.bookings('b') == [(1, 5, b)]
    d = c.book('a', 1, 5)
    assert d is not None and d != a and d != b
    assert c.move(a, 6, 8) is False
    assert c.cancel(a) is False
    assert c.bookings('a') == [(1, 5, d)]


@guard
def test_move_atomic_and_self(new_calendar):
    c = new_calendar()
    a = c.book('r', 10, 20)
    b = c.book('r', 30, 40)
    other = c.book('s', 20, 30)
    assert a is not None and b is not None and other is not None
    assert c.move(a, 10, 20) is True
    assert c.move(a, 15, 25) is True
    assert c.move(a, 20, 30) is True
    assert c.move(a, 25, 35) is False
    assert c.bookings('r') == [(20, 30, a), (30, 40, b)]
    assert c.is_free('r', 10, 20) is True
    assert c.is_free('r', 20, 30) is False
    assert c.move(b, 0, 10) is True
    assert c.bookings('r') == [(0, 10, b), (20, 30, a)]
    assert c.bookings('s') == [(20, 30, other)]
    assert c.cancel(a) is True
    assert c.move(a, 40, 50) is False
    assert c.bookings('r') == [(0, 10, b)]


@guard
def test_invalid_intervals_and_no_mutation(new_calendar):
    c = new_calendar()
    a = c.book('r', -5, 5)
    b = c.book('r', 10, 20)
    assert a is not None and b is not None
    assert c.cancel(b) is True
    for start, end in [(4, 4), (5, 4), (0, -1)]:
        invalid(lambda: c.book('r', start, end))
        invalid(lambda: c.is_free('r', start, end))
        invalid(lambda: c.move(a, start, end))
        invalid(lambda: c.move(b, start, end))
        assert c.bookings('r') == [(-5, 5, a)]
    assert c.cancel(b) is False
    assert c.is_free('r', 10, 20) is True


@guard
def test_returned_list_is_independent(new_calendar):
    c = new_calendar()
    a = c.book('r', 8, 9)
    b = c.book('r', 2, 3)
    assert a is not None and b is not None
    result = c.bookings('r')
    assert result == [(2, 3, b), (8, 9, a)]
    result.clear()
    assert c.bookings('r') == [(2, 3, b), (8, 9, a)]
    result.append((0, 100, a))
    assert c.is_free('r', 3, 8) is True
    assert c.bookings('r') == [(2, 3, b), (8, 9, a)]
