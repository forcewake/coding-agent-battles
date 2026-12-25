"""Behavioural tests for the booking calendar contract."""

import functools
import itertools


# --- helpers ---------------------------------------------------------------

def contract_test(test):
    """Report an unexpected exception from the calendar as a failed assertion."""
    @functools.wraps(test)
    def run(new_calendar):
        problem = None
        try:
            test(new_calendar)
        except AssertionError:
            raise
        except Exception as error:
            problem = repr(error)
        assert problem is None, "unexpected exception: " + str(problem)
    return run


def rejects(function, *args):
    """The call must raise ValueError."""
    raised = False
    try:
        function(*args)
    except ValueError:
        raised = True
    assert raised, "expected ValueError for " + repr(args)


def rows(cal, room):
    return [tuple(row) for row in cal.bookings(room)]


def booked(cal, room, start, end):
    key = cal.book(room, start, end)
    assert key is not None, "refused a free interval"
    return key


def overlap(a, b):
    return a[0] < b[1] and b[0] < a[1]


def spans(low, high):
    return list(itertools.combinations(range(low, high + 1), 2))


# --- book and is_free ------------------------------------------------------

@contract_test
def test_every_pair_of_intervals(new_calendar):
    for base in (0, 10 ** 6):
        for a, b in itertools.product(spans(base - 3, base + 3), repeat=2):
            cal = new_calendar()
            first = booked(cal, "atlas", *a)
            clash = overlap(a, b)
            assert bool(cal.is_free("atlas", *b)) == (not clash)
            assert rows(cal, "atlas") == [(a[0], a[1], first)]
            second = cal.book("atlas", *b)
            assert (second is None) == clash
            expected = [(a[0], a[1], first)]
            if not clash:
                assert second != first
                expected.append((b[0], b[1], second))
                expected.sort(key=lambda row: row[0])
            assert rows(cal, "atlas") == expected


@contract_test
def test_gap_between_bookings(new_calendar):
    for span in spans(0, 12):
        cal = new_calendar()
        taken = [(1, 3), (9, 11), (5, 7)]
        for item in taken:
            booked(cal, "atlas", *item)
        clash = any(overlap(span, item) for item in taken)
        assert bool(cal.is_free("atlas", *span)) == (not clash)
        assert (cal.book("atlas", *span) is None) == clash
        assert len(rows(cal, "atlas")) == (3 if clash else 4)


@contract_test
def test_empty_calendar(new_calendar):
    cal = new_calendar()
    assert cal.is_free("atlas", 0, 1)
    assert rows(cal, "atlas") == []
    assert cal.is_free("atlas", -5, 5)
    assert rows(cal, "atlas") == []
    booked(cal, "atlas", 0, 1)


@contract_test
def test_large_times(new_calendar):
    cal = new_calendar()
    big = 10 ** 12
    a = booked(cal, "atlas", big, big + 10)
    b = booked(cal, "atlas", -big, -big + 10)
    c = booked(cal, "atlas", -big + 10, big)
    assert cal.book("atlas", 0, 1) is None
    assert not cal.is_free("atlas", big + 9, big + 10)
    assert cal.is_free("atlas", big + 10, big + 11)
    assert rows(cal, "atlas") == [
        (-big, -big + 10, b), (-big + 10, big, c), (big, big + 10, a)]


# --- rooms -----------------------------------------------------------------

@contract_test
def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    names = ["atlas", "Atlas", "atlas ", " atlas", "atlas2", "atl", "", "1", "01", "borealis"]
    ids = {}
    for name in names:
        assert cal.is_free(name, 9, 12)
        assert rows(cal, name) == []
        ids[name] = booked(cal, name, 9, 12)
    assert len(set(ids.values())) == len(names)
    for name in names:
        assert rows(cal, name) == [(9, 12, ids[name])]
        assert not cal.is_free(name, 10, 11)
    assert cal.cancel(ids["atlas"]) is True
    assert rows(cal, "atlas") == []
    assert cal.is_free("atlas", 9, 12)
    assert cal.move(ids["Atlas"], 10, 14) is True
    assert rows(cal, "Atlas") == [(10, 14, ids["Atlas"])]
    assert rows(cal, "atlas") == []
    for name in names[2:]:
        assert rows(cal, name) == [(9, 12, ids[name])]
        assert cal.book(name, 11, 13) is None


