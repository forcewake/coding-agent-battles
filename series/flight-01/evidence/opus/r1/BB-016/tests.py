"""Contract tests for the room booking calendar."""

# Helpers turn unexpected exceptions into assertion failures, so a build that
# crashes is reported as a failed test. Ids are only compared for equality.


def call(function, *args):
    try:
        return function(*args)
    except Exception as error:
        raise AssertionError("unexpected exception") from error


def must_book(cal, room, start, end):
    booking = call(cal.book, room, start, end)
    assert booking is not None, (room, start, end)
    return booking


def refuse_book(cal, room, start, end):
    assert call(cal.book, room, start, end) is None, (room, start, end)


def yes(function, *args):
    assert call(function, *args) == True, args  # noqa: E712


def no(function, *args):
    assert call(function, *args) == False, args  # noqa: E712


def raises(function, *args):
    try:
        function(*args)
    except ValueError:
        return
    except Exception as error:
        raise AssertionError("expected ValueError") from error
    raise AssertionError("ValueError was not raised")


def rows(cal, room):
    result = call(cal.bookings, room)
    return call(lambda: [tuple(row) for row in result])


def expect(cal, room, *expected):
    actual = rows(cal, room)
    assert actual == list(expected), (room, actual, expected)


# Intervals against an active booking [10, 20)
OVERLAPPING = [
    (10, 20), (5, 11), (19, 25), (5, 15), (15, 25), (12, 15), (10, 11),
    (19, 20), (10, 15), (15, 20), (5, 25), (10, 25), (5, 20), (9, 21),
]
CLEAR = [(5, 10), (20, 25), (9, 10), (20, 21), (1, 4), (30, 40)]


def test_empty_calendar(new_calendar):
    cal = new_calendar()
    expect(cal, "atlas")
    yes(cal.is_free, "atlas", 0, 1)
    expect(cal, "atlas")


def test_book_and_list(new_calendar):
    cal = new_calendar()
    a = must_book(cal, "atlas", 9, 10)
    expect(cal, "atlas", (9, 10, a))
    expect(cal, "zephyr")


def test_book_overlaps(new_calendar):
    for start, end in OVERLAPPING:
        cal = new_calendar()
        a = must_book(cal, "atlas", 10, 20)
        refuse_book(cal, "atlas", start, end)
        expect(cal, "atlas", (10, 20, a))
        yes(cal.cancel, a)
        expect(cal, "atlas")
        yes(cal.is_free, "atlas", start, end)
        must_book(cal, "atlas", start, end)


def test_book_clear(new_calendar):
    for start, end in CLEAR:
        cal = new_calendar()
        a = must_book(cal, "atlas", 10, 20)
        b = must_book(cal, "atlas", start, end)
        assert a != b
        expect(cal, "atlas", *sorted([(10, 20, a), (start, end, b)], key=lambda r: r[0]))


def test_is_free(new_calendar):
    cal = new_calendar()
    a = must_book(cal, "atlas", 10, 20)
    for start, end in OVERLAPPING:
        no(cal.is_free, "atlas", start, end)
        yes(cal.is_free, "zephyr", start, end)
    for start, end in CLEAR:
        yes(cal.is_free, "atlas", start, end)
    expect(cal, "atlas", (10, 20, a))
    expect(cal, "zephyr")


def test_move_overlaps(new_calendar):
    for own in [(40, 50), (0, 4)]:
        for own_first in (True, False):
            for start, end in OVERLAPPING:
                cal = new_calendar()
                if own_first:
                    b = must_book(cal, "atlas", *own)
                    a = must_book(cal, "atlas", 10, 20)
                else:
                    a = must_book(cal, "atlas", 10, 20)
                    b = must_book(cal, "atlas", *own)
                no(cal.move, b, start, end)
                expect(cal, "atlas", *sorted([(10, 20, a), own + (b,)], key=lambda r: r[0]))
                no(cal.is_free, "atlas", *own)
                yes(cal.move, b, 60, 70)


def test_move_clear(new_calendar):
    for start, end in CLEAR:
        cal = new_calendar()
        a = must_book(cal, "atlas", 10, 20)
        b = must_book(cal, "atlas", 50, 60)
        yes(cal.move, b, start, end)
        expect(cal, "atlas", *sorted([(10, 20, a), (start, end, b)], key=lambda r: r[0]))
        yes(cal.is_free, "atlas", 50, 60)
        no(cal.is_free, "atlas", start, end)
        refuse_book(cal, "atlas", start, end)
        must_book(cal, "atlas", 50, 60)


