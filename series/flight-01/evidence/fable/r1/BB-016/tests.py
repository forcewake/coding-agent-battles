"""Behavioural tests for the room booking calendar contract.

Every test runs through `guarded`, so a build that crashes fails an assertion.
Booking keys are only ever compared for equality and used as dictionary keys.
"""

import itertools


def guarded(case, new_calendar):
    """Run one case and turn any unexpected exception into a failed assertion."""
    try:
        case(new_calendar)
    except AssertionError:
        raise
    except Exception:
        raise AssertionError("the calendar raised an unexpected exception") from None


def refuses(call, *args):
    """Whether the call raises ValueError."""
    try:
        call(*args)
    except ValueError:
        return True
    return False


def rows(cal, room):
    return [tuple(row) for row in cal.bookings(room)]


# ---------------------------------------------------------------- empty state

def case_fresh_calendars(new_calendar):
    cal = new_calendar()
    for room in ("atlas", "borea", ""):
        assert rows(cal, room) == []
        assert cal.is_free(room, 0, 10) == True
        assert cal.is_free(room, -5, 5) == True
        assert cal.is_free(room, 1000, 2000) == True
        assert rows(cal, room) == []

    other = new_calendar()
    first = other.book("atlas", 1, 2)
    second = other.book("atlas", 2, 3)
    third = other.book("borea", 1, 2)
    assert first is not None and second is not None and third is not None
    assert rows(other, "atlas") == [(1, 2, first), (2, 3, second)]

    # Calendars do not share state, and a key this calendar never issued is not active.
    assert rows(cal, "atlas") == []
    assert cal.is_free("atlas", 1, 3) == True
    for key in (first, second, third):
        assert cal.cancel(key) == False
        assert cal.move(key, 5, 6) == False
        assert refuses(cal.move, key, 6, 6)
        assert refuses(cal.move, key, 7, 6)
    assert rows(cal, "atlas") == []
    assert rows(cal, "borea") == []
    assert cal.is_free("atlas", 5, 6) == True
    assert rows(other, "atlas") == [(1, 2, first), (2, 3, second)]
    assert rows(other, "borea") == [(1, 2, third)]

    mine = cal.book("atlas", 1, 2)
    assert mine is not None
    assert rows(cal, "atlas") == [(1, 2, mine)]
    assert rows(other, "atlas") == [(1, 2, first), (2, 3, second)]
    # `third` is the third key of `other`, while `cal` has issued a single key.
    assert cal.cancel(third) == False
    assert cal.move(third, 8, 9) == False
    assert rows(cal, "atlas") == [(1, 2, mine)]
    assert rows(cal, "borea") == []


# ------------------------------------------------------------- overlap shapes

CLASHING = (
    (10, 20), (12, 18), (5, 25), (5, 11), (19, 30), (10, 11), (19, 20), (9, 11),
    (19, 21), (10, 30), (0, 20), (15, 16), (9, 21), (10, 21), (9, 20),
)
TOUCHING = ((0, 10), (20, 30), (9, 10), (20, 21), (-5, 0), (25, 40), (5, 10), (3, 4))
SHIFTS = (0, -10, -15, -20, -40, 990)


def case_overlap_shapes(new_calendar):
    for shift in SHIFTS:
        low, high = 10 + shift, 20 + shift
        for start, end in CLASHING:
            start, end = start + shift, end + shift
            cal = new_calendar()
            base = cal.book("atlas", low, high)
            assert base is not None
            assert cal.is_free("atlas", start, end) == False
            assert cal.book("atlas", start, end) is None
            assert cal.is_free("atlas", start, end) == False
            assert rows(cal, "atlas") == [(low, high, base)]
            assert cal.is_free("borea", start, end) == True
        for start, end in TOUCHING:
            start, end = start + shift, end + shift
            cal = new_calendar()
            base = cal.book("atlas", low, high)
            assert base is not None
            assert cal.is_free("atlas", start, end) == True
            assert rows(cal, "atlas") == [(low, high, base)]
            key = cal.book("atlas", start, end)
            assert key is not None
            assert key != base
            assert cal.is_free("atlas", start, end) == False
            if start < low:
                assert rows(cal, "atlas") == [(start, end, key), (low, high, base)]
            else:
                assert rows(cal, "atlas") == [(low, high, base), (start, end, key)]
            assert cal.book("atlas", start, end) is None
            assert cal.book("atlas", low, high) is None


