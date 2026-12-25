"""Behaviour tests for the room booking calendar contract.

Each test runs its body through guard(), so an unexpected error coming out of
a calendar is reported as a failed assertion. Handles are only ever compared
for equality and stored in sets, because nothing else about them is promised.
"""

ROOMS = ("atlas", "Atlas", "atlas-2")

# Intervals measured against one booking that covers 10 up to 20.
ANCHOR = (10, 20)
FAR = (50, 60)
CLASHING = (
    (5, 11), (19, 25), (12, 15), (5, 25), (10, 20), (10, 15), (15, 20), (9, 21),
    (10, 11), (19, 20), (0, 100), (19, 21), (9, 11), (10, 21), (9, 20), (14, 15),
)
CLEAR = ((5, 10), (20, 25), (9, 10), (20, 21), (0, 10), (20, 100), (0, 1), (30, 40))

# Intervals measured against five bookings in one room.
BOOKED = ((30, 40), (10, 20), (50, 60), (70, 71), (-10, 0))
BUSY = (
    (15, 25), (25, 35), (35, 55), (0, 100), (45, 65), (25, 45), (19, 20),
    (59, 60), (50, 51), (39, 41), (-1, 10), (-100, -9), (-100, 100), (70, 71),
    (60, 71), (69, 80), (0, 11), (20, 31), (40, 51), (5, 75), (-5, 5),
)
FREE = (
    (0, 10), (20, 30), (40, 50), (60, 70), (71, 80), (-20, -10), (22, 28),
    (0, 1), (9, 10), (20, 21), (29, 30), (61, 69), (71, 72), (-11, -10),
    (100, 200),
)

# Intervals that are empty or run backwards.
BAD = (
    (5, 5), (6, 5), (0, 0), (10, -10), (-3, -3), (-3, -7), (15, 15), (18, 12),
    (1, 0), (0, -1), (20, 10), (2, -8),
)


def guard(case, new_calendar):
    try:
        case(new_calendar)
    except AssertionError:
        raise
    except Exception as error:
        raise AssertionError("the calendar raised an unexpected error") from error


def yes(value):
    return value == True


def no(value):
    return value == False


def rejects(call, *args):
    try:
        call(*args)
    except ValueError:
        return True
    return False


def rows(cal, room):
    listed = cal.bookings(room)
    assert listed == list(listed)
    return [tuple(row) for row in listed]


def by_start(triples):
    return sorted(triples, key=lambda row: row[0])


def same(span):
    return span


def mirror(span):
    return (-span[1], -span[0])


def shifted(amount):
    return lambda span: (span[0] + amount, span[1] + amount)


VIEWS = (same, mirror, shifted(-15), shifted(1000), shifted(-1000))


def filled(new_calendar):
    cal = new_calendar()
    held = [(start, end, cal.book("atlas", start, end)) for start, end in BOOKED]
    assert all(row[2] is not None for row in held)
    blanket = cal.book("borealis", -1000, 1000)
    assert blanket is not None
    return cal, by_start(held), blanket


def case_first_bookings(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 9, 10)
    second = cal.book("atlas", 10, 11)
    third = cal.book("atlas", 7, 9)
    assert first is not None and second is not None and third is not None
    assert len({first, second, third}) == 3
    assert rows(cal, "atlas") == [(7, 9, third), (9, 10, first), (10, 11, second)]
    assert cal.book("atlas", 9, 10) is None
    assert cal.book("atlas", 8, 12) is None
    assert rows(cal, "atlas") == [(7, 9, third), (9, 10, first), (10, 11, second)]


def case_empty_calendar(new_calendar):
    cal = new_calendar()
    assert rows(cal, "atlas") == []
    assert yes(cal.is_free("atlas", 0, 10))
    assert yes(cal.is_free("atlas", -5, 5))
    assert rows(cal, "atlas") == []
    held = cal.book("atlas", 0, 10)
    assert held is not None
    assert rows(cal, "atlas") == [(0, 10, held)]
    assert rows(cal, "borealis") == []
    assert yes(cal.is_free("borealis", 0, 10))