def test_move_over_itself(new_calendar):
    for start, end in OVERLAPPING + CLEAR:
        cal = new_calendar()
        a = must_book(cal, "atlas", 10, 20)
        yes(cal.move, a, start, end)
        expect(cal, "atlas", (start, end, a))
        no(cal.is_free, "atlas", start, end)
        yes(cal.cancel, a)
        expect(cal, "atlas")
        yes(cal.is_free, "atlas", 0, 50)


def test_move_overlapping_itself_and_another(new_calendar):
    for order in [(0, 1, 2), (2, 1, 0), (1, 0, 2), (1, 2, 0)]:
        cal = new_calendar()
        slots = [(0, 10), (10, 20), (20, 30)]
        ids = [None, None, None]
        for k in order:
            ids[k] = must_book(cal, "atlas", *slots[k])
        full = [slot + (key,) for slot, key in zip(slots, ids)]
        for start, end in [(9, 20), (10, 21), (5, 15), (15, 25), (0, 30), (-5, 35)]:
            no(cal.move, ids[1], start, end)
            expect(cal, "atlas", *full)
        yes(cal.move, ids[1], 12, 18)
        yes(cal.move, ids[1], 10, 20)
        expect(cal, "atlas", *full)


def test_move_stays_in_room(new_calendar):
    cal = new_calendar()
    a = must_book(cal, "atlas", 10, 20)
    b = must_book(cal, "zephyr", 30, 40)
    c = must_book(cal, "atlas", 50, 60)
    yes(cal.move, a, 30, 40)
    expect(cal, "atlas", (30, 40, a), (50, 60, c))
    expect(cal, "zephyr", (30, 40, b))
    yes(cal.move, b, 50, 60)
    expect(cal, "atlas", (30, 40, a), (50, 60, c))
    expect(cal, "zephyr", (50, 60, b))


def test_move_then_cancel(new_calendar):
    cal = new_calendar()
    a = must_book(cal, "atlas", 10, 20)
    yes(cal.move, a, 30, 40)
    yes(cal.move, a, 50, 60)
    b = must_book(cal, "atlas", 10, 20)
    c = must_book(cal, "atlas", 30, 40)
    assert a != b and b != c and a != c
    yes(cal.cancel, a)
    yes(cal.is_free, "atlas", 50, 60)
    expect(cal, "atlas", (10, 20, b), (30, 40, c))
    no(cal.cancel, a)
    no(cal.move, a, 70, 80)
    expect(cal, "atlas", (10, 20, b), (30, 40, c))


def test_cancel(new_calendar):
    cal = new_calendar()
    a = must_book(cal, "atlas", 10, 20)
    b = must_book(cal, "atlas", 20, 30)
    c = must_book(cal, "zephyr", 10, 20)
    yes(cal.cancel, a)
    expect(cal, "atlas", (20, 30, b))
    expect(cal, "zephyr", (10, 20, c))
    no(cal.cancel, a)
    expect(cal, "atlas", (20, 30, b))
    yes(cal.is_free, "atlas", 10, 20)
    no(cal.is_free, "atlas", 19, 21)
    yes(cal.cancel, b)
    yes(cal.cancel, c)
    no(cal.cancel, b)
    expect(cal, "atlas")
    expect(cal, "zephyr")


def test_stale_ids(new_calendar):
    cal = new_calendar()
    a = must_book(cal, "atlas", 10, 20)
    yes(cal.cancel, a)
    no(cal.move, a, 10, 20)
    no(cal.move, a, 30, 40)
    expect(cal, "atlas")
    yes(cal.is_free, "atlas", 0, 100)
    b = must_book(cal, "atlas", 10, 20)
    assert a != b
    no(cal.cancel, a)
    no(cal.move, a, 30, 40)
    no(cal.move, a, 10, 20)
    expect(cal, "atlas", (10, 20, b))


def test_unknown_id_on_empty_calendar(new_calendar):
    a = must_book(new_calendar(), "atlas", 10, 20)
    cal = new_calendar()
    no(cal.cancel, a)
    no(cal.move, a, 10, 20)
    expect(cal, "atlas")


def test_ids_never_reused(new_calendar):
    cal = new_calendar()
    seen = []

    def fresh(room, start, end):
        booking = must_book(cal, room, start, end)
        assert booking not in seen
        seen.append(booking)
        return booking

    a = fresh("atlas", 0, 1)
    b = fresh("atlas", 1, 2)
    c = fresh("zephyr", 0, 1)
    yes(cal.cancel, a)
    d = fresh("atlas", 0, 1)
    yes(cal.cancel, d)
    yes(cal.cancel, b)
    e = fresh("atlas", 1, 2)
    refuse_book(cal, "atlas", 1, 2)
    yes(cal.move, e, 5, 6)
    fresh("atlas", 1, 2)
    yes(cal.cancel, c)
    fresh("zephyr", 0, 1)
    for _ in range(400):
        yes(cal.cancel, fresh("quartz", 3, 4))
    for old in seen[7:]:
        no(cal.cancel, old)