@contract_test
def test_room_compared_by_value(new_calendar):
    cal = new_calendar()
    key = booked(cal, "atlas room", 1, 5)
    same = " ".join(["atlas", "room"])
    assert not cal.is_free(same, 1, 5)
    assert cal.book(same, 4, 6) is None
    assert rows(cal, same) == [(1, 5, key)]


@contract_test
def test_calendars_are_independent(new_calendar):
    one, two = new_calendar(), new_calendar()
    a = booked(one, "atlas", 1, 5)
    assert two.is_free("atlas", 1, 5)
    assert rows(two, "atlas") == []
    b = booked(two, "atlas", 2, 6)
    assert one.cancel(a) is True
    assert rows(one, "atlas") == []
    assert rows(two, "atlas") == [(2, 6, b)]
    assert rows(new_calendar(), "atlas") == []


# --- cancel ----------------------------------------------------------------

@contract_test
def test_cancel_frees_only_its_interval(new_calendar):
    for victim in range(4):
        cal = new_calendar()
        slots = [(4, 6), (0, 2), (2, 4), (6, 9)]
        ids = [booked(cal, "atlas", *slot) for slot in slots]
        other = booked(cal, "borealis", *slots[victim])
        assert cal.cancel(ids[victim]) is True
        left = [(s, e, k) for (s, e), k in zip(slots, ids) if k != ids[victim]]
        left.sort(key=lambda row: row[0])
        assert rows(cal, "atlas") == left
        for index, slot in enumerate(slots):
            assert bool(cal.is_free("atlas", *slot)) == (index == victim)
        assert rows(cal, "borealis") == [slots[victim] + (other,)]
        assert cal.cancel(ids[victim]) is False
        assert rows(cal, "atlas") == left


@contract_test
def test_stale_id_does_not_touch_replacement(new_calendar):
    cal = new_calendar()
    old = booked(cal, "atlas", 1, 3)
    assert cal.cancel(old) is True
    new = booked(cal, "atlas", 1, 3)
    assert new != old
    assert cal.cancel(old) is False
    assert cal.move(old, 5, 6) is False
    assert cal.move(old, 1, 3) is False
    assert rows(cal, "atlas") == [(1, 3, new)]
    assert cal.is_free("atlas", 5, 6)
    assert cal.cancel(new) is True
    assert cal.cancel(new) is False
    assert cal.cancel(old) is False


@contract_test
def test_ids_from_listing_work(new_calendar):
    cal = new_calendar()
    booked(cal, "atlas", 1, 3)
    booked(cal, "atlas", 5, 7)
    assert cal.move(rows(cal, "atlas")[0][2], 8, 9) is True
    assert [row[:2] for row in rows(cal, "atlas")] == [(5, 7), (8, 9)]
    assert cal.cancel(rows(cal, "atlas")[0][2]) is True
    assert [row[:2] for row in rows(cal, "atlas")] == [(8, 9)]


# --- ids -------------------------------------------------------------------

@contract_test
def test_ids_never_reused(new_calendar):
    cal = new_calendar()
    seen = set()
    for turn in range(400):
        key = booked(cal, "atlas", 1, 3)
        assert key not in seen
        seen.add(key)
        if turn % 3 == 0:
            assert cal.move(key, 2, 5) is True
        if turn % 5 == 0:
            assert cal.book("atlas", 2, 3) is None
        assert cal.cancel(key) is True


@contract_test
def test_ids_not_reused_with_others_active(new_calendar):
    for order in itertools.permutations(range(4)):
        cal = new_calendar()
        ids = [booked(cal, "atlas", n, n + 1) for n in range(4)]
        for n in order:
            assert cal.cancel(ids[n]) is True
            ids.append(booked(cal, "borealis", len(ids), len(ids) + 1))
            ids.append(booked(cal, "atlas", n, n + 1))
            assert len(set(ids)) == len(ids)
        for key in ids[:4]:
            assert cal.cancel(key) is False
        for key in ids[4:8]:
            cal.cancel(key)
        fresh = booked(cal, "cygnus", 0, 1)
        assert fresh not in ids


# --- move ------------------------------------------------------------------

@contract_test
def test_every_small_move(new_calendar):
    options = spans(-2, 3)
    for own, other in itertools.product(options, repeat=2):
        if overlap(own, other):
            continue
        for target in options:
            for own_first in (True, False):
                cal = new_calendar()
                if own_first:
                    a = booked(cal, "atlas", *own)
                    b = booked(cal, "atlas", *other)
                else:
                    b = booked(cal, "atlas", *other)
                    a = booked(cal, "atlas", *own)
                works = not overlap(target, other)
                assert cal.move(a, *target) is works
                now = target if works else own
                expected = sorted([now + (a,), other + (b,)], key=lambda row: row[0])
                assert rows(cal, "atlas") == expected