BASE = ((0, 100), (200, 210), (300, 400), (500, 501))
BUSY = (
    (50, 60), (99, 201), (150, 205), (205, 300), (100, 301), (-10, 1), (399, 400),
    (500, 501), (450, 600), (-50, 1000), (209, 210), (100, 201), (250, 301),
    (0, 100), (210, 501), (499, 501), (400, 501), (200, 201), (0, 1), (99, 100),
)
FREE = (
    (100, 200), (210, 300), (400, 500), (501, 600), (-10, 0), (150, 160),
    (100, 101), (199, 200), (299, 300), (499, 500), (501, 502),
)


def case_many_bookings(new_calendar):
    for order in itertools.permutations(BASE):
        cal = new_calendar()
        keys = {}
        for start, end in order:
            key = cal.book("atlas", start, end)
            assert key is not None
            keys[(start, end)] = key
        expected = [(start, end, keys[(start, end)]) for start, end in BASE]
        assert rows(cal, "atlas") == expected
        for start, end in BUSY:
            assert cal.is_free("atlas", start, end) == False
            assert cal.book("atlas", start, end) is None
        assert rows(cal, "atlas") == expected
        for start, end in FREE:
            assert cal.is_free("atlas", start, end) == True
            key = cal.book("atlas", start, end)
            assert key is not None
            assert cal.is_free("atlas", start, end) == False
            assert cal.cancel(key) == True
            assert cal.is_free("atlas", start, end) == True
        assert rows(cal, "atlas") == expected


def case_back_to_back_chain(new_calendar):
    cal = new_calendar()
    keys = {}
    for start in list(range(-6, 16, 2)) + list(range(-5, 16, 2)):
        assert cal.is_free("atlas", start, start + 1) == True
        key = cal.book("atlas", start, start + 1)
        assert key is not None
        assert key not in keys.values()
        keys[start] = key
    assert rows(cal, "atlas") == [(start, start + 1, keys[start]) for start in range(-6, 16)]
    for start in range(-6, 16):
        assert cal.is_free("atlas", start, start + 1) == False
        assert cal.book("atlas", start, start + 1) is None
    assert cal.book("atlas", -6, 16) is None
    assert cal.book("atlas", -20, 30) is None
    assert cal.is_free("atlas", 16, 17) == True
    assert cal.is_free("atlas", -7, -6) == True
    assert cal.cancel(keys[0]) == True
    assert cal.is_free("atlas", 0, 1) == True
    assert cal.is_free("atlas", -1, 1) == False
    assert cal.is_free("atlas", 0, 2) == False
    assert cal.book("atlas", -1, 1) is None
    again = cal.book("atlas", 0, 1)
    assert again is not None
    assert again not in keys.values()


# --------------------------------------------------------------------- rooms

ROOMS = ("atlas", "Atlas", "ATLAS", "atlas ", " atlas", "atla", "atlas2", "", " ", "0", "None")


def case_rooms_are_separate(new_calendar):
    cal = new_calendar()
    keys = []
    for position, room in enumerate(ROOMS):
        assert rows(cal, room) == []
        assert cal.is_free(room, 3, 8) == True
        key = cal.book(room, 3, 8)
        assert key is not None
        assert key not in keys
        keys.append(key)
        assert cal.is_free(room, 3, 8) == False
        assert cal.book(room, 4, 5) is None
        for later in ROOMS[position + 1:]:
            assert rows(cal, later) == []
            assert cal.is_free(later, 3, 8) == True
    for room, key in zip(ROOMS, keys):
        assert rows(cal, room) == [(3, 8, key)]

    assert cal.cancel(keys[0]) == True
    assert rows(cal, ROOMS[0]) == []
    assert cal.is_free(ROOMS[0], 3, 8) == True
    for room, key in zip(ROOMS[1:], keys[1:]):
        assert rows(cal, room) == [(3, 8, key)]
        assert cal.is_free(room, 3, 8) == False

    assert cal.move(keys[1], 20, 30) == True
    assert rows(cal, ROOMS[1]) == [(20, 30, keys[1])]
    assert rows(cal, ROOMS[0]) == []
    for room, key in zip(ROOMS[2:], keys[2:]):
        assert rows(cal, room) == [(3, 8, key)]
        assert cal.is_free(room, 20, 30) == True


