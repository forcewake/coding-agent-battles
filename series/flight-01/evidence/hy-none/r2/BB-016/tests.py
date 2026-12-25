"""Contract tests for a room booking calendar."""


def test_half_open_touching_bookings(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 10, 20)
    assert a is not None
    b = cal.book("atlas", 20, 30)
    assert b is not None
    c = cal.book("atlas", 0, 10)
    assert c is not None
    assert a != b and b != c and a != c
    assert cal.is_free("atlas", 30, 40)
    assert not cal.is_free("atlas", 9, 11)
    assert not cal.is_free("atlas", 19, 21)
    assert not cal.is_free("atlas", 10, 11)
    assert not cal.is_free("atlas", 29, 31)


def test_overlap_shapes(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 10, 20)
    assert a is not None
    assert cal.book("atlas", 10, 11) is None
    assert cal.book("atlas", 19, 20) is None
    assert cal.book("atlas", 12, 15) is None
    assert cal.book("atlas", 9, 21) is None
    lo = cal.book("atlas", 5, 10)
    hi = cal.book("atlas", 20, 25)
    assert lo is not None and hi is not None
    assert cal.is_free("atlas", 0, 5)
    assert cal.is_free("atlas", 25, 30)
    assert not cal.is_free("atlas", 4, 6)
    assert not cal.is_free("atlas", 9, 21)
    assert not cal.is_free("atlas", 24, 26)
    assert cal.bookings("atlas") == [(5, 10, lo), (10, 20, a), (20, 25, hi)]


def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 10, 20)
    b = cal.book("orion", 10, 20)
    assert a is not None and b is not None
    assert a != b
    c = cal.book("atlas", 15, 25)
    assert c is None
    d = cal.book("orion", 15, 25)
    assert d is None
    e = cal.book("lyra", 10, 20)
    assert e is not None
    assert e != a and e != b
    assert cal.is_free("lyra", 0, 10)
    assert not cal.is_free("atlas", 15, 16)
    assert not cal.is_free("orion", 15, 16)
    assert cal.bookings("atlas") == [(10, 20, a)]
    assert cal.bookings("orion") == [(10, 20, b)]
    assert cal.bookings("lyra") == [(10, 20, e)]
    assert cal.bookings("vacant") == []


def test_cancel_frees_interval_and_is_idempotent(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 10, 20)
    assert a is not None
    assert cal.cancel(a) is True
    assert cal.cancel(a) is False
    assert cal.cancel(a) is False
    assert cal.is_free("atlas", 10, 20)
    assert cal.bookings("atlas") == []
    b = cal.book("atlas", 10, 20)
    assert b is not None
    assert b != a
    assert cal.bookings("atlas") == [(10, 20, b)]


def test_ids_are_unique_and_never_reused(new_calendar):
    cal = new_calendar()
    ids = []
    for i in range(6):
        bid = cal.book("atlas", i * 10, i * 10 + 5)
        assert bid is not None
        ids.append(bid)
    for i in range(6):
        assert ids.count(ids[i]) == 1
    for bid in ids:
        assert cal.cancel(bid) is True
    for i in range(4):
        bid = cal.book("atlas", i * 10, i * 10 + 5)
        assert bid is not None
        for old in ids:
            assert bid != old
        assert bid not in ids[:i]
        ids.append(bid)


def test_bookings_shape_order_and_freshness(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 50, 60)
    b = cal.book("atlas", 10, 20)
    assert a is not None and b is not None
    z = cal.book("atlas", 30, 40)
    assert z is not None
    other = cal.book("orion", 0, 5)
    assert other is not None
    assert cal.cancel(z) is True
    expected = [(10, 20, b), (50, 60, a)]
    got = cal.bookings("atlas")
    assert isinstance(got, list)
    assert got == expected
    got.clear()
    got.append((1, 2, 3))
    assert cal.bookings("atlas") == expected
    assert cal.bookings("orion") == [(0, 5, other)]
    assert isinstance(cal.bookings("nobody"), list)
    assert cal.bookings("nobody") == []


def test_invalid_book_intervals(new_calendar):
    cal = new_calendar()
    for start, end in [(5, 5), (6, 4), (0, 0), (-5, -5), (-1, -10), (100, 100)]:
        raised = False
        try:
            cal.book("atlas", start, end)
        except ValueError:
            raised = True
        assert raised
    assert cal.bookings("atlas") == []
    a = cal.book("atlas", 10, 20)
    assert a is not None
    before = cal.bookings("atlas")
    for start, end in [(10, 10), (15, 12), (19, 19), (0, 0), (-1, -2)]:
        raised = False
        try:
            cal.book("atlas", start, end)
        except ValueError:
            raised = True
        assert raised
    assert cal.bookings("atlas") == before


def test_invalid_is_free_intervals(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 10, 20)
    assert a is not None
    for room in ("atlas", "empty"):
        for start, end in [(10, 10), (20, 10), (0, 0), (-3, -5)]:
            raised = False
            try:
                cal.is_free(room, start, end)
            except ValueError:
                raised = True
            assert raised
    assert cal.bookings("atlas") == [(10, 20, a)]