def case_book_overlap_rules(new_calendar):
    for view in VIEWS:
        low, high = view(ANCHOR)
        for span in CLASHING:
            start, end = view(span)
            cal = new_calendar()
            held = cal.book("atlas", low, high)
            assert held is not None
            assert no(cal.is_free("atlas", start, end))
            assert cal.book("atlas", start, end) is None
            assert rows(cal, "atlas") == [(low, high, held)]
            assert no(cal.is_free("atlas", start, end))
        for span in CLEAR:
            start, end = view(span)
            cal = new_calendar()
            held = cal.book("atlas", low, high)
            assert held is not None
            assert yes(cal.is_free("atlas", start, end))
            extra = cal.book("atlas", start, end)
            assert extra is not None and extra != held
            assert rows(cal, "atlas") == by_start([(low, high, held), (start, end, extra)])
            assert no(cal.is_free("atlas", start, end))
            assert no(cal.is_free("atlas", low, high))


def case_move_overlap_rules(new_calendar):
    for view in VIEWS:
        low, high = view(ANCHOR)
        far_low, far_high = view(FAR)
        for span in CLASHING:
            start, end = view(span)
            cal = new_calendar()
            held = cal.book("atlas", low, high)
            mover = cal.book("atlas", far_low, far_high)
            assert held is not None and mover is not None
            before = by_start([(low, high, held), (far_low, far_high, mover)])
            assert no(cal.move(mover, start, end))
            assert rows(cal, "atlas") == before
            assert no(cal.is_free("atlas", far_low, far_high))
        for span in CLEAR:
            start, end = view(span)
            cal = new_calendar()
            held = cal.book("atlas", low, high)
            mover = cal.book("atlas", far_low, far_high)
            assert held is not None and mover is not None
            assert yes(cal.move(mover, start, end))
            assert rows(cal, "atlas") == by_start([(low, high, held), (start, end, mover)])
            assert no(cal.is_free("atlas", start, end))


def case_many_bookings(new_calendar):
    for start, end in BUSY:
        cal, held, blanket = filled(new_calendar)
        assert no(cal.is_free("atlas", start, end))
        assert cal.book("atlas", start, end) is None
        assert rows(cal, "atlas") == held
        mover = cal.book("atlas", 300, 301)
        assert mover is not None
        assert no(cal.move(mover, start, end))
        assert rows(cal, "atlas") == held + [(300, 301, mover)]
        assert rows(cal, "borealis") == [(-1000, 1000, blanket)]
    for start, end in FREE:
        cal, held, blanket = filled(new_calendar)
        assert yes(cal.is_free("atlas", start, end))
        mover = cal.book("atlas", 300, 301)
        assert mover is not None
        assert yes(cal.move(mover, start, end))
        assert rows(cal, "atlas") == by_start(held + [(start, end, mover)])
        assert no(cal.is_free("atlas", start, end))
        assert yes(cal.is_free("atlas", 300, 301))
        assert yes(cal.cancel(mover))
        assert yes(cal.is_free("atlas", start, end))
        extra = cal.book("atlas", start, end)
        assert extra is not None and extra != mover
        assert rows(cal, "atlas") == by_start(held + [(start, end, extra)])
        assert rows(cal, "borealis") == [(-1000, 1000, blanket)]