@contract_test
def test_move_frees_old_and_takes_new(new_calendar):
    cal = new_calendar()
    a = booked(cal, "atlas", 0, 4)
    assert cal.move(a, 2, 6) is True
    assert cal.is_free("atlas", 0, 2)
    assert not cal.is_free("atlas", 2, 3)
    assert not cal.is_free("atlas", 5, 6)
    assert cal.is_free("atlas", 6, 8)
    b = booked(cal, "atlas", 0, 2)
    assert cal.book("atlas", 5, 7) is None
    assert cal.move(a, 2, 6) is True
    assert cal.move(a, 3, 4) is True
    assert cal.move(a, 2, 9) is True
    assert rows(cal, "atlas") == [(0, 2, b), (2, 9, a)]
    assert cal.cancel(a) is True
    assert cal.is_free("atlas", 2, 9)
    assert rows(cal, "atlas") == [(0, 2, b)]


@contract_test
def test_failed_move_changes_nothing(new_calendar):
    cal = new_calendar()
    a = booked(cal, "atlas", 0, 2)
    b = booked(cal, "atlas", 4, 6)
    c = booked(cal, "atlas", 8, 10)
    before = [(0, 2, a), (4, 6, b), (8, 10, c)]
    for key, start, end in [(a, 5, 7), (a, 4, 6), (a, 3, 11), (a, 1, 5), (b, 1, 9),
                            (b, 5, 9), (b, 1, 5), (c, 0, 10), (c, 5, 9)]:
        assert cal.move(key, start, end) is False
        assert rows(cal, "atlas") == before
        assert not cal.is_free("atlas", 0, 2)
        assert not cal.is_free("atlas", 4, 6)
        assert not cal.is_free("atlas", 8, 10)
        assert cal.is_free("atlas", 2, 4)
        assert cal.is_free("atlas", 6, 8)
    assert cal.move(a, 2, 4) is True
    assert cal.cancel(b) is True
    assert cal.move(c, 4, 7) is True
    assert rows(cal, "atlas") == [(2, 4, a), (4, 7, c)]


@contract_test
def test_move_ignores_other_rooms_and_stays_put(new_calendar):
    cal = new_calendar()
    a = booked(cal, "atlas", 0, 2)
    b = booked(cal, "borealis", 4, 6)
    assert cal.move(a, 4, 6) is True
    assert rows(cal, "atlas") == [(4, 6, a)]
    assert rows(cal, "borealis") == [(4, 6, b)]
    assert cal.is_free("borealis", 0, 2)


@contract_test
def test_move_cancelled_booking(new_calendar):
    cal = new_calendar()
    a = booked(cal, "atlas", 0, 2)
    b = booked(cal, "atlas", 4, 6)
    assert cal.cancel(a) is True
    assert cal.move(a, 0, 2) is False
    assert cal.move(a, 8, 9) is False
    assert cal.move(a, 4, 6) is False
    assert rows(cal, "atlas") == [(4, 6, b)]
    assert cal.is_free("atlas", 0, 2)
    assert cal.is_free("atlas", 8, 9)
    assert cal.cancel(a) is False


# --- invalid intervals -----------------------------------------------------

@contract_test
def test_invalid_intervals_raise_and_change_nothing(new_calendar):
    cal = new_calendar()
    a = booked(cal, "atlas", 0, 10)
    b = booked(cal, "atlas", 1000, 1010)
    gone = booked(cal, "atlas", 20, 30)
    assert cal.cancel(gone) is True
    before = [(0, 10, a), (1000, 1010, b)]
    bad = [(5, 5), (0, 0), (10, 10), (7, 3), (15, 15), (16, 15), (10, 0), (25, 20),
           (-1, -1), (-1, -2), (1, -1), (1005, 1005), (1010, 1000), (5000, 5000), (5000, 1)]
    for start, end in bad:
        for room in ("atlas", "borealis"):
            rejects(cal.book, room, start, end)
            rejects(cal.is_free, room, start, end)
        for key in (a, b, gone):
            rejects(cal.move, key, start, end)
        assert rows(cal, "atlas") == before
        assert rows(cal, "borealis") == []
    assert not cal.is_free("atlas", 0, 1)
    assert not cal.is_free("atlas", 9, 10)
    assert cal.is_free("atlas", 10, 1000)
    assert cal.cancel(gone) is False
    assert cal.cancel(a) is True
    assert cal.cancel(b) is True


