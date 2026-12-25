"""Contract tests for the room booking calendar.

Ids are treated as opaque: they are only compared for equality and hashed.
"""

import functools
import itertools


def guarded(test):
    """Report any unexpected exception from a calendar as an assertion failure."""

    @functools.wraps(test)
    def wrapper(new_calendar):
        try:
            test(new_calendar)
        except AssertionError:
            raise
        except Exception as error:
            raise AssertionError(f"unexpected exception: {error!r}")

    return wrapper


def expect_value_error(call, *args):
    try:
        call(*args)
    except ValueError:
        return
    raise AssertionError(f"expected ValueError for {args!r}")


def overlaps(a, b, c, d):
    return a < d and c < b


def book(cal, room, start, end):
    key = cal.book(room, start, end)
    assert key is not None, (room, start, end)
    return key


@guarded
def test_every_pair_of_intervals(new_calendar):
    intervals = list(itertools.combinations(range(-2, 5), 2))
    for first, second in itertools.product(intervals, repeat=2):
        cal = new_calendar()
        a = book(cal, "r", *first)
        clash = overlaps(*first, *second)
        assert cal.is_free("r", *second) == (not clash), (first, second)
        b = cal.book("r", *second)
        assert (b is None) == clash, (first, second)
        expected = [(*first, a)]
        if not clash:
            assert a != b
            expected = sorted(expected + [(*second, b)], key=lambda row: row[0])
        assert cal.bookings("r") == expected, (first, second)


@guarded
def test_every_move_against_a_neighbour(new_calendar):
    intervals = list(itertools.combinations(range(0, 6), 2))
    for fixed, start in itertools.product(intervals, repeat=2):
        if overlaps(*fixed, *start):
            continue
        for target in intervals:
            cal = new_calendar()
            a = book(cal, "r", *fixed)
            b = book(cal, "r", *start)
            ok = not overlaps(*fixed, *target)
            assert cal.move(b, *target) is ok, (fixed, start, target)
            now = target if ok else start
            expected = sorted([(*fixed, a), (*now, b)], key=lambda row: row[0])
            assert cal.bookings("r") == expected, (fixed, start, target)
            assert cal.cancel(b) is True
            assert cal.bookings("r") == [(*fixed, a)]


@guarded
def test_new_interval_spanning_several_bookings(new_calendar):
    cal = new_calendar()
    for start in (20, 0, 40, 10, 30):
        book(cal, "r", start, start + 5)
    for start, end in itertools.combinations(range(-2, 48), 2):
        clash = any(overlaps(start, end, s, s + 5) for s in (0, 10, 20, 30, 40))
        assert cal.is_free("r", start, end) == (not clash), (start, end)


@guarded
def test_invalid_intervals_raise_and_change_nothing(new_calendar):
    cal = new_calendar()
    for start, end in ((5, 5), (6, 5), (0, 0), (0, -1)):
        expect_value_error(cal.book, "empty", start, end)
        expect_value_error(cal.is_free, "empty", start, end)
    live = book(cal, "r", 0, 10)
    gone = book(cal, "r", 20, 30)
    assert cal.cancel(gone) is True
    before = cal.bookings("r")
    for start, end in ((5, 5), (8, 2), (0, 0), (10, 0), (15, 15), (50, 40)):
        expect_value_error(cal.book, "r", start, end)
        expect_value_error(cal.is_free, "r", start, end)
        expect_value_error(cal.move, live, start, end)
        expect_value_error(cal.move, gone, start, end)
        expect_value_error(cal.move, "no-such-booking", start, end)
        assert cal.bookings("r") == before
    assert cal.bookings("empty") == []