def case_move_over_itself(new_calendar):
    for start, end in ((10, 20), (11, 20), (10, 19), (12, 18), (15, 20), (10, 11), (19, 20)):
        cal = new_calendar()
        left = cal.book("atlas", 0, 10)
        mid = cal.book("atlas", 10, 20)
        right = cal.book("atlas", 20, 30)
        assert yes(cal.move(mid, start, end))
        assert rows(cal, "atlas") == [(0, 10, left), (start, end, mid), (20, 30, right)]
        assert yes(cal.move(mid, 10, 20))
        assert rows(cal, "atlas") == [(0, 10, left), (10, 20, mid), (20, 30, right)]
    for start, end in ((5, 15), (15, 25), (0, 30), (19, 40), (0, 11), (9, 21), (10, 20), (-5, 10), (20, 22)):
        cal = new_calendar()
        only = cal.book("atlas", 10, 20)
        assert yes(cal.move(only, start, end))
        assert rows(cal, "atlas") == [(start, end, only)]
        assert no(cal.is_free("atlas", start, end))
    for start, end in ((9, 19), (11, 21), (5, 25), (0, 20), (10, 30), (9, 10), (20, 21)):
        cal = new_calendar()
        left = cal.book("atlas", 0, 10)
        mid = cal.book("atlas", 10, 20)
        right = cal.book("atlas", 20, 30)
        assert no(cal.move(mid, start, end))
        assert rows(cal, "atlas") == [(0, 10, left), (10, 20, mid), (20, 30, right)]


def case_move_frees_old_interval(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 10, 20)
    assert yes(cal.move(first, 30, 40))
    assert yes(cal.is_free("atlas", 10, 20))
    assert no(cal.is_free("atlas", 30, 40))
    assert cal.book("atlas", 35, 45) is None
    assert cal.book("atlas", 30, 40) is None
    second = cal.book("atlas", 10, 20)
    assert second is not None and second != first
    assert rows(cal, "atlas") == [(10, 20, second), (30, 40, first)]
    assert no(cal.move(first, 15, 35))
    assert no(cal.move(second, 19, 31))
    assert rows(cal, "atlas") == [(10, 20, second), (30, 40, first)]
    assert yes(cal.cancel(first))
    assert yes(cal.is_free("atlas", 30, 40))
    assert rows(cal, "atlas") == [(10, 20, second)]
    assert no(cal.move(first, 60, 70))
    assert no(cal.cancel(first))
    assert rows(cal, "atlas") == [(10, 20, second)]
    assert yes(cal.is_free("atlas", 60, 70))
    assert yes(cal.move(second, 30, 40))
    assert rows(cal, "atlas") == [(30, 40, second)]


def case_failed_move_changes_nothing(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 10, 20)
    second = cal.book("atlas", 30, 40)
    assert no(cal.move(first, 25, 35))
    assert no(cal.move(first, 30, 40))
    assert no(cal.move(second, 0, 11))
    assert rows(cal, "atlas") == [(10, 20, first), (30, 40, second)]
    assert no(cal.is_free("atlas", 10, 20))
    assert yes(cal.is_free("atlas", 20, 30))
    assert yes(cal.cancel(first))
    assert rows(cal, "atlas") == [(30, 40, second)]
    assert yes(cal.move(second, 10, 35))
    assert rows(cal, "atlas") == [(10, 35, second)]


def case_cancel(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 0, 10)
    second = cal.book("atlas", 10, 20)
    third = cal.book("atlas", 20, 30)
    other = cal.book("borealis", 10, 20)
    assert yes(cal.cancel(second))
    assert rows(cal, "atlas") == [(0, 10, first), (20, 30, third)]
    assert rows(cal, "borealis") == [(10, 20, other)]
    assert yes(cal.is_free("atlas", 10, 20))
    assert no(cal.is_free("atlas", 5, 15))
    assert no(cal.is_free("atlas", 15, 25))
    assert no(cal.is_free("borealis", 10, 20))
    assert no(cal.cancel(second))
    assert no(cal.cancel(second))
    assert rows(cal, "atlas") == [(0, 10, first), (20, 30, third)]
    again = cal.book("atlas", 10, 20)
    assert again is not None and again != second
    assert no(cal.cancel(second))
    assert no(cal.move(second, 40, 50))
    assert rows(cal, "atlas") == [(0, 10, first), (10, 20, again), (20, 30, third)]
    assert yes(cal.is_free("atlas", 40, 50))
    assert yes(cal.cancel(first))
    assert yes(cal.cancel(third))
    assert rows(cal, "atlas") == [(10, 20, again)]
    assert yes(cal.cancel(again))
    assert rows(cal, "atlas") == []
    assert yes(cal.is_free("atlas", 0, 30))
    assert rows(cal, "borealis") == [(10, 20, other)]
    assert yes(cal.cancel(other))
    assert rows(cal, "borealis") == []
    for gone in (first, second, third, again, other):
        assert no(cal.cancel(gone))
        assert no(cal.move(gone, 0, 1))
    assert rows(cal, "atlas") == []
    assert rows(cal, "borealis") == []