def test_invalid_move_intervals(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 10, 20)
    b = cal.book("atlas", 30, 40)
    assert a is not None and b is not None
    before = cal.bookings("atlas")
    for start, end in [(15, 15), (20, 10), (5, 5), (15, 12), (35, 31), (-1, -1)]:
        raised = False
        try:
            cal.move(a, start, end)
        except ValueError:
            raised = True
        assert raised
    assert cal.bookings("atlas") == before
    cancelled = cal.book("orion", 0, 5)
    assert cancelled is not None
    assert cal.cancel(cancelled) is True
    raised = False
    try:
        cal.move(cancelled, 7, 7)
    except ValueError:
        raised = True
    assert raised
    assert cal.bookings("orion") == []
    assert cal.bookings("atlas") == before


def test_move_to_disjoint_and_adjacent_slots(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 10, 20)
    b = cal.book("atlas", 30, 40)
    assert a is not None and b is not None
    assert cal.move(a, 20, 30) is True
    assert cal.bookings("atlas") == [(20, 30, a), (30, 40, b)]
    assert cal.move(b, 0, 10) is True
    assert cal.bookings("atlas") == [(0, 10, b), (20, 30, a)]
    assert cal.move(a, 10, 20) is True
    assert cal.bookings("atlas") == [(0, 10, b), (10, 20, a)]
    assert not cal.is_free("atlas", 5, 15)
    assert cal.is_free("atlas", 20, 100)


def test_move_may_overlap_its_old_interval(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 10, 30)
    assert a is not None
    assert cal.move(a, 15, 25) is True
    assert cal.bookings("atlas") == [(15, 25, a)]
    assert cal.move(a, 5, 35) is True
    assert cal.bookings("atlas") == [(5, 35, a)]
    assert cal.move(a, 10, 30) is True
    assert cal.bookings("atlas") == [(10, 30, a)]
    assert cal.move(a, 100, 110) is True
    assert cal.bookings("atlas") == [(100, 110, a)]
    assert cal.is_free("atlas", 10, 30)
    assert not cal.is_free("atlas", 100, 110)


def test_move_conflict_changes_nothing(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 10, 20)
    b = cal.book("atlas", 20, 30)
    c = cal.book("atlas", 40, 50)
    assert a is not None and b is not None and c is not None
    before = cal.bookings("atlas")
    assert cal.move(a, 15, 25) is False
    assert cal.move(a, 20, 30) is False
    assert cal.move(a, 0, 25) is False
    assert cal.move(b, 10, 20) is False
    assert cal.move(b, 15, 35) is False
    assert cal.move(c, 25, 45) is False
    assert cal.move(c, 0, 100) is False
    assert cal.bookings("atlas") == before
    assert cal.is_free("atlas", 30, 40)


def test_move_to_same_interval(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 10, 20)
    assert a is not None
    assert cal.move(a, 10, 20) is True
    assert cal.bookings("atlas") == [(10, 20, a)]


def test_move_inactive_booking(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 10, 20)
    assert a is not None
    assert cal.cancel(a) is True
    assert cal.move(a, 50, 60) is False
    assert cal.move(a, 10, 20) is False
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 50, 60)
    b = cal.book("atlas", 50, 60)
    assert b is not None and b != a
    assert cal.bookings("atlas") == [(50, 60, b)]


def test_move_keeps_room_and_room_isolation(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 10, 20)
    b = cal.book("orion", 10, 20)
    assert a is not None and b is not None
    assert cal.move(a, 100, 120) is True
    assert cal.bookings("atlas") == [(100, 120, a)]
    assert cal.bookings("orion") == [(10, 20, b)]
    assert cal.is_free("atlas", 10, 20)
    assert not cal.is_free("orion", 10, 20)
    c = cal.book("atlas", 10, 20)
    assert c is not None
    assert cal.move(b, 100, 120) is True
    assert cal.bookings("orion") == [(100, 120, b)]
    assert cal.bookings("atlas") == [(10, 20, c), (100, 120, a)]


def test_cancel_targets_only_one_booking(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 0, 10)
    b = cal.book("atlas", 10, 20)
    c = cal.book("orion", 5, 25)
    assert a is not None and b is not None and c is not None
    assert cal.cancel(b) is True
    assert cal.bookings("atlas") == [(0, 10, a)]
    assert cal.bookings("orion") == [(5, 25, c)]
    assert cal.move(b, 30, 40) is False
    assert cal.bookings("atlas") == [(0, 10, a)]
    assert cal.bookings("orion") == [(5, 25, c)]


def test_negative_and_large_times(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", -1000000000, -999999990)
    b = cal.book("atlas", 999999990, 1000000000)
    assert a is not None and b is not None
    assert cal.is_free("atlas", -999999990, 999999990)
    assert not cal.is_free("atlas", -1000000001, -999999989)
    assert cal.move(a, -999999990, 0) is True
    assert cal.bookings("atlas") == [(-999999990, 0, a), (999999990, 1000000000, b)]