@guarded
def test_cancel(new_calendar):
    cal = new_calendar()
    assert cal.cancel("no-such-booking") is False
    a = book(cal, "r", 1, 3)
    b = book(cal, "r", 3, 5)
    c = book(cal, "other", 1, 3)
    assert cal.cancel("no-such-booking") is False
    assert cal.cancel(a) is True
    assert cal.cancel(a) is False
    assert cal.bookings("r") == [(3, 5, b)]
    assert cal.bookings("other") == [(1, 3, c)]
    assert cal.is_free("r", 1, 3) == True
    again = book(cal, "r", 1, 3)
    assert again != a
    assert cal.cancel(a) is False
    assert cal.bookings("r") == [(1, 3, again), (3, 5, b)]


@guarded
def test_move_inactive_booking(new_calendar):
    cal = new_calendar()
    assert cal.move("no-such-booking", 1, 2) is False
    a = book(cal, "r", 1, 3)
    assert cal.cancel(a) is True
    assert cal.move(a, 1, 3) is False
    assert cal.move(a, 7, 9) is False
    assert cal.bookings("r") == []
    assert cal.is_free("r", 0, 20) == True
    assert cal.cancel(a) is False


@guarded
def test_move_stays_in_its_room_and_frees_the_old_slot(new_calendar):
    cal = new_calendar()
    other = book(cal, "a", 10, 20)
    moving = book(cal, "b", 0, 5)
    assert cal.move(moving, 10, 20) is True
    assert cal.bookings("a") == [(10, 20, other)]
    assert cal.bookings("b") == [(10, 20, moving)]
    assert cal.is_free("b", 0, 5) == True
    assert cal.is_free("b", 10, 20) == False
    assert cal.move(moving, 10, 20) is True
    assert cal.move(moving, 12, 18) is True
    assert cal.move(moving, 5, 25) is True
    assert cal.bookings("b") == [(5, 25, moving)]


@guarded
def test_rooms_are_distinct_strings(new_calendar):
    cal = new_calendar()
    rooms = ["atlas", "Atlas", "atlas ", " atlas", "atla", "atlas2", "", " ", "a,b", "\u00e9", "e\u0301"]
    keys = [book(cal, room, 1, 2) for room in rooms]
    assert len(set(keys)) == len(rooms)
    for room, key in zip(rooms, keys):
        # A freshly built string must name the same room as the literal.
        copy = "".join(list(room))
        assert cal.bookings(copy) == [(1, 2, key)], room
        assert cal.is_free(copy, 1, 2) == False, room
        assert cal.book(copy, 1, 2) is None, room


@guarded
def test_bookings_are_ordered_by_start(new_calendar):
    cal = new_calendar()
    starts = [100, 9, -50, 10, 2, 0, -3, 1000, 20]
    keys = {start: book(cal, "r", start, start + 1) for start in starts}
    assert cal.bookings("r") == [(s, s + 1, keys[s]) for s in sorted(starts)]
    assert cal.move(keys[1000], -100, -99) is True
    assert cal.bookings("r")[0] == (-100, -99, keys[1000])
    assert [row[0] for row in cal.bookings("r")] == [-100, -50, -3, 0, 2, 9, 10, 20, 100]


@guarded
def test_bookings_returns_a_new_list(new_calendar):
    cal = new_calendar()
    nothing = cal.bookings("r")
    assert nothing == []
    nothing.append("junk")
    assert cal.bookings("r") == []
    a = book(cal, "r", 1, 2)
    first = cal.bookings("r")
    second = cal.bookings("r")
    assert first is not second
    first.clear()
    assert second == [(1, 2, a)]
    assert cal.bookings("r") == [(1, 2, a)]
    second.append((5, 6, a))
    assert cal.bookings("r") == [(1, 2, a)]
    assert cal.is_free("r", 5, 6) == True
    b = book(cal, "r", 3, 4)
    assert second == [(1, 2, a), (5, 6, a)]
    assert cal.bookings("r") == [(1, 2, a), (3, 4, b)]