def case_rooms_are_independent(new_calendar):
    cal = new_calendar()
    names = ("atlas", "borealis", "Atlas", "atlas2", "atla")
    held = [cal.book(name, 10, 20) for name in names]
    assert all(key is not None for key in held)
    assert len(set(held)) == len(names)
    for name, key in zip(names, held):
        assert rows(cal, name) == [(10, 20, key)]
        assert no(cal.is_free(name, 12, 14))
        assert yes(cal.is_free(name, 20, 30))
        assert cal.book(name, 19, 21) is None
    assert yes(cal.cancel(held[0]))
    assert rows(cal, "atlas") == []
    assert yes(cal.is_free("atlas", 10, 20))
    for name, key in list(zip(names, held))[1:]:
        assert rows(cal, name) == [(10, 20, key)]
        assert no(cal.is_free(name, 10, 20))

    cal = new_calendar()
    north = cal.book("north", 10, 20)
    south = cal.book("south", 30, 40)
    assert yes(cal.move(north, 30, 40))
    assert rows(cal, "north") == [(30, 40, north)]
    assert rows(cal, "south") == [(30, 40, south)]
    assert yes(cal.is_free("north", 10, 20))
    assert yes(cal.is_free("south", 10, 20))
    assert no(cal.is_free("south", 30, 40))
    assert yes(cal.move(south, 25, 45))
    assert rows(cal, "north") == [(30, 40, north)]
    assert rows(cal, "south") == [(25, 45, south)]
    extra = cal.book("north", 40, 50)
    assert extra is not None
    assert no(cal.move(extra, 39, 49))
    assert rows(cal, "north") == [(30, 40, north), (40, 50, extra)]


def case_handles_are_never_reused(new_calendar):
    cal = new_calendar()
    seen = set()

    def fresh(room, start, end):
        key = cal.book(room, start, end)
        assert key is not None
        assert key not in seen
        seen.add(key)
        return key

    first = fresh("atlas", 0, 1)
    second = fresh("atlas", 1, 2)
    third = fresh("atlas", 2, 3)
    assert yes(cal.cancel(third))
    third = fresh("atlas", 2, 3)
    assert yes(cal.cancel(first))
    first = fresh("atlas", 0, 1)
    assert yes(cal.cancel(second))
    elsewhere = fresh("borealis", 1, 2)
    second = fresh("atlas", 1, 2)
    for room in ("borealis", "cirrus", "delta"):
        fresh(room, 0, 1)
    for key in (first, second, third, elsewhere):
        assert yes(cal.cancel(key))
    assert rows(cal, "atlas") == []
    for step in range(30):
        key = fresh("atlas", 100, 101)
        assert rows(cal, "atlas") == [(100, 101, key)]
        assert cal.book("atlas", 100, 101) is None
        assert rejects(cal.book, "atlas", 7, 7)
        assert yes(cal.cancel(key))
        assert no(cal.cancel(key))
    assert rows(cal, "atlas") == []
    last = fresh("atlas", 0, 1)
    assert rows(cal, "atlas") == [(0, 1, last)]


