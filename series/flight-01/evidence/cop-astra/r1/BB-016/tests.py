"""Behavioral tests for the room booking calendar."""


def expect_invalid(operation, *args):
    try:
        operation(*args)
    except ValueError:
        return
    except (TypeError, LookupError, RuntimeError, AttributeError) as error:
        raise AssertionError('Expected ValueError') from error
    raise AssertionError('Invalid interval was accepted')


def test_overlap_and_touching_boundaries(new_calendar):
    cal = new_calendar()
    assert cal.bookings('atlas') == []
    assert cal.is_free('atlas', 10, 20) is True
    middle = cal.book('atlas', 10, 20)
    assert middle is not None
    for start, end in [(10, 20), (9, 11), (19, 22), (12, 18), (5, 25),
                       (10, 11), (19, 20), (10, 25), (5, 20)]:
        assert cal.is_free('atlas', start, end) is False
        assert cal.book('atlas', start, end) is None
        assert cal.bookings('atlas') == [(10, 20, middle)]
    assert cal.is_free('atlas', 0, 10) is True
    assert cal.is_free('atlas', 20, 21) is True
    right = cal.book('atlas', 20, 21)
    left = cal.book('atlas', 0, 10)
    assert right is not None and left is not None
    assert len({left, middle, right}) == 3
    assert cal.bookings('atlas') == [(0, 10, left), (10, 20, middle), (20, 21, right)]
    assert cal.is_free('atlas', 20, 21) is False
    assert cal.book('atlas', 1, 2) is None


def test_rooms_and_cancellation(new_calendar):
    cal = new_calendar()
    a = cal.book('atlas', -5, 0)
    assert a is not None
    assert cal.is_free('Atlas', -5, 0) is True
    b = cal.book('Atlas', -5, 0)
    c = cal.book('atlas', 1, 4)
    assert b is not None and c is not None
    assert len({a, b, c}) == 3
    assert cal.bookings('Atlas') == [(-5, 0, b)]
    assert cal.bookings('atlas') == [(-5, 0, a), (1, 4, c)]
    assert cal.cancel(a) is True
    assert cal.cancel(a) is False
    assert cal.move(a, 6, 8) is False
    assert cal.is_free('atlas', -5, 0) is True
    assert cal.is_free('atlas', 6, 8) is True
    assert cal.is_free('Atlas', -5, 0) is False
    assert cal.bookings('atlas') == [(1, 4, c)]
    replacement = cal.book('atlas', -5, 0)
    assert replacement is not None and replacement not in {a, b, c}
    assert cal.cancel(a) is False
    assert cal.bookings('atlas') == [(-5, 0, replacement), (1, 4, c)]
    assert cal.bookings('Atlas') == [(-5, 0, b)]


def test_inactive_ids_and_lifetime_uniqueness(new_calendar):
    cal = new_calendar()
    assert cal.cancel('unknown') is False
    assert cal.move('unknown', 3, 6) is False
    assert cal.bookings('atlas') == []
    used = set()
    for _ in range(5):
        key = cal.book('atlas', 3, 6)
        assert key is not None and key not in used
        used.add(key)
        assert cal.cancel(key) is True
        assert cal.bookings('atlas') == []
        assert cal.is_free('atlas', 3, 6) is True


def test_move_ignores_self_and_other_rooms(new_calendar):
    cal = new_calendar()
    a = cal.book('a', 2, 7)
    b = cal.book('a', 10, 12)
    other = cal.book('b', 12, 18)
    assert a is not None and b is not None and other is not None
    assert cal.move(a, 2, 7) is True
    assert cal.move(a, 4, 10) is True
    assert cal.bookings('a') == [(4, 10, a), (10, 12, b)]
    assert cal.is_free('a', 2, 4) is True
    assert cal.is_free('a', 8, 9) is False
    assert cal.move(a, 12, 18) is True
    assert cal.bookings('a') == [(10, 12, b), (12, 18, a)]
    assert cal.bookings('b') == [(12, 18, other)]
    assert cal.is_free('a', 4, 10) is True
    assert cal.book('a', 15, 16) is None
    assert cal.book('a', 4, 10) is not None
    assert cal.cancel(a) is True
    assert cal.is_free('a', 12, 18) is True
    assert cal.is_free('b', 12, 18) is False
    assert cal.move(b, 12, 18) is True


def test_failed_move_is_atomic(new_calendar):
    cal = new_calendar()
    first = cal.book('a', 1, 5)
    last = cal.book('a', 20, 30)
    moving = cal.book('a', 8, 10)
    assert first is not None and last is not None and moving is not None
    original = [(1, 5, first), (8, 10, moving), (20, 30, last)]
    for start, end in [(4, 9), (9, 21), (21, 22), (20, 30), (0, 31), (15, 35)]:
        assert cal.move(moving, start, end) is False
        assert cal.bookings('a') == original
        assert cal.is_free('a', 8, 10) is False
        assert cal.is_free('a', 10, 20) is True
        assert cal.is_free('a', 5, 8) is True
    assert cal.move(moving, 5, 20) is True
    assert cal.bookings('a') == [(1, 5, first), (5, 20, moving), (20, 30, last)]
    assert cal.move(moving, 6, 7) is True
    assert cal.is_free('a', 7, 20) is True


def test_bookings_are_independent_lists(new_calendar):
    cal = new_calendar()
    late = cal.book('a', 20, 25)
    early = cal.book('a', -8, -3)
    assert late is not None and early is not None
    expected = [(-8, -3, early), (20, 25, late)]
    saved = cal.bookings('a')
    assert saved == expected
    copy = cal.bookings('a')
    assert copy is not saved and copy == expected
    copy.clear()
    assert cal.bookings('a') == expected
    assert cal.cancel(early) is True
    assert cal.move(late, 0, 1) is True
    assert saved == expected
    assert cal.bookings('a') == [(0, 1, late)]


def test_validation_precedes_lookup_and_preserves_state(new_calendar):
    cal = new_calendar()
    active = cal.book('a', 0, 10)
    cancelled = cal.book('a', 11, 12)
    assert active is not None and cancelled is not None
    assert cal.cancel(cancelled) is True
    for start, end in [(3, 3), (8, 2), (16, 16), (20, 15)]:
        expect_invalid(cal.book, 'a', start, end)
        expect_invalid(cal.is_free, 'a', start, end)
        expect_invalid(cal.move, active, start, end)
        expect_invalid(cal.move, cancelled, start, end)
        expect_invalid(cal.move, 'unknown', start, end)
        expect_invalid(cal.is_free, 'empty', start, end)
        expect_invalid(cal.book, 'empty', start, end)
        assert cal.bookings('empty') == []
        assert cal.bookings('a') == [(0, 10, active)]
        assert cal.is_free('a', 0, 10) is False
        assert cal.is_free('a', 10, 21) is True
    assert cal.move(active, 11, 12) is True
    assert cal.cancel(active) is True
