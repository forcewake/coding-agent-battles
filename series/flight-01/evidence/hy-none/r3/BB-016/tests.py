"""Contract tests for the booking calendar."""


def _expect_value_error(call, *args):
    try:
        call(*args)
    except ValueError:
        return
    except Exception:
        raise AssertionError("expected ValueError")
    raise AssertionError("expected ValueError")


def _book(cal, room, start, end):
    bid = cal.book(room, start, end)
    assert bid is not None
    return bid


_UNKNOWN = ("sentinel-id", 987654321)
_OTHER_UNKNOWN = ("sentinel-id", 123456789)


def test_single_booking_and_bookings(new_calendar):
    cal = new_calendar()
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 10) is True
    bid = _book(cal, "atlas", 3, 7)
    assert cal.bookings("atlas") == [(3, 7, bid)]
    assert cal.is_free("atlas", 0, 3) is True
    assert cal.is_free("atlas", 7, 10) is True
    assert cal.is_free("atlas", 2, 8) is False
    assert cal.is_free("atlas", 3, 7) is False
    assert cal.bookings("other") == []


def test_adjacent_bookings_are_allowed(new_calendar):
    cal = new_calendar()
    a = _book(cal, "r", 0, 5)
    b = _book(cal, "r", 5, 10)
    c = _book(cal, "r", -3, 0)
    d = _book(cal, "r", 10, 15)
    assert len({a, b, c, d}) == 4
    assert cal.bookings("r") == [(-3, 0, c), (0, 5, a), (5, 10, b), (10, 15, d)]
    assert cal.is_free("r", -3, 15) is False
    assert cal.is_free("r", 15, 20) is True
    assert cal.is_free("r", -10, -3) is True


def test_every_overlap_shape_is_refused(new_calendar):
    cal = new_calendar()
    a = _book(cal, "r", 10, 20)
    overlapping = [(10, 20), (9, 11), (19, 21), (12, 15), (0, 30),
                   (10, 11), (19, 20)]
    for start, end in overlapping:
        assert cal.book("r", start, end) is None
        assert cal.is_free("r", start, end) is False
    disjoint = [(-10, 0), (0, 10), (20, 30), (30, 40)]
    for start, end in disjoint:
        assert cal.is_free("r", start, end) is True
    bids = [_book(cal, "r", start, end) for start, end in disjoint]
    assert cal.bookings("r") == sorted(
        [(-10, 0, bids[0]), (0, 10, bids[1]), (10, 20, a),
         (20, 30, bids[2]), (30, 40, bids[3])]
    )


def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    a = _book(cal, "x", 5, 10)
    b = _book(cal, "y", 5, 10)
    c = _book(cal, "", 5, 10)
    assert len({a, b, c}) == 3
    assert cal.bookings("x") == [(5, 10, a)]
    assert cal.bookings("y") == [(5, 10, b)]
    assert cal.bookings("") == [(5, 10, c)]
    assert cal.cancel(a) is True
    assert cal.bookings("x") == []
    assert cal.bookings("y") == [(5, 10, b)]
    assert cal.bookings("") == [(5, 10, c)]
    assert cal.move(b, 0, 3) is True
    assert cal.bookings("y") == [(0, 3, b)]
    assert cal.bookings("") == [(5, 10, c)]


def test_cancel_only_cancels_active_bookings(new_calendar):
    cal = new_calendar()
    a = _book(cal, "r", 0, 4)
    b = _book(cal, "r", 6, 10)
    assert cal.cancel(a) is True
    assert cal.cancel(a) is False
    assert cal.cancel("not-an-id") is False
    assert cal.cancel(_UNKNOWN) is False
    assert cal.cancel(_OTHER_UNKNOWN) is False
    assert cal.bookings("r") == [(6, 10, b)]
    assert cal.is_free("r", 0, 4) is True
    assert cal.is_free("r", 0, 10) is False
    c = _book(cal, "r", 0, 4)
    assert c not in (a, b)
    assert cal.bookings("r") == [(0, 4, c), (6, 10, b)]
    assert cal.cancel(b) is True
    assert cal.cancel(b) is False


def test_cancelled_bookings_are_forgotten(new_calendar):
    cal = new_calendar()
    a = _book(cal, "r", 0, 10)
    assert cal.cancel(a) is True
    assert cal.move(a, 20, 30) is False
    assert cal.bookings("r") == []
    assert cal.is_free("r", 0, 10) is True
    assert cal.cancel(a) is False
    assert cal.move(a, 0, 10) is False
    b = _book(cal, "r", 0, 10)
    assert b != a
    assert cal.bookings("r") == [(0, 10, b)]