@guarded
def test_huge_times_are_exact(new_calendar):
    for base in (10 ** 18, -(10 ** 18), 2 ** 63, 10 ** 30):
        cal = new_calendar()
        a = book(cal, "r", base, base + 1)
        assert cal.is_free("r", base + 1, base + 2) == True
        assert cal.is_free("r", base - 1, base) == True
        assert cal.is_free("r", base, base + 1) == False
        b = book(cal, "r", base + 1, base + 2)
        assert cal.bookings("r") == [(base, base + 1, a), (base + 1, base + 2, b)]
        assert cal.move(b, base + 2, base + 3) is True


@guarded
def test_ids_are_never_reused(new_calendar):
    cal = new_calendar()
    seen = set()
    for turn in range(700):
        key = book(cal, "r" if turn % 2 else "s", 0, 1)
        assert key not in seen, turn
        seen.add(key)
        assert cal.cancel(key) is True
    for start in range(300):
        key = book(cal, "r", start, start + 1)
        assert key not in seen, start
        seen.add(key)


@guarded
def test_many_active_bookings(new_calendar):
    cal = new_calendar()
    keys = [book(cal, "r", 10 * n, 10 * n + 5) for n in range(400)]
    assert len(set(keys)) == 400
    for n in (0, 1, 150, 299, 398, 399):
        assert cal.move(keys[n], 10 * n + 1, 10 * n + 6) is True, n
        assert cal.book("r", 10 * n + 5, 10 * n + 7) is None, n
    assert [row[2] for row in cal.bookings("r")] == keys
    for key in keys:
        assert cal.cancel(key) is True
    assert cal.bookings("r") == []
    assert cal.is_free("r", 0, 5000) == True


@guarded
def test_calendars_are_independent(new_calendar):
    one = new_calendar()
    a = book(one, "r", 1, 2)
    two = new_calendar()
    assert two.bookings("r") == []
    assert two.is_free("r", 1, 2) == True
    assert two.cancel(a) is False
    assert two.move(a, 3, 4) is False
    b = book(two, "r", 1, 2)
    assert one.bookings("r") == [(1, 2, a)]
    assert two.bookings("r") == [(1, 2, b)]


def run_model(new_calendar, seed, steps, span):
    state = [seed]

    def pick(limit):
        state[0] = (state[0] * 1103515245 + 12345) % (2 ** 31)
        return (state[0] >> 16) % limit

    def interval():
        start = pick(span) - 3
        return start, start + 1 + pick(5)

    cal = new_calendar()
    rooms = ["a", "b", "c"]
    active = {}
    issued = []

    def free(room, start, end, skip=None):
        return not any(
            key != skip and other == room and overlaps(start, end, s, e)
            for key, (other, s, e) in active.items()
        )

    for step in range(steps):
        note = (seed, step)
        action = pick(10)
        room = rooms[pick(len(rooms))]
        start, end = interval()
        if action < 4:
            expected = free(room, start, end)
            key = cal.book(room, start, end)
            assert (key is not None) == expected, note
            if expected:
                assert key not in issued, note
                issued.append(key)
                active[key] = (room, start, end)
        elif action < 6 and issued:
            key = issued[pick(len(issued))]
            assert cal.cancel(key) is (key in active), note
            active.pop(key, None)
        elif action < 9 and issued:
            key = issued[pick(len(issued))]
            if key in active and pick(2):
                # Nudge the booking so that it often overlaps its old self.
                shift = pick(3) - 1
                start, end = active[key][1] + shift, active[key][2] + shift
            expected = key in active and free(active[key][0], start, end, skip=key)
            assert cal.move(key, start, end) is expected, note
            if expected:
                active[key] = (active[key][0], start, end)
        else:
            assert cal.is_free(room, start, end) == free(room, start, end), note

        for name in rooms:
            rows = [(s, e, key) for key, (other, s, e) in active.items() if other == name]
            rows.sort(key=lambda row: row[0])
            assert cal.bookings(name) == rows, note
        probe = interval()
        assert cal.is_free(room, *probe) == free(room, *probe), note


@guarded
def test_random_operations_match_a_model(new_calendar):
    for seed in range(1, 41):
        run_model(new_calendar, seed, 120, 12 + 3 * (seed % 8))
