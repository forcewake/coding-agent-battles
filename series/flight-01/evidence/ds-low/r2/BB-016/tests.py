"""Behavioural tests for the booking calendar contract."""


def expect_value_error(action):
    try:
        action()
    except ValueError:
        return
    except Exception:
        raise AssertionError("expected ValueError")
    raise AssertionError("expected ValueError")


def test_booking_tokens_are_unique_hashable_and_never_reused(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("r", 0, 10)
        second = cal.book("r", 10, 20)
        third = cal.book("s", 0, 10)
        assert first is not None
        assert second is not None
        assert third is not None
        seen = {first, second, third}
        assert len(seen) == 3
        assert cal.cancel(first) is True
        fourth = cal.book("r", 0, 10)
        assert fourth is not None
        assert fourth != first
        seen.add(fourth)
        assert len(seen) == 4
        assert cal.cancel(second) is True
        assert cal.cancel(third) is True
        assert cal.cancel(fourth) is True
        fifth = cal.book("r", 0, 10)
        sixth = cal.book("r", 10, 20)
        assert fifth is not None
        assert sixth is not None
        seen.add(fifth)
        seen.add(sixth)
        assert len(seen) == 6
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected exception")


def test_half_open_intervals_adjacency_overlap_and_rooms(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("r", 10, 20)
        b = cal.book("r", 20, 30)
        c = cal.book("r", 0, 10)
        d = cal.book("r", 30, 31)
        e = cal.book("r", -10, 0)
        assert a is not None
        assert b is not None
        assert c is not None
        assert d is not None
        assert e is not None
        assert cal.book("r", 15, 25) is None
        assert cal.book("r", 10, 20) is None
        assert cal.book("r", 12, 18) is None
        assert cal.book("r", 5, 15) is None
        assert cal.book("r", 9, 11) is None
        assert cal.book("r", 20, 30) is None
        assert cal.book("r", 25, 35) is None
        assert cal.book("r", 29, 31) is None
        assert cal.book("r", -1, 1) is None
        f = cal.book("r", 31, 32)
        assert f is not None
        other = cal.book("other", 10, 20)
        assert other is not None
        assert cal.book("other", 20, 30) is not None
        assert cal.book("other", 19, 21) is None
        assert cal.bookings("r") == [
            (-10, 0, e),
            (0, 10, c),
            (10, 20, a),
            (20, 30, b),
            (30, 31, d),
            (31, 32, f),
        ]
        assert cal.is_free("r", 32, 40)
        assert cal.is_free("r", -20, -10)
        assert not cal.is_free("r", 10, 20)
        assert not cal.is_free("r", 19, 20)
        assert not cal.is_free("r", 20, 21)
        assert cal.is_free("free-room", 10, 20)
        large_start = 10 ** 15
        large = cal.book("large", large_start, large_start + 10)
        assert large is not None
        assert cal.book("large", large_start + 5, large_start + 15) is None
        assert cal.book("large", large_start + 10, large_start + 20) is not None
        assert cal.is_free("large", large_start + 20, large_start + 30)
        assert not cal.is_free("large", large_start + 19, large_start + 20)
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected exception")


def test_rooms_are_independent_and_cancel_is_idempotent(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("a", 0, 10)
        b = cal.book("b", 0, 10)
        c = cal.book("a", 10, 20)
        d = cal.book("b", 10, 20)
        assert a is not None and b is not None and c is not None and d is not None
        assert cal.bookings("a") == [(0, 10, a), (10, 20, c)]
        assert cal.bookings("b") == [(0, 10, b), (10, 20, d)]
        assert cal.bookings("c") == []
        assert not cal.is_free("a", 0, 10)
        assert not cal.is_free("b", 0, 10)
        assert cal.is_free("c", 0, 10)
        assert cal.book("b", 0, 5) is None
        token = object()
        assert cal.cancel(token) is False
        assert cal.cancel(a) is True
        assert cal.cancel(a) is False
        assert cal.is_free("a", 0, 10)
        assert cal.bookings("a") == [(10, 20, c)]
        assert cal.bookings("b") == [(0, 10, b), (10, 20, d)]
        replacement = cal.book("a", 0, 10)
        assert replacement is not None
        assert replacement != a
        assert cal.bookings("a") == [(0, 10, replacement), (10, 20, c)]
        assert cal.cancel(b) is True
        assert cal.is_free("b", 0, 10)
        assert not cal.is_free("b", 10, 20)
        assert cal.bookings("b") == [(10, 20, d)]
        assert cal.cancel(c) is True
        assert cal.cancel(c) is False
        assert cal.bookings("a") == [(0, 10, replacement)]
        assert cal.cancel(d) is True
        assert cal.bookings("b") == []
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected exception")


def test_bookings_ordering_and_returned_list_is_a_copy(new_calendar):
    try:
        cal = new_calendar()
        first = cal.book("r", 30, 40)
        second = cal.book("r", 10, 20)
        third = cal.book("r", 20, 30)
        other = cal.book("o", 15, 16)
        assert first is not None and second is not None
        assert third is not None and other is not None
        expected = [(10, 20, second), (20, 30, third), (30, 40, first)]
        assert cal.bookings("r") == expected
        listing = cal.bookings("r")
        assert listing == expected
        listing.pop()
        listing.append((0, 1, None))
        assert cal.bookings("r") == expected
        assert cal.move(third, 5, 8) is True
        expected_two = [(5, 8, third), (10, 20, second), (30, 40, first)]
        assert cal.bookings("r") == expected_two
        assert cal.move(second, 20, 30) is True
        expected_three = [(5, 8, third), (20, 30, second), (30, 40, first)]
        assert cal.bookings("r") == expected_three
        assert cal.bookings("o") == [(15, 16, other)]
        assert cal.move(first, 0, 5) is True
        assert cal.bookings("r") == [
            (0, 5, first),
            (5, 8, third),
            (20, 30, second),
        ]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected exception")


def test_move_may_overlap_itself_and_failed_move_changes_nothing(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("r", 10, 20)
        b = cal.book("r", 30, 40)
        c = cal.book("s", 10, 20)
        assert a is not None and b is not None and c is not None
        assert cal.move(a, 5, 15) is True
        assert cal.bookings("r") == [(5, 15, a), (30, 40, b)]
        assert cal.move(a, 0, 25) is True
        assert cal.bookings("r") == [(0, 25, a), (30, 40, b)]
        assert cal.move(a, 0, 25) is True
        assert cal.move(a, 25, 30) is True
        assert cal.bookings("r") == [(25, 30, a), (30, 40, b)]
        assert cal.move(a, 29, 35) is False
        assert cal.move(a, 30, 40) is False
        assert cal.move(a, 25, 45) is False
        assert cal.move(a, 32, 35) is False
        assert cal.move(a, 35, 45) is False
        assert cal.move(a, 25, 31) is False
        assert cal.move(b, 25, 30) is False
        assert cal.bookings("r") == [(25, 30, a), (30, 40, b)]
        assert not cal.is_free("r", 25, 30)
        assert not cal.is_free("r", 30, 40)
        assert cal.move(a, 10, 20) is True
        assert cal.bookings("r") == [(10, 20, a), (30, 40, b)]
        assert cal.bookings("s") == [(10, 20, c)]
        assert cal.move(c, 10, 21) is True
        assert cal.bookings("s") == [(10, 21, c)]
        assert cal.bookings("r") == [(10, 20, a), (30, 40, b)]
        assert cal.move(b, 20, 30) is True
        assert cal.bookings("r") == [(10, 20, a), (20, 30, b)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected exception")


def test_move_inactive_or_cancelled_booking_is_rejected(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("r", 10, 20)
        b = cal.book("r", 20, 30)
        assert a is not None and b is not None
        assert cal.move(a, 5, 15) is True
        assert cal.cancel(a) is True
        assert cal.move(a, 0, 5) is False
        assert cal.is_free("r", 0, 5)
        assert cal.bookings("r") == [(20, 30, b)]
        ghost = object()
        assert cal.move(ghost, 0, 5) is False
        assert cal.cancel(ghost) is False
        assert cal.is_free("r", 0, 5)
        assert cal.bookings("r") == [(20, 30, b)]
        assert cal.move(b, 0, 10) is True
        assert cal.bookings("r") == [(0, 10, b)]
        assert cal.is_free("r", 20, 30)
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected exception")


def test_invalid_intervals_raise_and_leave_state_unchanged(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("r", 10, 20)
        b = cal.book("r", 30, 40)
        assert a is not None and b is not None
        expect_value_error(lambda: cal.book("r", 5, 5))
        expect_value_error(lambda: cal.book("r", 6, 5))
        expect_value_error(lambda: cal.book("r", 15, 11))
        expect_value_error(lambda: cal.book("empty", 0, 0))
        expect_value_error(lambda: cal.book("empty", 3, 2))
        expect_value_error(lambda: cal.is_free("r", 5, 5))
        expect_value_error(lambda: cal.is_free("r", 6, 5))
        expect_value_error(lambda: cal.is_free("empty", 0, 0))
        expect_value_error(lambda: cal.is_free("empty", -1, -1))
        expect_value_error(lambda: cal.move(a, 15, 15))
        expect_value_error(lambda: cal.move(a, 20, 10))
        expect_value_error(lambda: cal.move(a, 35, 32))
        expect_value_error(lambda: cal.move(b, 35, 35))
        ghost = object()
        expect_value_error(lambda: cal.move(ghost, 0, 0))
        expect_value_error(lambda: cal.move(ghost, 2, 1))
        assert cal.bookings("r") == [(10, 20, a), (30, 40, b)]
        assert cal.bookings("empty") == []
        assert cal.is_free("empty", 0, 10)
        assert not cal.is_free("r", 10, 20)
        assert not cal.is_free("r", 30, 40)
        extra = cal.book("r", 0, 10)
        assert extra is not None
        assert cal.bookings("r") == [(0, 10, extra), (10, 20, a), (30, 40, b)]
        assert cal.move(a, 20, 30) is True
        assert cal.bookings("r") == [(0, 10, extra), (20, 30, a), (30, 40, b)]
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected exception")


def test_is_free_boundaries_cancellation_and_move(new_calendar):
    try:
        cal = new_calendar()
        a = cal.book("r", 10, 20)
        assert a is not None
        assert cal.is_free("r", 20, 30)
        assert cal.is_free("r", 0, 10)
        assert cal.is_free("r", 9, 10)
        assert cal.is_free("r", 20, 21)
        assert cal.is_free("other", 10, 20)
        assert not cal.is_free("r", 10, 20)
        assert not cal.is_free("r", 10, 11)
        assert not cal.is_free("r", 19, 20)
        assert not cal.is_free("r", 19, 21)
        assert not cal.is_free("r", 9, 11)
        assert not cal.is_free("r", 9, 21)
        b = cal.book("r", 20, 30)
        assert b is not None
        assert not cal.is_free("r", 10, 30)
        assert cal.is_free("r", 0, 10)
        assert cal.is_free("r", 30, 40)
        assert not cal.is_free("r", 29, 31)
        assert cal.cancel(a) is True
        assert cal.is_free("r", 10, 20)
        assert not cal.is_free("r", 20, 30)
        assert cal.move(b, 10, 20) is True
        assert not cal.is_free("r", 10, 20)
        assert cal.is_free("r", 20, 30)
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("unexpected exception")