def case_bookings_returns_a_new_list(new_calendar):
    cal = new_calendar()
    late = cal.book("atlas", 10, 20)
    early = cal.book("atlas", 0, 5)
    expected = [(0, 5, early), (10, 20, late)]
    one = cal.bookings("atlas")
    two = cal.bookings("atlas")
    one.clear()
    assert [tuple(row) for row in two] == expected
    two.append((99, 100, late))
    two.reverse()
    assert rows(cal, "atlas") == expected
    assert no(cal.is_free("atlas", 10, 20))
    assert no(cal.is_free("atlas", 0, 5))
    added = cal.book("atlas", 99, 100)
    assert added is not None
    assert rows(cal, "atlas") == expected + [(99, 100, added)]

    blank = cal.bookings("empty-room")
    assert blank == []
    blank.append((1, 2, late))
    assert rows(cal, "empty-room") == []
    assert yes(cal.is_free("empty-room", 1, 2))
    there = cal.book("empty-room", 1, 2)
    assert there is not None
    assert rows(cal, "empty-room") == [(1, 2, there)]


def case_bookings_ordered_by_start(new_calendar):
    cal = new_calendar()
    spans = (
        (100, 200), (9, 10), (-5, -1), (10, 11), (1000, 1001), (-50, -5),
        (2, 9), (0, 2), (30, 100), (-1, 0),
    )
    held = [(start, end, cal.book("atlas", start, end)) for start, end in spans]
    assert all(row[2] is not None for row in held)
    assert len({row[2] for row in held}) == len(spans)
    noise = cal.book("borealis", 5, 6)
    assert rows(cal, "atlas") == by_start(held)
    assert rows(cal, "borealis") == [(5, 6, noise)]

    cal = new_calendar()
    held = [(n * 3, n * 3 + 2, cal.book("atlas", n * 3, n * 3 + 2)) for n in range(20, -21, -1)]
    assert all(row[2] is not None for row in held)
    assert rows(cal, "atlas") == by_start(held)
    assert yes(cal.cancel(held[5][2]))
    assert yes(cal.cancel(held[30][2]))
    remaining = [row for spot, row in enumerate(held) if spot not in (5, 30)]
    assert rows(cal, "atlas") == by_start(remaining)


def case_order_follows_moves(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 10, 20)
    second = cal.book("atlas", 30, 40)
    third = cal.book("atlas", 50, 60)
    assert yes(cal.move(first, 70, 80))
    assert rows(cal, "atlas") == [(30, 40, second), (50, 60, third), (70, 80, first)]
    assert yes(cal.move(third, 0, 5))
    assert rows(cal, "atlas") == [(0, 5, third), (30, 40, second), (70, 80, first)]
    assert yes(cal.move(second, 6, 7))
    assert rows(cal, "atlas") == [(0, 5, third), (6, 7, second), (70, 80, first)]
    assert yes(cal.move(second, 100, 200))
    assert rows(cal, "atlas") == [(0, 5, third), (70, 80, first), (100, 200, second)]
    assert yes(cal.move(first, -9, -2))
    assert rows(cal, "atlas") == [(-9, -2, first), (0, 5, third), (100, 200, second)]
    assert yes(cal.cancel(third))
    assert rows(cal, "atlas") == [(-9, -2, first), (100, 200, second)]


def case_book_rejects_bad_intervals(new_calendar):
    for start, end in BAD:
        cal = new_calendar()
        assert rejects(cal.book, "atlas", start, end)
        assert rows(cal, "atlas") == []
        late = cal.book("atlas", 10, 20)
        early = cal.book("atlas", -8, 2)
        expected = [(-8, 2, early), (10, 20, late)]
        assert rejects(cal.book, "atlas", start, end)
        assert rejects(cal.book, "empty-room", start, end)
        assert rows(cal, "atlas") == expected
        assert rows(cal, "empty-room") == []
        assert yes(cal.is_free("atlas", 2, 10))
        extra = cal.book("atlas", 2, 10)
        assert extra is not None
        assert rows(cal, "atlas") == [(-8, 2, early), (2, 10, extra), (10, 20, late)]


def case_is_free_rejects_bad_intervals(new_calendar):
    for start, end in BAD:
        cal = new_calendar()
        assert rejects(cal.is_free, "atlas", start, end)
        late = cal.book("atlas", 10, 20)
        early = cal.book("atlas", -8, 2)
        assert rejects(cal.is_free, "atlas", start, end)
        assert rejects(cal.is_free, "empty-room", start, end)
        assert rows(cal, "atlas") == [(-8, 2, early), (10, 20, late)]
        assert rows(cal, "empty-room") == []