def test_move_within_and_around_own_interval(new_calendar):
    cal = new_calendar()
    a = _book(cal, "r", 0, 10)
    other = _book(cal, "r", 20, 30)
    assert cal.move(a, 2, 12) is True
    assert cal.bookings("r") == [(2, 12, a), (20, 30, other)]
    assert cal.move(a, 2, 12) is True
    assert cal.bookings("r") == [(2, 12, a), (20, 30, other)]
    assert cal.move(a, 12, 20) is True
    assert cal.bookings("r") == [(12, 20, a), (20, 30, other)]
    assert cal.is_free("r", 0, 12) is True
    assert cal.is_free("r", 12, 30) is False
    assert cal.cancel(a) is True
    assert cal.bookings("r") == [(20, 30, other)]


def test_move_conflicts_and_inactive_ids_change_nothing(new_calendar):
    cal = new_calendar()
    a = _book(cal, "r", 0, 10)
    b = _book(cal, "r", 20, 30)
    assert cal.move(a, 15, 25) is False
    assert cal.move(a, 25, 35) is False
    assert cal.move(a, 5, 25) is False
    assert cal.move(a, 0, 40) is False
    assert cal.move(_UNKNOWN, 40, 50) is False
    assert cal.move(_OTHER_UNKNOWN, 40, 50) is False
    assert cal.bookings("r") == [(0, 10, a), (20, 30, b)]
    assert cal.is_free("r", 10, 20) is True
    assert cal.is_free("r", 30, 40) is True
    assert cal.cancel(a) is True
    assert cal.move(a, 40, 50) is False
    assert cal.bookings("r") == [(20, 30, b)]
    assert cal.is_free("r", 40, 50) is True


def test_invalid_intervals_raise_before_any_effect(new_calendar):
    cal = new_calendar()
    _expect_value_error(cal.book, "r", 5, 5)
    _expect_value_error(cal.book, "r", 10, 5)
    assert cal.bookings("r") == []
    assert cal.is_free("r", 0, 100) is True

    a = _book(cal, "r", 0, 10)
    _expect_value_error(cal.book, "r", 3, 3)
    _expect_value_error(cal.is_free, "r", 3, 3)
    _expect_value_error(cal.is_free, "r", 8, 2)
    _expect_value_error(cal.move, a, 5, 5)
    _expect_value_error(cal.move, a, 20, 10)
    _expect_value_error(cal.move, _UNKNOWN, 20, 10)
    _expect_value_error(cal.move, _UNKNOWN, 5, 5)
    assert cal.bookings("r") == [(0, 10, a)]
    assert cal.is_free("r", 10, 20) is True

    assert cal.cancel(a) is True
    _expect_value_error(cal.move, a, 4, 4)
    _expect_value_error(cal.book, "r", 4, 4)


def test_bookings_returns_an_independent_sorted_list(new_calendar):
    cal = new_calendar()
    a = _book(cal, "r", 100, 110)
    b = _book(cal, "r", 0, 10)
    c = _book(cal, "r", 20, 30)
    assert cal.bookings("r") == [(0, 10, b), (20, 30, c), (100, 110, a)]
    got = cal.bookings("r")
    got.clear()
    got.append((999, 1000, "fake"))
    assert cal.bookings("r") == [(0, 10, b), (20, 30, c), (100, 110, a)]
    assert cal.cancel(c) is True
    assert cal.bookings("r") == [(0, 10, b), (100, 110, a)]


def test_ids_are_unique_and_hashable_across_reuse(new_calendar):
    cal = new_calendar()
    seen = set()
    for i in range(20):
        bid = _book(cal, "r", i * 10, i * 10 + 5)
        assert bid not in seen
        seen.add(bid)
        assert cal.cancel(bid) is True
        assert cal.cancel(bid) is False
    assert len(seen) == 20
    assert cal.bookings("r") == []
    assert cal.is_free("r", 0, 200) is True


def test_negative_and_large_times(new_calendar):
    cal = new_calendar()
    a = _book(cal, "r", -10**12, 0)
    b = _book(cal, "r", 0, 10**12)
    assert cal.book("r", -1, 1) is None
    assert cal.is_free("r", -10**12, 10**12) is False
    assert cal.move(a, -10**12 - 5, -5) is True
    assert cal.bookings("r") == [(-10**12 - 5, -5, a), (0, 10**12, b)]
    assert cal.cancel(b) is True
    assert cal.bookings("r") == [(-10**12 - 5, -5, a)]