def test_invalid_intervals(new_calendar):
    cal = new_calendar()
    a = must_book(cal, "atlas", 10, 20)
    b = must_book(cal, "atlas", 30, 40)
    gone = must_book(cal, "atlas", 50, 60)
    yes(cal.cancel, gone)
    bad = [(10, 10), (15, 15), (20, 20), (20, 10), (25, 25), (26, 25), (0, 0),
           (18, 12), (35, 5), (70, 70), (80, 70), (0, -1), (-3, -3), (60, 50)]
    for start, end in bad:
        for room in ("atlas", "zephyr"):
            raises(cal.book, room, start, end)
            raises(cal.is_free, room, start, end)
        for booking in (a, b, gone):
            raises(cal.move, booking, start, end)
        expect(cal, "atlas", (10, 20, a), (30, 40, b))
        expect(cal, "zephyr")
    yes(cal.is_free, "atlas", 20, 30)
    yes(cal.is_free, "atlas", 40, 90)
    no(cal.cancel, gone)
    yes(cal.move, a, 20, 30)
    yes(cal.cancel, a)


def test_failed_calls_leave_no_trace(new_calendar):
    cal = new_calendar()
    a = must_book(cal, "atlas", 10, 20)
    refuse_book(cal, "atlas", 15, 30)
    yes(cal.is_free, "atlas", 20, 30)
    b = must_book(cal, "atlas", 20, 30)
    no(cal.move, a, 25, 35)
    yes(cal.is_free, "atlas", 30, 35)
    yes(cal.cancel, b)
    expect(cal, "atlas", (10, 20, a))
    yes(cal.move, a, 25, 35)
    expect(cal, "atlas", (25, 35, a))


def test_rooms_are_distinct_strings(new_calendar):
    cal = new_calendar()
    names = ["atlas", "Atlas", "ATLAS", "atlas ", " atlas", "atla", "atlas2", "", "1", "01", "é"]
    ids = [must_book(cal, name, 10, 20) for name in names]
    for k, name in enumerate(names):
        assert ids[k] not in ids[:k]
        expect(cal, name, (10, 20, ids[k]))
    yes(cal.cancel, ids[0])
    expect(cal, "atlas")
    for k, name in enumerate(names[1:], 1):
        expect(cal, name, (10, 20, ids[k]))
    # An equal room name built at run time is the same room.
    same = "".join(["At", "las"])
    refuse_book(cal, same, 15, 25)
    no(cal.is_free, same, 15, 25)
    expect(cal, same, (10, 20, ids[1]))


def test_calendars_are_independent(new_calendar):
    one, two = new_calendar(), new_calendar()
    a = must_book(one, "atlas", 10, 20)
    expect(two, "atlas")
    yes(two.is_free, "atlas", 10, 20)
    b = must_book(two, "atlas", 12, 18)
    yes(one.cancel, a)
    expect(one, "atlas")
    expect(two, "atlas", (12, 18, b))


def test_bookings_returns_new_list(new_calendar):
    cal = new_calendar()
    empty = call(cal.bookings, "atlas")
    call(empty.append, (1, 2, "junk"))
    expect(cal, "atlas")
    yes(cal.is_free, "atlas", 1, 2)
    a = must_book(cal, "atlas", 10, 20)
    b = must_book(cal, "atlas", 30, 40)
    first = call(cal.bookings, "atlas")
    second = call(cal.bookings, "atlas")
    assert first is not second
    call(first.pop)
    call(first.reverse)
    call(first.append, (0, 5, "junk"))
    expect(cal, "atlas", (10, 20, a), (30, 40, b))
    call(first.clear)
    expect(cal, "atlas", (10, 20, a), (30, 40, b))
    yes(cal.is_free, "atlas", 0, 5)
    no(cal.is_free, "atlas", 30, 40)
    # An earlier result is a snapshot that later changes do not alter.
    yes(cal.move, a, 50, 60)
    yes(cal.cancel, b)
    must_book(cal, "atlas", 70, 80)
    assert call(lambda: [tuple(row) for row in second]) == [(10, 20, a), (30, 40, b)]