# --- bookings --------------------------------------------------------------

@contract_test
def test_listing_is_ordered_by_start(new_calendar):
    starts = [100, 9, -20, 1000, 10, 0, -3, 99, 20, 11]
    for shift in range(len(starts)):
        cal = new_calendar()
        expected = []
        for start in starts[shift:] + starts[:shift]:
            expected.append((start, start + 1, booked(cal, "atlas", start, start + 1)))
            expected.sort(key=lambda row: row[0])
            assert rows(cal, "atlas") == expected
        start, end, key = expected.pop(0)
        assert cal.move(key, 500, 510) is True
        expected.append((500, 510, key))
        expected.sort(key=lambda row: row[0])
        assert rows(cal, "atlas") == expected


@contract_test
def test_listing_is_a_new_list(new_calendar):
    cal = new_calendar()
    cal.bookings("atlas").append((1, 2, "junk"))
    assert rows(cal, "atlas") == []
    assert cal.is_free("atlas", 1, 2)
    a = booked(cal, "atlas", 1, 3)
    b = booked(cal, "atlas", 5, 7)
    full = [(1, 3, a), (5, 7, b)]
    listing = cal.bookings("atlas")
    assert listing is not cal.bookings("atlas")
    listing.reverse()
    listing.pop()
    listing.append((8, 9, a))
    assert rows(cal, "atlas") == full
    cal.bookings("atlas").clear()
    assert rows(cal, "atlas") == full
    assert not cal.is_free("atlas", 1, 3)
    assert cal.is_free("atlas", 8, 9)
    snapshot = cal.bookings("atlas")
    c = booked(cal, "atlas", 3, 5)
    assert cal.move(a, 10, 12) is True
    assert cal.cancel(b) is True
    assert [tuple(row) for row in snapshot] == full
    assert rows(cal, "atlas") == [(3, 5, c), (10, 12, a)]


@contract_test
def test_many_bookings(new_calendar):
    cal = new_calendar()
    count = 150
    order = [(n * 67) % count for n in range(count)]
    ids = {n: booked(cal, "atlas", 2 * n, 2 * n + 2) for n in order}
    assert len(set(ids.values())) == count
    assert rows(cal, "atlas") == [(2 * n, 2 * n + 2, ids[n]) for n in range(count)]
    for n in range(count):
        assert cal.book("atlas", 2 * n + 1, 2 * n + 2) is None
    for n in range(0, count, 2):
        assert cal.cancel(ids[n]) is True
    assert rows(cal, "atlas") == [(2 * n, 2 * n + 2, ids[n]) for n in range(1, count, 2)]


# --- long mixed histories against a simple model ---------------------------

@contract_test
def test_mixed_histories(new_calendar):
    rooms = ("atlas", "borealis")
    for seed in range(40):
        state = [seed * 7919 + 17]

        def pick(limit):
            state[0] = (state[0] * 1103515245 + 12345) % 2 ** 31
            return (state[0] >> 12) % limit

        cal = new_calendar()
        active, issued = {}, []

        def clashes(room, span, ignore=None):
            return any(k != ignore and r == room and overlap(span, (s, e))
                       for k, (r, s, e) in active.items())

        for _ in range(120):
            action = pick(10)
            room = rooms[pick(2)]
            start = pick(24) - 6
            span = (start, start + 1 + pick(5))
            if action < 4:
                key = cal.book(room, *span)
                assert (key is None) == clashes(room, span)
                if key is not None:
                    assert key not in issued
                    issued.append(key)
                    active[key] = (room,) + span
            elif action < 6 and issued:
                key = issued[pick(len(issued))]
                assert cal.cancel(key) is (key in active)
                active.pop(key, None)
            elif action < 9 and issued:
                key = issued[pick(len(issued))]
                works = key in active and not clashes(active[key][0], span, key)
                assert cal.move(key, *span) is works
                if works:
                    active[key] = (active[key][0],) + span
            else:
                assert bool(cal.is_free(room, *span)) == (not clashes(room, span))
            for name in rooms:
                expected = [(s, e, k) for k, (r, s, e) in active.items() if r == name]
                expected.sort(key=lambda row: row[0])
                assert rows(cal, name) == expected
