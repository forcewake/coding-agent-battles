"""Contract tests for the booking calendar."""


def guarded(fn):
    def wrapped(new_calendar):
        try:
            fn(new_calendar)
        except AssertionError:
            raise
        except Exception:
            raise AssertionError("unexpected exception")
    return wrapped


def invalid(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("expected ValueError")
    raise AssertionError("expected ValueError")


@guarded
def test_half_open_adjacency(new_calendar):
    cal = new_calendar()
    a = cal.book("r", 10, 20)
    assert a is not None
    b = cal.book("r", 20, 30)
    assert b is not None and b != a
    c = cal.book("r", 0, 10)
    assert c is not None and c != a and c != b
    assert cal.bookings("r") == [(0, 10, c), (10, 20, a), (20, 30, b)]
    assert cal.is_free("r", 30, 40)
    assert not cal.is_free("r", 5, 11)
    assert not cal.is_free("r", 10, 20)
    assert not cal.is_free("r", 19, 25)


@guarded
def test_overlap_shapes_and_gaps(new_calendar):
    cal = new_calendar()
    a = cal.book("r", 10, 20)
    assert a is not None
    for start, end in [(10, 20), (12, 15), (5, 25), (5, 12), (18, 25), (0, 100)]:
        assert cal.book("r", start, end) is None
    assert cal.bookings("r") == [(10, 20, a)]
    b = cal.book("r", 0, 10)
    c = cal.book("r", 20, 30)
    assert b is not None and c is not None
    assert cal.book("r", 30, 40) is not None

    cal2 = new_calendar()
    x = cal2.book("r", 0, 5)
    y = cal2.book("r", 6, 10)
    assert x is not None and y is not None
    assert cal2.book("r", 4, 6) is None
    assert cal2.book("r", 5, 7) is None
    assert cal2.book("r", 0, 6) is None
    assert cal2.book("r", 5, 10) is None
    gap = cal2.book("r", 5, 6)
    assert gap is not None
    assert cal2.bookings("r") == [(0, 5, x), (5, 6, gap), (6, 10, y)]


@guarded
def test_is_free_all_interval_shapes(new_calendar):
    cal = new_calendar()
    a = cal.book("r", 10, 20)
    assert a is not None
    for start, end, expected in [
        (0, 10, True), (20, 30, True), (0, 5, True), (25, 30, True),
        (10, 20, False), (15, 16, False), (9, 11, False),
        (19, 21, False), (5, 25, False), (0, 20, False), (10, 30, False),
    ]:
        assert bool(cal.is_free("r", start, end)) is expected
    assert cal.is_free("other", 10, 20)
    assert cal.cancel(a) == True
    assert cal.is_free("r", 10, 20)
    assert cal.bookings("r") == []


@guarded
def test_cancel_semantics(new_calendar):
    cal = new_calendar()
    a = cal.book("r", 0, 10)
    b = cal.book("r", 10, 20)
    c = cal.book("s", 0, 10)
    assert a is not None and b is not None and c is not None
    assert cal.cancel(a) == True
    assert cal.cancel(a) == False
    assert cal.cancel(object()) == False
    assert cal.bookings("r") == [(10, 20, b)]
    assert cal.bookings("s") == [(0, 10, c)]
    assert cal.is_free("r", 0, 10)
    assert not cal.is_free("r", 10, 20)
    assert not cal.is_free("s", 0, 10)
    d = cal.book("r", 0, 10)
    assert d is not None and d != a and d != b and d != c
    assert cal.cancel(b) == True
    assert cal.cancel(d) == True
    assert cal.cancel(a) == False
    assert cal.bookings("r") == []
    assert cal.bookings("s") == [(0, 10, c)]


@guarded
def test_move_success_and_self_overlap(new_calendar):
    cal = new_calendar()
    a = cal.book("r", 10, 20)
    assert a is not None
    assert cal.move(a, 10, 20) == True
    assert cal.move(a, 12, 18) == True
    assert cal.bookings("r") == [(12, 18, a)]
    assert cal.move(a, 5, 25) == True
    assert cal.move(a, 20, 30) == True
    assert cal.bookings("r") == [(20, 30, a)]
    assert cal.is_free("r", 0, 20)
    assert not cal.is_free("r", 20, 30)
    assert cal.move(a, 25, 26) == True
    assert cal.cancel(a) == True


@guarded
def test_move_conflict_changes_nothing(new_calendar):
    cal = new_calendar()
    a = cal.book("r", 0, 10)
    b = cal.book("r", 20, 30)
    c = cal.book("s", 0, 10)
    assert a is not None and b is not None and c is not None
    for start, end in [(5, 25), (25, 35), (0, 30), (20, 30), (-5, 21), (9, 21)]:
        assert cal.move(a, start, end) == False
        assert cal.bookings("r") == [(0, 10, a), (20, 30, b)]
        assert cal.bookings("s") == [(0, 10, c)]
        assert not cal.is_free("r", 0, 10)
        assert not cal.is_free("r", 20, 30)
        assert not cal.is_free("s", 0, 10)
    assert cal.move(a, 0, 10) == True
    assert cal.move(a, -5, 5) == True
    assert cal.bookings("r") == [(-5, 5, a), (20, 30, b)]
    assert cal.move(a, 0, 10) == True
    assert cal.move(b, 30, 40) == True
    assert cal.bookings("r") == [(0, 10, a), (30, 40, b)]


@guarded
def test_move_inactive_bookings(new_calendar):
    cal = new_calendar()
    a = cal.book("r", 0, 10)
    assert a is not None
    assert cal.cancel(a) == True
    assert cal.move(a, 5, 15) == False
    assert cal.bookings("r") == []
    assert cal.is_free("r", 0, 10)
    unknown = object()
    assert cal.move(unknown, 0, 10) == False
    assert cal.bookings("r") == []
    b = cal.book("r", 0, 10)
    assert b is not None and b != a
    assert cal.move(a, 20, 30) == False
    assert cal.bookings("r") == [(0, 10, b)]
    assert cal.move(b, 10, 20) == True
    assert cal.bookings("r") == [(10, 20, b)]


@guarded
def test_value_error_precedence(new_calendar):
    cal = new_calendar()
    unknown = object()
    invalid(cal.book, "r", 5, 5)
    invalid(cal.book, "r", 5, 4)
    invalid(cal.is_free, "r", 5, 5)
    invalid(cal.is_free, "r", 5, 4)
    invalid(cal.move, unknown, 5, 5)
    invalid(cal.move, unknown, 5, 4)
    assert cal.bookings("r") == []

    a = cal.book("r", 0, 10)
    assert a is not None
    assert cal.cancel(unknown) == False
    invalid(cal.book, "r", 3, 3)
    invalid(cal.book, "r", 3, 2)
    invalid(cal.is_free, "r", 3, 3)
    invalid(cal.is_free, "r", 10, 9)
    invalid(cal.move, a, 3, 3)
    invalid(cal.move, a, 3, 2)
    invalid(cal.move, unknown, 3, 3)
    assert cal.cancel(a) == True
    invalid(cal.move, a, 3, 3)
    assert cal.bookings("r") == []
    assert cal.is_free("r", 0, 10)
    b = cal.book("r", 10, 20)
    assert b is not None and b != a


@guarded
def test_negative_and_zero_times(new_calendar):
    cal = new_calendar()
    a = cal.book("r", -10, 0)
    b = cal.book("r", 0, 10)
    assert a is not None and b is not None and a != b
    assert not cal.is_free("r", -5, 5)
    assert cal.is_free("r", -20, -10)
    assert cal.is_free("r", 10, 20)
    assert cal.move(a, -20, -5) == True
    assert cal.bookings("r") == [(-20, -5, a), (0, 10, b)]
    assert cal.is_free("r", -5, 0)
    c = cal.book("r", -5, 0)
    assert c is not None and c != a and c != b
    assert cal.bookings("r") == [(-20, -5, a), (-5, 0, c), (0, 10, b)]


@guarded
def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    rooms = ["", "a", "A", "ab", "a ", "a\n", "room:1"]
    issued = set()
    rows_by_room = {}
    for room in rooms:
        bid = cal.book(room, 0, 10)
        assert bid is not None and bid not in issued
        issued.add(bid)
        rows_by_room[room] = (0, 10, bid)
        assert cal.bookings(room) == [(0, 10, bid)]
    assert cal.bookings("missing") == []
    assert cal.is_free("missing", 0, 10)
    assert cal.is_free("a", 20, 30)
    assert not cal.is_free("a", 0, 10)
    extra = cal.book("another", 0, 10)
    assert extra is not None and extra not in issued
    target = rows_by_room["A"][2]
    assert cal.cancel(target) == True
    assert cal.bookings("A") == []
    for room in rooms:
        if room != "A":
            assert cal.bookings(room) == [rows_by_room[room]]
            assert not cal.is_free(room, 0, 10)


@guarded
def test_ids_unique_and_bookings_are_a_copy(new_calendar):
    cal = new_calendar()
    issued = set()
    for start in range(0, 60, 10):
        bid = cal.book("r", start, start + 5)
        assert bid is not None
        assert bid not in issued
        issued.add(bid)
        assert cal.cancel(bid) == True
        assert cal.cancel(bid) == False
    bid = cal.book("r", 0, 5)
    assert bid is not None and bid not in issued
    issued.add(bid)
    expected = [(0, 5, bid)]
    assert cal.bookings("r") == expected
    rows = cal.bookings("r")
    rows.append((100, 200, "extra"))
    rows.clear()
    assert cal.bookings("r") == expected
    assert cal.bookings("empty") == []


@guarded
def test_bookings_sorted_by_start(new_calendar):
    cal = new_calendar()
    a = cal.book("r", 30, 31)
    b = cal.book("r", 10, 11)
    c = cal.book("r", 20, 21)
    d = cal.book("r", -5, -4)
    assert all(x is not None for x in (a, b, c, d))
    assert cal.bookings("r") == [(-5, -4, d), (10, 11, b), (20, 21, c), (30, 31, a)]
    assert cal.cancel(b) == True
    assert cal.bookings("r") == [(-5, -4, d), (20, 21, c), (30, 31, a)]
    e = cal.book("r", 11, 20)
    assert e is not None
    assert cal.bookings("r") == [(-5, -4, d), (11, 20, e), (20, 21, c), (30, 31, a)]


@guarded
def test_interleaved_sequence(new_calendar):
    cal = new_calendar()
    rooms = ["alpha", "beta", "gamma"]
    probes = [(-15, -5), (-5, 0), (0, 5), (5, 10), (10, 15),
              (15, 20), (20, 25), (25, 35), (-5, 15), (0, 20)]
    active = {}
    issued = set()
    got = {}

    def overlaps(room, start, end, ignore=None):
        for bid, (r, s, e) in active.items():
            if bid != ignore and r == room and start < e and s < end:
                return True
        return False

    def check_state():
        for room in rooms + ["delta"]:
            expected = sorted((s, e, bid) for bid, (r, s, e) in active.items() if r == room)
            assert cal.bookings(room) == expected
        for room in rooms:
            for start, end in probes:
                assert bool(cal.is_free(room, start, end)) is (not overlaps(room, start, end))

    actions = [
        ("book", "alpha", 0, 10),
        ("book", "alpha", 10, 20),
        ("book", "alpha", 5, 15),
        ("book", "beta", 0, 10),
        ("cancel", 0),
        ("book", "alpha", 0, 10),
        ("move", 1, 20, 30),
        ("move", 1, 0, 15),
        ("cancel", 5),
        ("move", 1, 0, 15),
        ("move", 1, 0, 10),
        ("book", "gamma", -10, 0),
        ("move", 11, -5, 5),
        ("book", "alpha", 25, 35),
        ("move", 1, 20, 35),
        ("cancel", 13),
        ("move", 1, 20, 35),
        ("book", "beta", 10, 20),
        ("book", "beta", -5, 0),
        ("move", 17, -1, 15),
        ("cancel", 3),
        ("move", 17, -5, 15),
        ("cancel", 18),
        ("move", 17, -5, 15),
        ("book", "beta", 0, 5),
        ("cancel", 1),
        ("book", "alpha", 20, 30),
    ]
    for step, action in enumerate(actions):
        op = action[0]
        if op == "book":
            _, room, start, end = action
            bid = cal.book(room, start, end)
            if overlaps(room, start, end):
                assert bid is None
                got[step] = None
            else:
                assert bid is not None
                assert bid not in issued
                issued.add(bid)
                active[bid] = (room, start, end)
                got[step] = bid
        elif op == "cancel":
            bid = got[action[1]]
            expected = bid in active
            assert (cal.cancel(bid) == True) is expected
            if expected:
                del active[bid]
        else:
            bid = got[action[1]]
            start, end = action[2], action[3]
            room = active[bid][0]
            expected = not overlaps(room, start, end, ignore=bid)
            assert (cal.move(bid, start, end) == True) is expected
            if expected:
                active[bid] = (room, start, end)
        check_state()