# -------------------------------------------------------------------- cancel

def case_cancel(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 0, 10)
    b = cal.book("atlas", 10, 20)
    c = cal.book("atlas", 20, 30)
    d = cal.book("borea", 10, 20)
    assert None not in (a, b, c, d)
    assert cal.cancel(b) == True
    assert rows(cal, "atlas") == [(0, 10, a), (20, 30, c)]
    assert rows(cal, "borea") == [(10, 20, d)]
    assert cal.is_free("atlas", 10, 20) == True
    assert cal.is_free("atlas", 9, 20) == False
    assert cal.is_free("atlas", 10, 21) == False
    assert cal.is_free("borea", 10, 20) == False
    assert cal.cancel(b) == False
    assert cal.move(b, 40, 50) == False
    assert rows(cal, "atlas") == [(0, 10, a), (20, 30, c)]
    assert cal.is_free("atlas", 40, 50) == True

    e = cal.book("atlas", 10, 20)
    assert e is not None
    assert e not in (a, b, c, d)
    # The cancelled key must not address the booking that took its place.
    assert cal.cancel(b) == False
    assert cal.move(b, 40, 50) == False
    assert rows(cal, "atlas") == [(0, 10, a), (10, 20, e), (20, 30, c)]
    assert rows(cal, "borea") == [(10, 20, d)]

    assert cal.cancel(a) == True
    assert rows(cal, "atlas") == [(10, 20, e), (20, 30, c)]
    assert cal.cancel(c) == True
    assert rows(cal, "atlas") == [(10, 20, e)]
    assert cal.cancel(e) == True
    assert rows(cal, "atlas") == []
    assert rows(cal, "borea") == [(10, 20, d)]
    assert cal.cancel(d) == True
    assert rows(cal, "borea") == []
    for key in (a, b, c, d, e):
        assert cal.cancel(key) == False
    assert cal.is_free("atlas", 0, 30) == True
    assert cal.is_free("borea", 0, 30) == True


def case_first_booking_is_usable(new_calendar):
    cal = new_calendar()
    key = cal.book("atlas", 0, 1)
    assert key is not None
    assert rows(cal, "atlas") == [(0, 1, key)]
    assert cal.move(key, 0, 2) == True
    assert rows(cal, "atlas") == [(0, 2, key)]
    assert cal.cancel(key) == True
    assert rows(cal, "atlas") == []
    assert cal.cancel(key) == False

    cal = new_calendar()
    key = cal.book("", 0, 1)
    assert key is not None
    assert cal.cancel(key) == True
    assert cal.is_free("", 0, 1) == True


# ---------------------------------------------------------------------- keys