def test_order_by_start(new_calendar):
    cal = new_calendar()
    a = must_book(cal, "atlas", 100, 101)
    b = must_book(cal, "atlas", 9, 10)
    c = must_book(cal, "atlas", -5, 0)
    d = must_book(cal, "atlas", 20, 90)
    e = must_book(cal, "atlas", -20, -10)
    f = must_book(cal, "atlas", 0, 3)
    expect(cal, "atlas", (-20, -10, e), (-5, 0, c), (0, 3, f), (9, 10, b), (20, 90, d), (100, 101, a))
    yes(cal.move, e, 200, 201)
    yes(cal.move, a, 4, 5)
    expect(cal, "atlas", (-5, 0, c), (0, 3, f), (4, 5, a), (9, 10, b), (20, 90, d), (200, 201, e))


def test_zero_and_negative_times(new_calendar):
    cal = new_calendar()
    a = must_book(cal, "atlas", 0, 5)
    b = must_book(cal, "atlas", -5, 0)
    refuse_book(cal, "atlas", -1, 1)
    refuse_book(cal, "atlas", -1, 0)
    refuse_book(cal, "atlas", 0, 1)
    no(cal.is_free, "atlas", -5, 0)
    no(cal.is_free, "atlas", 0, 5)
    yes(cal.move, a, 10, 15)
    yes(cal.move, b, 0, 5)
    expect(cal, "atlas", (0, 5, b), (10, 15, a))
    yes(cal.move, b, -5, 0)
    yes(cal.move, a, 0, 5)
    expect(cal, "atlas", (-5, 0, b), (0, 5, a))


def test_many_bookings(new_calendar):
    cal = new_calendar()
    count = 211
    held = {}
    for k in range(count):
        slot = (k * 83) % count
        held[slot] = must_book(cal, "atlas", slot * 10, slot * 10 + 6)
    full = [(slot * 10, slot * 10 + 6, held[slot]) for slot in range(count)]
    expect(cal, "atlas", *full)
    for slot in range(count):
        base = slot * 10
        refuse_book(cal, "atlas", base + 5, base + 7)
        refuse_book(cal, "atlas", base - 1, base + 1)
        refuse_book(cal, "atlas", base + 2, base + 3)
        no(cal.is_free, "atlas", base - 4, base + 10)
        yes(cal.is_free, "atlas", base + 6, base + 10)
        no(cal.move, held[0], base + 25, base + 31) if slot < count - 3 else None
    no(cal.is_free, "atlas", 6, 1000)
    expect(cal, "atlas", *full)
    for slot in range(0, count, 2):
        yes(cal.cancel, held[slot])
    expect(cal, "atlas", *full[1::2])


def test_against_model(new_calendar):
    seed = 12345
    for base in (0, -12, 1000, 2 ** 60):
        for _ in range(12):
            cal = new_calendar()
            active, issued = [], []
            for _ in range(130):
                draws = []
                for _ in range(5):
                    seed = (seed * 1103515245 + 12345) % 2147483648
                    draws.append(seed >> 12)
                room = ("atlas", "zephyr")[draws[1] % 2]
                start = base + draws[2] % 24
                end = start + draws[3] % 7 - 1
                action = draws[0] % 10
                known = issued[draws[4] % len(issued)] if issued else None
                mine = [r for r in active if r[2] == known] if issued else []

                if action < 4 or not issued:
                    if start >= end:
                        raises(cal.book, room, start, end)
                    elif any(r[3] == room and r[0] < end and start < r[1] for r in active):
                        refuse_book(cal, room, start, end)
                    else:
                        booking = must_book(cal, room, start, end)
                        assert booking not in issued
                        issued.append(booking)
                        active.append((start, end, booking, room))
                elif action < 7:
                    if start >= end:
                        raises(cal.move, known, start, end)
                    elif not mine or any(
                        r[3] == mine[0][3] and r[2] != known and r[0] < end and start < r[1]
                        for r in active
                    ):
                        no(cal.move, known, start, end)
                    else:
                        yes(cal.move, known, start, end)
                        active.remove(mine[0])
                        active.append((start, end, known, mine[0][3]))
                elif action < 8:
                    if mine:
                        yes(cal.cancel, known)
                        active.remove(mine[0])
                    else:
                        no(cal.cancel, known)
                elif start >= end:
                    raises(cal.is_free, room, start, end)
                elif any(r[3] == room and r[0] < end and start < r[1] for r in active):
                    no(cal.is_free, room, start, end)
                else:
                    yes(cal.is_free, room, start, end)

                for name in ("atlas", "zephyr"):
                    expected = sorted((r for r in active if r[3] == name), key=lambda r: r[0])
                    expect(cal, name, *[r[:3] for r in expected])
