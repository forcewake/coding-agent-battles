"""Behavioural tests for the booking calendar contract."""


def safe(fn, *args):
    try:
        return fn(*args)
    except Exception:
        raise AssertionError("unexpected exception")


def expect_value_error(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    except Exception:
        raise AssertionError("wrong exception")
    raise AssertionError("expected ValueError")


def test_half_open_back_to_back(new_calendar):
    cal = new_calendar()
    first = safe(cal.book, "atlas", 9, 10)
    second = safe(cal.book, "atlas", 10, 11)
    assert first is not None and second is not None and first != second
    assert safe(cal.bookings, "atlas") == [(9, 10, first), (10, 11, second)]
    assert safe(cal.is_free, "atlas", 0, 9) is True
    assert safe(cal.is_free, "atlas", 9, 10) is False
    assert safe(cal.is_free, "atlas", 10, 11) is False
    assert safe(cal.is_free, "atlas", 11, 12) is True
    assert safe(cal.is_free, "atlas", 9, 11) is False


def test_overlap_shapes(new_calendar):
    cal = new_calendar()
    mid = safe(cal.book, "r", 10, 20)
    assert mid is not None
    assert safe(cal.book, "r", 0, 10) is not None
    assert safe(cal.book, "r", 20, 30) is not None
    for start, end in [(5, 15), (15, 25), (12, 18), (0, 30), (10, 11), (19, 20), (9, 21)]:
        assert safe(cal.book, "r", start, end) is None
    assert safe(cal.is_free, "r", -5, 0) is True
    assert safe(cal.is_free, "r", 0, 10) is False
    assert safe(cal.is_free, "r", 30, 40) is True
    assert len(safe(cal.bookings, "r")) == 3


def test_rooms_do_not_interfere(new_calendar):
    cal = new_calendar()
    a = safe(cal.book, "a", 10, 20)
    b = safe(cal.book, "b", 10, 20)
    c = safe(cal.book, "c", 10, 20)
    assert a is not None and b is not None and c is not None
    assert len({a, b, c}) == 3
    assert safe(cal.bookings, "a") == [(10, 20, a)]
    assert safe(cal.bookings, "b") == [(10, 20, b)]
    assert safe(cal.bookings, "c") == [(10, 20, c)]
    assert safe(cal.bookings, "empty") == []
    assert safe(cal.cancel, a) is True
    assert safe(cal.bookings, "a") == []
    assert safe(cal.is_free, "a", 10, 20) is True
    assert safe(cal.is_free, "b", 10, 20) is False


def test_cancel_frees_and_ids_not_reused(new_calendar):
    cal = new_calendar()
    old = safe(cal.book, "r", 0, 10)
    assert old is not None
    assert safe(cal.cancel, old) is True
    assert safe(cal.cancel, old) is False
    assert safe(cal.bookings, "r") == []
    assert safe(cal.is_free, "r", 0, 10) is True
    fresh = safe(cal.book, "r", 0, 10)
    assert fresh is not None and fresh != old

    other = new_calendar()
    foreign = safe(other.book, "z", 0, 10)
    assert safe(cal.cancel, foreign) is False
    assert safe(cal.move, foreign, 0, 20) is False
    assert safe(cal.bookings, "r") == [(0, 10, fresh)]


def test_move_success_and_self_overlap(new_calendar):
    cal = new_calendar()
    first = safe(cal.book, "r", 10, 20)
    second = safe(cal.book, "r", 30, 40)
    assert safe(cal.move, first, 15, 25) is True
    assert safe(cal.bookings, "r") == [(15, 25, first), (30, 40, second)]
    assert safe(cal.move, first, 10, 20) is True
    assert safe(cal.bookings, "r") == [(10, 20, first), (30, 40, second)]
    assert safe(cal.move, first, 20, 30) is True
    assert safe(cal.bookings, "r") == [(20, 30, first), (30, 40, second)]
    assert safe(cal.is_free, "r", 0, 20) is True
    assert safe(cal.is_free, "r", 20, 21) is False


def test_move_conflict_changes_nothing(new_calendar):
    cal = new_calendar()
    first = safe(cal.book, "r", 0, 10)
    second = safe(cal.book, "r", 10, 20)
    elsewhere = safe(cal.book, "s", 0, 10)
    before = safe(cal.bookings, "r")
    before_other = safe(cal.bookings, "s")
    for start, end in [(5, 15), (-5, 25), (10, 15), (0, 20)]:
        assert safe(cal.move, first, start, end) is False
        assert safe(cal.bookings, "r") == before
        assert safe(cal.bookings, "s") == before_other
    assert safe(cal.cancel, first) is True
    assert safe(cal.cancel, second) is True
    assert safe(cal.cancel, elsewhere) is True
    assert safe(cal.bookings, "r") == []
    assert safe(cal.bookings, "s") == []


def test_move_inactive_booking(new_calendar):
    cal = new_calendar()
    gone = safe(cal.book, "r", 0, 10)
    live = safe(cal.book, "r", 20, 30)
    assert safe(cal.cancel, gone) is True
    assert safe(cal.move, gone, 40, 50) is False
    assert safe(cal.bookings, "r") == [(20, 30, live)]
    assert safe(cal.is_free, "r", 0, 10) is True
    assert safe(cal.is_free, "r", 40, 50) is True


def test_invalid_book_intervals(new_calendar):
    cal = new_calendar()
    expect_value_error(cal.book, "r", 5, 5)
    expect_value_error(cal.book, "r", 10, 5)
    assert safe(cal.bookings, "r") == []
    assert safe(cal.is_free, "r", -100, 100) is True
    good = safe(cal.book, "r", 0, 10)
    assert good is not None
    expect_value_error(cal.book, "r", 3, 3)
    expect_value_error(cal.book, "r", 9, 4)
    expect_value_error(cal.book, "other", 7, 7)
    assert safe(cal.bookings, "r") == [(0, 10, good)]
    assert safe(cal.bookings, "other") == []


def test_invalid_move_intervals(new_calendar):
    cal = new_calendar()
    first = safe(cal.book, "r", 0, 10)
    second = safe(cal.book, "r", 20, 30)
    cancelled = safe(cal.book, "r", 40, 50)
    assert safe(cal.cancel, cancelled) is True
    for bid in [first, second, cancelled]:
        expect_value_error(cal.move, bid, 5, 5)
        expect_value_error(cal.move, bid, 20, 10)
    other = new_calendar()
    foreign = safe(other.book, "z", 0, 1)
    expect_value_error(cal.move, foreign, 3, 3)
    assert safe(cal.bookings, "r") == [(0, 10, first), (20, 30, second)]
    assert safe(cal.move, first, 30, 40) is True
    assert safe(cal.bookings, "r") == [(20, 30, second), (30, 40, first)]


def test_invalid_is_free_intervals(new_calendar):
    cal = new_calendar()
    bid = safe(cal.book, "r", 0, 10)
    expect_value_error(cal.is_free, "r", 4, 4)
    expect_value_error(cal.is_free, "r", 10, 0)
    expect_value_error(cal.is_free, "empty", 5, 5)
    assert safe(cal.bookings, "r") == [(0, 10, bid)]


def test_negative_and_large_times(new_calendar):
    cal = new_calendar()
    big = 10 ** 12
    a = safe(cal.book, "r", -100, -50)
    b = safe(cal.book, "r", -50, 0)
    c = safe(cal.book, "r", big, big + 7)
    assert a is not None and b is not None and c is not None
    assert safe(cal.bookings, "r") == [(-100, -50, a), (-50, 0, b), (big, big + 7, c)]
    assert safe(cal.is_free, "r", -200, -100) is True
    assert safe(cal.is_free, "r", -100, -99) is False
    assert safe(cal.is_free, "r", 0, big) is True
    assert safe(cal.move, b, -75, -25) is False
    assert safe(cal.move, b, -49, 0) is True
    assert safe(cal.bookings, "r") == [(-100, -50, a), (-49, 0, b), (big, big + 7, c)]


def test_bookings_returns_fresh_sorted_list(new_calendar):
    cal = new_calendar()
    late = safe(cal.book, "r", 20, 30)
    early = safe(cal.book, "r", 0, 10)
    middle = safe(cal.book, "r", 10, 20)
    other = safe(cal.book, "s", 5, 6)
    expected = [(0, 10, early), (10, 20, middle), (20, 30, late)]
    first = safe(cal.bookings, "r")
    assert first == expected
    assert first is not safe(cal.bookings, "r")
    first.clear()
    assert safe(cal.bookings, "r") == expected
    assert safe(cal.bookings, "s") == [(5, 6, other)]


def test_many_ids_remain_distinct(new_calendar):
    cal = new_calendar()
    issued = set()
    expected_r = []
    for i in range(30):
        bid = safe(cal.book, "r", i * 2, i * 2 + 1)
        assert bid is not None and bid not in issued
        issued.add(bid)
        if i % 2 == 0:
            assert safe(cal.cancel, bid) is True
        else:
            expected_r.append((i * 2, i * 2 + 1, bid))
    assert safe(cal.bookings, "r") == expected_r
    expected_s = []
    for i in range(30):
        bid = safe(cal.book, "s", i * 2, i * 2 + 1)
        assert bid is not None and bid not in issued
        issued.add(bid)
        if i % 2 == 0:
            assert safe(cal.cancel, bid) is True
        else:
            expected_s.append((i * 2, i * 2 + 1, bid))
    assert safe(cal.bookings, "s") == expected_s
    assert len(issued) == 60


def test_deterministic_model_check(new_calendar):
    cal = new_calendar()
    active = []  # (room, start, end, bid)
    issued = set()
    seed = 987654321
    rooms = ("alpha", "beta", "gamma")

    def nxt(limit):
        nonlocal seed
        seed = (1103515245 * seed + 12345) % 2147483648
        return (seed // 65536) % limit

    def overlaps(room, start, end, ignore=None):
        return any(
            bid != ignore and r == room and start < e and s < end
            for r, s, e, bid in active
        )

    for _ in range(240):
        room = rooms[nxt(len(rooms))]
        start = nxt(24) - 6
        end = start + 1 + nxt(10)
        choice = nxt(10)
        if choice < 5:
            bid = safe(cal.book, room, start, end)
            if overlaps(room, start, end):
                assert bid is None
            else:
                assert bid is not None and bid not in issued
                issued.add(bid)
                active.append((room, start, end, bid))
        elif choice < 7 and active:
            idx = nxt(len(active))
            r, s, e, bid = active[idx]
            ns = nxt(24) - 6
            ne = ns + 1 + nxt(10)
            moved = safe(cal.move, bid, ns, ne)
            if overlaps(r, ns, ne, ignore=bid):
                assert moved is False
            else:
                assert moved is True
                active[idx] = (r, ns, ne, bid)
        elif choice < 9 and active:
            idx = nxt(len(active))
            r, s, e, bid = active[idx]
            assert safe(cal.cancel, bid) is True
            active.pop(idx)
        else:
            expected = not overlaps(room, start, end)
            assert safe(cal.is_free, room, start, end) is expected
        for rm in rooms:
            assert safe(cal.bookings, rm) == sorted(
                ((s, e, bid) for r, s, e, bid in active if r == rm),
                key=lambda item: item[0],
            )