def case_move_rejects_bad_intervals(new_calendar):
    for start, end in BAD:
        cal = new_calendar()
        late = cal.book("atlas", 10, 20)
        early = cal.book("atlas", -8, 2)
        gone = cal.book("atlas", 40, 50)
        assert yes(cal.cancel(gone))
        expected = [(-8, 2, early), (10, 20, late)]
        assert rejects(cal.move, late, start, end)
        assert rejects(cal.move, early, start, end)
        assert rejects(cal.move, gone, start, end)
        assert rows(cal, "atlas") == expected
        assert no(cal.is_free("atlas", 10, 20))
        assert no(cal.is_free("atlas", -8, 2))
        assert yes(cal.is_free("atlas", 40, 50))
        assert no(cal.move(gone, 60, 70))
        assert yes(cal.move(late, 10, 21))
        assert rows(cal, "atlas") == [(-8, 2, early), (10, 21, late)]
        assert yes(cal.cancel(early))
        assert no(cal.cancel(gone))
        assert rows(cal, "atlas") == [(10, 21, late)]


def case_handle_from_another_calendar(new_calendar):
    cal = new_calendar()
    held = cal.book("atlas", 10, 20)
    other = new_calendar()
    spare = [other.book("elsewhere", n, n + 1) for n in range(4)][-1]
    assert held is not None and spare is not None
    if spare == held:
        return
    # This calendar never handed out the spare handle, so it is not active here.
    assert no(cal.cancel(spare))
    assert no(cal.move(spare, 30, 40))
    assert rejects(cal.move, spare, 5, 5)
    assert rows(cal, "atlas") == [(10, 20, held)]
    assert rows(cal, "elsewhere") == []
    assert yes(cal.is_free("atlas", 30, 40))
    assert yes(cal.cancel(held))


def case_calendars_are_independent(new_calendar):
    one = new_calendar()
    two = new_calendar()
    first = one.book("atlas", 10, 20)
    assert first is not None
    assert rows(two, "atlas") == []
    assert yes(two.is_free("atlas", 10, 20))
    second = two.book("atlas", 15, 25)
    assert second is not None
    assert rows(one, "atlas") == [(10, 20, first)]
    assert rows(two, "atlas") == [(15, 25, second)]
    assert yes(one.is_free("atlas", 20, 25))
    assert yes(one.cancel(first))
    assert rows(one, "atlas") == []
    assert rows(two, "atlas") == [(15, 25, second)]
    assert no(two.is_free("atlas", 15, 25))
    three = new_calendar()
    assert rows(three, "atlas") == []
    assert yes(three.is_free("atlas", 15, 25))


