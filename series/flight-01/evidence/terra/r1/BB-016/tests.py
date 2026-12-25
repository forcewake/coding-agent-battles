"""Behavioral contract tests for the booking calendar."""


def test_calendar_contract(new_calendar):
    try:
        c = new_calendar()
        a = c.book('A', 10, 20)
        assert a is not None
        b = c.book('A', 20, 30)
        assert b is not None and b != a
        d = c.book('A', 0, 10)
        assert d is not None and d != a and d != b
        x = c.book('B', 10, 20)
        assert x is not None and x not in (a, b, d)
        for start, end in [(9, 11), (11, 12), (19, 21), (5, 35), (10, 20), (29, 31)]:
            assert not c.is_free('A', start, end)
            assert c.book('A', start, end) is None
        assert c.is_free('A', 30, 40)
        assert c.is_free('B', 20, 30)
        assert c.is_free('C', 10, 20)
        assert c.bookings('A') == [(0, 10, d), (10, 20, a), (20, 30, b)]
        listing = c.bookings('A')
        listing.clear()
        assert c.bookings('A') == [(0, 10, d), (10, 20, a), (20, 30, b)]
        assert c.move(a, 10, 20) is True
        assert c.move(a, 11, 19) is True
        assert c.move(a, 19, 21) is False
        assert c.bookings('A') == [(0, 10, d), (11, 19, a), (20, 30, b)]
        assert c.move(a, 30, 40) is True
        assert c.bookings('A') == [(0, 10, d), (20, 30, b), (30, 40, a)]
        assert c.is_free('A', 10, 20)
        assert c.cancel(b) is True
        assert c.cancel(b) is False
        assert c.move(b, 40, 50) is False
        assert c.is_free('A', 20, 30)
        replacement = c.book('A', 20, 30)
        assert replacement is not None and replacement not in (a, b, d, x)
        assert c.cancel(b) is False
        assert c.bookings('B') == [(10, 20, x)]
        before_a = c.bookings('A')
        before_b = c.bookings('B')
        for start, end in [(4, 4), (5, 4)]:
            for method, args in [(c.book, ('A', start, end)), (c.is_free, ('A', start, end)),
                                 (c.move, (a, start, end)), (c.move, (b, start, end))]:
                raised = False
                try:
                    method(*args)
                except ValueError:
                    raised = True
                assert raised
                assert c.bookings('A') == before_a and c.bookings('B') == before_b
        assert c.cancel(x) is True
        assert c.bookings('B') == []
        assert c.is_free('B', 10, 20)
    except Exception:
        assert False