def case_keys_are_never_reused(new_calendar):
    cal = new_calendar()
    seen = set()
    for turn in range(45):
        room = ("atlas", "borea", "")[turn % 3]
        key = cal.book(room, 5, 9)
        assert key is not None
        assert key not in seen
        seen.add(key)
        assert rows(cal, room) == [(5, 9, key)]
        assert cal.cancel(key) == True
        assert rows(cal, room) == []

    live = []
    for turn in range(60):
        start = turn * 10
        key = cal.book("atlas", start, start + 10)
        assert key is not None
        assert key not in seen
        seen.add(key)
        live.append((start, start + 10, key))
        if turn % 3 == 0:
            gone = live.pop(0)
        elif turn % 3 == 1:
            gone = live.pop()
        else:
            gone = live.pop(len(live) // 2)
        assert cal.cancel(gone[2]) == True
        assert rows(cal, "atlas") == live
    assert len(seen) == 105

    same = [cal.book(room, 7000, 7001) for room in ("atlas", "borea", "", "Atlas")]
    for key in same:
        assert key is not None
        assert key not in seen
    assert len(set(same)) == 4


def case_keys_survive_failed_calls(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 0, 10)
    assert cal.book("atlas", 5, 15) is None
    assert refuses(cal.book, "atlas", 30, 30)
    b = cal.book("atlas", 10, 20)
    assert cal.book("atlas", 0, 20) is None
    c = cal.book("borea", 0, 10)
    assert None not in (a, b, c)
    assert a != b and a != c and b != c
    assert rows(cal, "atlas") == [(0, 10, a), (10, 20, b)]
    assert rows(cal, "borea") == [(0, 10, c)]
    assert cal.cancel(a) == True
    assert cal.cancel(b) == True
    assert cal.cancel(c) == True


# ---------------------------------------------------------------------- move

def case_move_basics(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 10, 20)
    b = cal.book("atlas", 30, 40)
    c = cal.book("borea", 50, 60)
    assert None not in (a, b, c)
    # The target is busy in another room only, and has a different length.
    assert cal.move(a, 50, 65) == True
    assert rows(cal, "atlas") == [(30, 40, b), (50, 65, a)]
    assert rows(cal, "borea") == [(50, 60, c)]
    assert cal.is_free("atlas", 10, 20) == True
    assert cal.is_free("atlas", 50, 65) == False
    assert cal.is_free("atlas", 64, 65) == False
    assert cal.is_free("atlas", 50, 51) == False
    assert cal.is_free("atlas", 65, 70) == True
    assert cal.is_free("atlas", 40, 50) == True
    assert cal.is_free("borea", 60, 65) == True
    assert cal.is_free("borea", 10, 20) == True
    assert cal.book("atlas", 55, 56) is None

    d = cal.book("atlas", 10, 20)
    assert d is not None
    assert d not in (a, b, c)
    assert rows(cal, "atlas") == [(10, 20, d), (30, 40, b), (50, 65, a)]
    assert cal.move(b, 15, 25) == False
    assert cal.move(b, 20, 30) == True
    assert rows(cal, "atlas") == [(10, 20, d), (20, 30, b), (50, 65, a)]

    assert cal.cancel(a) == True
    assert rows(cal, "atlas") == [(10, 20, d), (20, 30, b)]
    assert cal.is_free("atlas", 50, 65) == True
    assert cal.move(a, 70, 80) == False
    assert cal.move(a, 50, 65) == False
    assert rows(cal, "atlas") == [(10, 20, d), (20, 30, b)]
    assert rows(cal, "borea") == [(50, 60, c)]
    assert cal.is_free("atlas", 70, 80) == True
    assert cal.is_free("atlas", 50, 65) == True
    assert cal.cancel(a) == False

    e = cal.book("atlas", 50, 65)
    assert e is not None
    assert cal.move(a, 90, 95) == False
    assert rows(cal, "atlas") == [(10, 20, d), (20, 30, b), (50, 65, e)]


SELF_TARGETS = (
    (10, 20), (11, 21), (9, 19), (12, 18), (5, 25), (10, 11), (19, 20), (15, 30),
    (0, 15), (20, 30), (0, 10), (0, 30), (40, 45), (-30, -10), (0, 1), (29, 30),
)


def case_move_never_blocks_itself(new_calendar):
    for start, end in SELF_TARGETS:
        cal = new_calendar()
        left = cal.book("atlas", -10, 0)
        key = cal.book("atlas", 10, 20)
        right = cal.book("atlas", 30, 40)
        other = cal.book("borea", start, end)
        assert None not in (left, key, right, other)
        assert cal.move(key, start, end) == True
        moved = sorted([(-10, 0), (start, end), (30, 40)])
        names = {(-10, 0): left, (start, end): key, (30, 40): right}
        assert rows(cal, "atlas") == [(s, e, names[(s, e)]) for s, e in moved]
        assert rows(cal, "borea") == [(start, end, other)]
        assert cal.is_free("atlas", start, end) == False
        assert cal.book("atlas", start, end) is None
        assert cal.move(key, start, end) == True
        assert cal.move(key, 10, 20) == True
        assert rows(cal, "atlas") == [(-10, 0, left), (10, 20, key), (30, 40, right)]
        assert cal.cancel(key) == True
        assert rows(cal, "atlas") == [(-10, 0, left), (30, 40, right)]
        assert cal.is_free("atlas", 0, 30) == True


BLOCKED_TARGETS = (
    (30, 40), (25, 35), (35, 45), (32, 38), (20, 50), (39, 41), (29, 31), (15, 31),
    (-5, 1), (-20, 100), (-10, 0), (39, 40), (30, 31), (-1, 12), (-11, -9), (10, 31),
)


def case_move_refused_changes_nothing(new_calendar):
    for start, end in BLOCKED_TARGETS:
        cal = new_calendar()
        left = cal.book("atlas", -10, 0)
        key = cal.book("atlas", 10, 20)
        right = cal.book("atlas", 30, 40)
        other = cal.book("borea", 10, 20)
        assert None not in (left, key, right, other)
        expected = [(-10, 0, left), (10, 20, key), (30, 40, right)]
        assert cal.move(key, start, end) == False
        assert rows(cal, "atlas") == expected
        assert rows(cal, "borea") == [(10, 20, other)]
        assert cal.is_free("atlas", 10, 20) == False
        assert cal.is_free("atlas", 0, 10) == True
        assert cal.is_free("atlas", 20, 30) == True
        assert cal.book("atlas", 12, 13) is None
        assert cal.move(key, 12, 22) == True
        assert rows(cal, "atlas") == [(-10, 0, left), (12, 22, key), (30, 40, right)]
        assert cal.cancel(key) == True
        assert rows(cal, "atlas") == [(-10, 0, left), (30, 40, right)]
        assert cal.cancel(left) == True
        assert cal.cancel(right) == True
        assert rows(cal, "atlas") == []


def case_move_keeps_listing_ordered(new_calendar):
    cal = new_calendar()
    a = cal.book("atlas", 0, 10)
    b = cal.book("atlas", 20, 30)
    c = cal.book("atlas", 40, 50)
    assert None not in (a, b, c)
    assert cal.move(a, 60, 70) == True
    assert rows(cal, "atlas") == [(20, 30, b), (40, 50, c), (60, 70, a)]
    assert cal.move(c, 0, 5) == True
    assert rows(cal, "atlas") == [(0, 5, c), (20, 30, b), (60, 70, a)]
    assert cal.move(b, 100, 200) == True
    assert rows(cal, "atlas") == [(0, 5, c), (60, 70, a), (100, 200, b)]
    assert cal.move(b, -300, -200) == True
    assert rows(cal, "atlas") == [(-300, -200, b), (0, 5, c), (60, 70, a)]

    assert cal.book("atlas", 65, 66) is None
    assert cal.book("atlas", 4, 61) is None
    assert cal.book("atlas", -250, -240) is None
    assert cal.is_free("atlas", 20, 50) == True
    assert cal.is_free("atlas", 100, 200) == True
    d = cal.book("atlas", 5, 60)
    assert d is not None
    assert d not in (a, b, c)
    assert rows(cal, "atlas") == [(-300, -200, b), (0, 5, c), (5, 60, d), (60, 70, a)]
    assert cal.move(d, 4, 60) == False
    assert cal.move(d, 5, 61) == False
    assert cal.move(a, 59, 70) == False
    assert cal.move(c, -200, 5) == True
    assert rows(cal, "atlas") == [(-300, -200, b), (-200, 5, c), (5, 60, d), (60, 70, a)]


# ------------------------------------------------------------ invalid spans

INVALID = (
    (5, 5), (15, 15), (12, 11), (25, 5), (50, 50), (60, 50), (0, 0), (0, -1),
    (-3, -3), (-2, -7), (20, 10), (11, 10), (1000, 999), (15, 12), (10, 10), (20, 20),
)


def case_invalid_spans(new_calendar):
    cal = new_calendar()
    blank = new_calendar()
    a = cal.book("atlas", 10, 20)
    gone = cal.book("atlas", 30, 40)
    assert a is not None and gone is not None
    assert cal.cancel(gone) == True
    expected = [(10, 20, a)]
    for start, end in INVALID:
        assert refuses(cal.book, "atlas", start, end)
        assert refuses(cal.book, "borea", start, end)
        assert refuses(cal.is_free, "atlas", start, end)
        assert refuses(cal.is_free, "borea", start, end)
        assert refuses(cal.move, a, start, end)
        assert refuses(cal.move, gone, start, end)
        assert rows(cal, "atlas") == expected
        assert rows(cal, "borea") == []
        assert refuses(blank.book, "atlas", start, end)
        assert refuses(blank.is_free, "atlas", start, end)
        assert refuses(blank.move, a, start, end)
        assert rows(blank, "atlas") == []
    assert cal.is_free("atlas", 10, 20) == False
    assert cal.is_free("atlas", 20, 30) == True
    assert cal.is_free("atlas", 0, 10) == True
    assert cal.is_free("atlas", 30, 40) == True
    assert cal.is_free("borea", 0, 100) == True
    assert cal.cancel(gone) == False
    assert cal.move(gone, 30, 40) == False
    assert cal.move(a, 11, 21) == True
    assert rows(cal, "atlas") == [(11, 21, a)]
    b = cal.book("atlas", 0, 11)
    assert b is not None
    assert b not in (a, gone)
    assert cal.cancel(a) == True
    assert rows(cal, "atlas") == [(0, 11, b)]


# ------------------------------------------------------------------- listing

SPANS = (
    (100, 200), (2, 9), (10, 11), (-50, -40), (9, 10), (-7, 0), (0, 2),
    (1000, 1001), (300, 999), (-40, -7), (11, 100),
)


def case_listing(new_calendar):
    cal = new_calendar()
    keys = {}
    for start, end in SPANS:
        key = cal.book("atlas", start, end)
        assert key is not None
        keys[(start, end)] = key
    other = cal.book("borea", 0, 5)
    assert other is not None
    expected = [(start, end, keys[(start, end)]) for start, end in sorted(SPANS)]
    assert rows(cal, "atlas") == expected
    assert rows(cal, "borea") == [(0, 5, other)]

    # Each call hands out a list of its own.
    first = cal.bookings("atlas")
    second = cal.bookings("atlas")
    assert first is not second
    assert [tuple(row) for row in first] == expected
    del first[:]
    first.append((0, 1, other))
    second.reverse()
    second.pop()
    assert rows(cal, "atlas") == expected
    assert rows(cal, "borea") == [(0, 5, other)]
    assert cal.is_free("atlas", 100, 200) == False
    assert cal.book("atlas", 150, 160) is None
    assert cal.book("atlas", 1000, 1001) is None

    assert cal.cancel(keys[(10, 11)]) == True
    assert cal.cancel(keys[(-50, -40)]) == True
    assert cal.cancel(keys[(1000, 1001)]) == True
    remaining = [row for row in expected if (row[0], row[1]) not in ((10, 11), (-50, -40), (1000, 1001))]
    assert rows(cal, "atlas") == remaining
    assert rows(cal, "borea") == [(0, 5, other)]
    assert rows(cal, "cedar") == []


# ------------------------------------------------------ comparison to a model

def chooser(seed):
    state = [seed]

    def draw(limit):
        state[0] = (state[0] * 48271) % 2147483647
        return state[0] % limit

    return draw


def simulate(new_calendar, seed, rooms, low, high, width, steps):
    """Drive the calendar with a fixed pseudo-random script and check every answer."""
    draw = chooser(seed)
    cal = new_calendar()
    active = {}
    issued = []

    def clash(room, start, end, ignored):
        for key, (name, low_edge, high_edge) in active.items():
            if name == room and low_edge < end and start < high_edge and key not in ignored:
                return True
        return False

    def span():
        start = low + draw(high - low)
        if draw(7) == 0:
            return start, start - draw(3)
        return start, start + 1 + draw(width)

    def pick():
        live = list(active)
        if live and draw(4):
            return live[draw(len(live))]
        return issued[draw(len(issued))]

    for step in range(steps):
        action = draw(10)
        room = rooms[draw(len(rooms))]
        start, end = span()
        valid = start < end

        if action < 4 or not issued:
            if not valid:
                assert refuses(cal.book, room, start, end)
            else:
                key = cal.book(room, start, end)
                if clash(room, start, end, ()):
                    assert key is None
                else:
                    assert key is not None
                    assert key not in issued
                    issued.append(key)
                    active[key] = (room, start, end)
        elif action < 6:
            key = pick()
            assert cal.cancel(key) == (key in active)
            active.pop(key, None)
        elif action < 9:
            key = pick()
            if not valid:
                assert refuses(cal.move, key, start, end)
            elif key in active and not clash(active[key][0], start, end, (key,)):
                assert cal.move(key, start, end) == True
                active[key] = (active[key][0], start, end)
            else:
                assert cal.move(key, start, end) == False
        else:
            if not valid:
                assert refuses(cal.is_free, room, start, end)
            else:
                assert cal.is_free(room, start, end) == (not clash(room, start, end, ()))

        probe_room = rooms[draw(len(rooms))]
        probe_start = low - 2 + draw(high - low + 4)
        probe_end = probe_start + 1 + draw(width)
        assert cal.is_free(probe_room, probe_start, probe_end) == (
            not clash(probe_room, probe_start, probe_end, ())
        )

        for name in rooms:
            expected = sorted((s, e) for r, s, e in active.values() if r == name)
            listed = rows(cal, name)
            assert len(listed) == len(expected)
            for row, edges in zip(listed, expected):
                assert len(row) == 3
                assert (row[0], row[1]) == edges
                assert row[2] in active
                assert active[row[2]] == (name, edges[0], edges[1])


def case_model_dense(new_calendar):
    for seed in (11, 4242, 987654):
        simulate(new_calendar, seed, ("atlas", "borea"), 0, 12, 4, 400)


def case_model_single_room(new_calendar):
    for seed in (7, 31337, 20240229):
        simulate(new_calendar, seed, ("atlas",), 0, 7, 3, 400)


def case_model_negative_times(new_calendar):
    for seed in (5, 60606, 1234567):
        simulate(new_calendar, seed, ("x", "", "X"), -10, 10, 6, 400)


def case_model_wide(new_calendar):
    for seed in (3, 777, 55555):
        simulate(new_calendar, seed, ("atlas", "atlas2"), -60, 300, 45, 400)


# --------------------------------------------------------------------- tests

def test_fresh_calendars_are_empty_and_independent(new_calendar):
    guarded(case_fresh_calendars, new_calendar)


def test_overlap_shapes_around_one_booking(new_calendar):
    guarded(case_overlap_shapes, new_calendar)


def test_overlap_against_many_bookings_in_any_order(new_calendar):
    guarded(case_many_bookings, new_calendar)


def test_back_to_back_chain(new_calendar):
    guarded(case_back_to_back_chain, new_calendar)


def test_rooms_are_separate(new_calendar):
    guarded(case_rooms_are_separate, new_calendar)


def test_cancel(new_calendar):
    guarded(case_cancel, new_calendar)


def test_first_booking_is_usable(new_calendar):
    guarded(case_first_booking_is_usable, new_calendar)


def test_keys_are_never_reused(new_calendar):
    guarded(case_keys_are_never_reused, new_calendar)


def test_keys_survive_failed_calls(new_calendar):
    guarded(case_keys_survive_failed_calls, new_calendar)


def test_move_basics(new_calendar):
    guarded(case_move_basics, new_calendar)


def test_move_never_blocks_itself(new_calendar):
    guarded(case_move_never_blocks_itself, new_calendar)


def test_move_refused_changes_nothing(new_calendar):
    guarded(case_move_refused_changes_nothing, new_calendar)


def test_move_keeps_listing_ordered(new_calendar):
    guarded(case_move_keeps_listing_ordered, new_calendar)


def test_invalid_spans_raise_first_and_change_nothing(new_calendar):
    guarded(case_invalid_spans, new_calendar)


def test_listing(new_calendar):
    guarded(case_listing, new_calendar)


def test_model_dense(new_calendar):
    guarded(case_model_dense, new_calendar)


def test_model_single_room(new_calendar):
    guarded(case_model_single_room, new_calendar)


def test_model_negative_times(new_calendar):
    guarded(case_model_negative_times, new_calendar)


def test_model_wide(new_calendar):
    guarded(case_model_wide, new_calendar)