def case_zero_and_negative_times(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", -1, 0)
    second = cal.book("atlas", 0, 1)
    third = cal.book("atlas", -7, -1)
    fourth = cal.book("atlas", 1, 5)
    assert all(key is not None for key in (first, second, third, fourth))
    assert rows(cal, "atlas") == [(-7, -1, third), (-1, 0, first), (0, 1, second), (1, 5, fourth)]
    assert no(cal.is_free("atlas", -1, 1))
    assert no(cal.is_free("atlas", 0, 1))
    assert no(cal.is_free("atlas", -1, 0))
    assert no(cal.is_free("atlas", -3, -2))
    assert yes(cal.is_free("atlas", 5, 6))
    assert yes(cal.is_free("atlas", -8, -7))
    assert cal.book("atlas", -2, 2) is None
    assert cal.book("atlas", 0, 1) is None
    assert yes(cal.cancel(second))
    assert yes(cal.is_free("atlas", 0, 1))
    assert yes(cal.move(first, 0, 1))
    assert rows(cal, "atlas") == [(-7, -1, third), (0, 1, first), (1, 5, fourth)]
    assert yes(cal.is_free("atlas", -1, 0))
    assert yes(cal.move(first, -1, 1))
    assert rows(cal, "atlas") == [(-7, -1, third), (-1, 1, first), (1, 5, fourth)]
    assert no(cal.move(first, -2, 1))
    assert no(cal.move(first, -1, 2))
    assert rows(cal, "atlas") == [(-7, -1, third), (-1, 1, first), (1, 5, fourth)]
    wide = cal.book("borealis", -5, 5)
    assert wide is not None
    assert no(cal.is_free("borealis", 0, 1))
    assert no(cal.is_free("borealis", -1, 0))
    assert yes(cal.is_free("borealis", 5, 6))
    assert yes(cal.is_free("borealis", -6, -5))


def case_queries_change_nothing(new_calendar):
    cal = new_calendar()
    held = cal.book("atlas", 10, 20)
    for step in range(5):
        assert yes(cal.is_free("atlas", 20, 30))
        assert yes(cal.is_free("atlas", 0, 10))
        assert no(cal.is_free("atlas", 5, 25))
        assert yes(cal.is_free("borealis", 10, 20))
        assert rows(cal, "atlas") == [(10, 20, held)]
        assert rows(cal, "borealis") == []
        assert cal.book("atlas", 15, 16) is None
    left = cal.book("atlas", 0, 10)
    right = cal.book("atlas", 20, 30)
    there = cal.book("borealis", 10, 20)
    assert all(key is not None for key in (left, right, there))
    assert rows(cal, "atlas") == [(0, 10, left), (10, 20, held), (20, 30, right)]
    assert rows(cal, "borealis") == [(10, 20, there)]


def chooser(seed):
    box = [seed]

    def pick(limit):
        box[0] = (box[0] * 6364136223846793005 + 1442695040888963407) % 18446744073709551616
        return (box[0] >> 33) % limit

    return pick


def simulate(new_calendar, seed, steps, low, high, longest):
    """Drive one calendar with a fixed sequence of calls and compare it with a plain model."""
    pick = chooser(seed)
    cal = new_calendar()
    active = {}
    issued = []
    seen = set()

    def span():
        start = low + pick(high - low)
        return start, start + 1 + pick(longest)

    def bad_span():
        start = low + pick(high - low)
        return start, start - pick(longest)

    def clash(room, start, end, skip):
        return any(
            key != skip and place == room and begin < end and start < finish
            for key, (place, begin, finish) in active.items()
        )

    def check():
        for room in ROOMS:
            expected = by_start(
                [(begin, finish, key) for key, (place, begin, finish) in active.items() if place == room]
            )
            assert rows(cal, room) == expected
        room = ROOMS[pick(len(ROOMS))]
        start, end = span()
        if clash(room, start, end, None):
            assert no(cal.is_free(room, start, end))
        else:
            assert yes(cal.is_free(room, start, end))

    check()
    for step in range(steps):
        action = pick(20)
        room = ROOMS[pick(len(ROOMS))]
        if action < 7:
            start, end = span()
            got = cal.book(room, start, end)
            if clash(room, start, end, None):
                assert got is None
            else:
                assert got is not None
                assert got not in seen
                seen.add(got)
                issued.append(got)
                active[got] = (room, start, end)
        elif action < 10:
            if issued:
                key = issued[pick(len(issued))]
                got = cal.cancel(key)
                if key in active:
                    assert yes(got)
                    del active[key]
                else:
                    assert no(got)
        elif action < 16:
            if issued:
                pool = list(active) if active and pick(4) else issued
                key = pool[pick(len(pool))]
                start, end = span()
                got = cal.move(key, start, end)
                if key in active and not clash(active[key][0], start, end, key):
                    assert yes(got)
                    active[key] = (active[key][0], start, end)
                else:
                    assert no(got)
        elif action < 18:
            start, end = span()
            if clash(room, start, end, None):
                assert no(cal.is_free(room, start, end))
            else:
                assert yes(cal.is_free(room, start, end))
        else:
            start, end = bad_span()
            which = pick(3)
            if which == 0:
                assert rejects(cal.book, room, start, end)
            elif which == 1:
                assert rejects(cal.is_free, room, start, end)
            elif issued:
                assert rejects(cal.move, issued[pick(len(issued))], start, end)
        check()

    for key in list(active):
        assert yes(cal.cancel(key))
        del active[key]
        check()
    for key in issued:
        assert no(cal.cancel(key))
    for room in ROOMS:
        assert rows(cal, room) == []
        assert yes(cal.is_free(room, low - longest, high + longest + 1))


def case_simulation_mixed(new_calendar):
    simulate(new_calendar, 1, 400, -12, 12, 8)
    simulate(new_calendar, 11, 400, -12, 12, 8)


def case_simulation_dense(new_calendar):
    simulate(new_calendar, 2, 400, 0, 8, 3)
    simulate(new_calendar, 12, 400, -4, 4, 2)


def case_simulation_wide(new_calendar):
    simulate(new_calendar, 3, 400, -40, 40, 15)


def case_simulation_long(new_calendar):
    simulate(new_calendar, 4, 500, -6, 6, 12)


def case_simulation_sparse(new_calendar):
    simulate(new_calendar, 5, 500, 0, 300, 4)


def test_first_bookings(new_calendar):
    guard(case_first_bookings, new_calendar)


def test_empty_calendar(new_calendar):
    guard(case_empty_calendar, new_calendar)


def test_book_overlap_rules(new_calendar):
    guard(case_book_overlap_rules, new_calendar)


def test_move_overlap_rules(new_calendar):
    guard(case_move_overlap_rules, new_calendar)


def test_many_bookings(new_calendar):
    guard(case_many_bookings, new_calendar)


def test_move_over_itself(new_calendar):
    guard(case_move_over_itself, new_calendar)


def test_move_frees_old_interval(new_calendar):
    guard(case_move_frees_old_interval, new_calendar)


def test_failed_move_changes_nothing(new_calendar):
    guard(case_failed_move_changes_nothing, new_calendar)


def test_cancel(new_calendar):
    guard(case_cancel, new_calendar)


def test_rooms_are_independent(new_calendar):
    guard(case_rooms_are_independent, new_calendar)


def test_handles_are_never_reused(new_calendar):
    guard(case_handles_are_never_reused, new_calendar)


def test_bookings_returns_a_new_list(new_calendar):
    guard(case_bookings_returns_a_new_list, new_calendar)


def test_bookings_ordered_by_start(new_calendar):
    guard(case_bookings_ordered_by_start, new_calendar)


def test_order_follows_moves(new_calendar):
    guard(case_order_follows_moves, new_calendar)


def test_book_rejects_bad_intervals(new_calendar):
    guard(case_book_rejects_bad_intervals, new_calendar)


def test_is_free_rejects_bad_intervals(new_calendar):
    guard(case_is_free_rejects_bad_intervals, new_calendar)


def test_move_rejects_bad_intervals(new_calendar):
    guard(case_move_rejects_bad_intervals, new_calendar)


def test_handle_from_another_calendar(new_calendar):
    guard(case_handle_from_another_calendar, new_calendar)


def test_calendars_are_independent(new_calendar):
    guard(case_calendars_are_independent, new_calendar)


def test_zero_and_negative_times(new_calendar):
    guard(case_zero_and_negative_times, new_calendar)


def test_queries_change_nothing(new_calendar):
    guard(case_queries_change_nothing, new_calendar)


def test_simulation_mixed(new_calendar):
    guard(case_simulation_mixed, new_calendar)


def test_simulation_dense(new_calendar):
    guard(case_simulation_dense, new_calendar)


def test_simulation_wide(new_calendar):
    guard(case_simulation_wide, new_calendar)


def test_simulation_long(new_calendar):
    guard(case_simulation_long, new_calendar)


def test_simulation_sparse(new_calendar):
    guard(case_simulation_sparse, new_calendar)
