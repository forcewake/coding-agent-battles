"""Behavioural tests for the room booking calendar contract."""

import functools
import itertools


# ---------------------------------------------------------------- helpers

def guarded(test):
    """Report any crash of the calendar under test as an assertion failure."""

    @functools.wraps(test)
    def run(new_calendar):
        try:
            test(new_calendar)
        except AssertionError:
            raise
        except Exception as error:
            raise AssertionError("unexpected exception: " + repr(error))

    return run


def raises_value_error(call):
    try:
        call()
    except ValueError:
        return True
    return False


def overlaps(a_start, a_end, b_start, b_end):
    return a_start < b_end and b_start < a_end


def intervals(low, high):
    return list(itertools.combinations(range(low, high), 2))


def booked(cal, room, start, end):
    booking_id = cal.book(room, start, end)
    assert booking_id is not None
    return booking_id


def expected_listing(model, room):
    rows = [(s, e, key) for key, (r, s, e) in model.items() if r == room]
    return sorted(rows, key=lambda row: row[0])


# ---------------------------------------------------------------- tests

@guarded
def test_empty_calendar(new_calendar):
    cal = new_calendar()
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 1) is True
    for unknown in (0, 1, -1, "1", "", "missing", (1, 2), None):
        assert cal.cancel(unknown) is False
        assert cal.move(unknown, 1, 2) is False
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 1, 2) is True


@guarded
def test_calendars_are_independent(new_calendar):
    first = new_calendar()
    a = booked(first, "atlas", 1, 5)
    second = new_calendar()
    assert second.bookings("atlas") == []
    assert second.is_free("atlas", 1, 5) is True
    assert second.cancel(a) is False
    assert second.move(a, 6, 7) is False
    booked(second, "atlas", 1, 5)
    assert first.bookings("atlas") == [(1, 5, a)]


@guarded
def test_book_against_one_booking_exhaustively(new_calendar):
    for start, end in intervals(0, 10):
        cal = new_calendar()
        a = booked(cal, "atlas", 3, 6)
        free = not overlaps(start, end, 3, 6)
        assert cal.is_free("atlas", start, end) is free
        assert cal.bookings("atlas") == [(3, 6, a)]
        b = cal.book("atlas", start, end)
        if free:
            assert b is not None and b != a
            assert cal.bookings("atlas") == sorted(
                [(3, 6, a), (start, end, b)], key=lambda row: row[0])
        else:
            assert b is None
            assert cal.bookings("atlas") == [(3, 6, a)]


@guarded
def test_queries_against_several_bookings(new_calendar):
    cal = new_calendar()
    taken = [(10, 12), (2, 4), (6, 8), (4, 5), (15, 22)]
    for start, end in taken:
        booked(cal, "atlas", start, end)
    for start, end in intervals(0, 25):
        free = not any(overlaps(start, end, s, e) for s, e in taken)
        assert cal.is_free("atlas", start, end) is free


@guarded
def test_move_exhaustively(new_calendar):
    for start, end in intervals(0, 14):
        cal = new_calendar()
        a = booked(cal, "atlas", 2, 4)
        b = booked(cal, "atlas", 6, 8)
        c = booked(cal, "atlas", 10, 12)
        model = {a: ("atlas", 2, 4), b: ("atlas", 6, 8), c: ("atlas", 10, 12)}
        allowed = not overlaps(start, end, 2, 4) and not overlaps(start, end, 10, 12)
        assert cal.move(b, start, end) is allowed
        if allowed:
            model[b] = ("atlas", start, end)
        assert cal.bookings("atlas") == expected_listing(model, "atlas")
        for s, e in intervals(0, 15):
            free = not any(overlaps(s, e, x, y) for _, x, y in model.values())
            assert cal.is_free("atlas", s, e) is free


@guarded
def test_invalid_intervals_raise_first_and_change_nothing(new_calendar):
    cal = new_calendar()
    for start, end in ((5, 5), (6, 5), (0, -1)):
        assert raises_value_error(lambda: cal.book("atlas", start, end))
        assert raises_value_error(lambda: cal.is_free("atlas", start, end))
        assert raises_value_error(lambda: cal.move("missing", start, end))
    a = booked(cal, "atlas", 1, 10)
    gone = booked(cal, "atlas", 20, 30)
    assert cal.cancel(gone) is True
    for start, end in ((5, 5), (6, 5), (1, 1), (10, 10), (10, 1), (25, 25), (40, 30)):
        assert raises_value_error(lambda: cal.book("atlas", start, end))
        assert raises_value_error(lambda: cal.book("empty", start, end))
        assert raises_value_error(lambda: cal.is_free("atlas", start, end))
        assert raises_value_error(lambda: cal.is_free("empty", start, end))
        assert raises_value_error(lambda: cal.move(a, start, end))
        assert raises_value_error(lambda: cal.move(gone, start, end))
        assert cal.bookings("atlas") == [(1, 10, a)]
        assert cal.bookings("empty") == []


@guarded
def test_cancel_frees_only_that_booking(new_calendar):
    cal = new_calendar()
    a = booked(cal, "atlas", 1, 2)
    b = booked(cal, "atlas", 2, 3)
    c = booked(cal, "atlas", 3, 4)
    d = booked(cal, "borealis", 2, 3)
    assert cal.cancel(b) is True
    assert cal.cancel(b) is False
    assert cal.bookings("atlas") == [(1, 2, a), (3, 4, c)]
    assert cal.bookings("borealis") == [(2, 3, d)]
    assert cal.is_free("atlas", 2, 3) is True
    assert cal.is_free("atlas", 1, 3) is False
    assert cal.is_free("borealis", 2, 3) is False
    e = booked(cal, "atlas", 2, 3)
    assert e != b
    assert cal.cancel(b) is False
    assert cal.move(b, 8, 9) is False
    assert cal.bookings("atlas") == [(1, 2, a), (2, 3, e), (3, 4, c)]
    for booking_id in (a, e, c):
        assert cal.cancel(booking_id) is True
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 10) is True
    assert cal.bookings("borealis") == [(2, 3, d)]
    assert cal.cancel(d) is True
    assert cal.bookings("borealis") == []


@guarded
def test_cancelled_booking_cannot_be_moved(new_calendar):
    cal = new_calendar()
    a = booked(cal, "atlas", 1, 3)
    assert cal.cancel(a) is True
    assert cal.move(a, 1, 3) is False
    assert cal.move(a, 5, 7) is False
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 10) is True
    assert cal.cancel(a) is False


@guarded
def test_successful_move_keeps_identity_and_room(new_calendar):
    cal = new_calendar()
    a = booked(cal, "atlas", 1, 5)
    assert cal.move(a, 1, 5) is True
    assert cal.move(a, 2, 4) is True
    assert cal.move(a, 0, 8) is True
    assert cal.move(a, 4, 12) is True
    assert cal.bookings("atlas") == [(4, 12, a)]
    b = booked(cal, "atlas", 1, 4)
    assert b != a
    assert cal.move(a, 20, 22) is True
    assert cal.bookings("atlas") == [(1, 4, b), (20, 22, a)]
    assert cal.is_free("atlas", 4, 20) is True
    assert cal.is_free("atlas", 21, 23) is False
    assert cal.book("atlas", 19, 21) is None
    assert cal.move(a, -7, -3) is True
    assert cal.bookings("atlas") == [(-7, -3, a), (1, 4, b)]
    assert cal.cancel(a) is True
    assert cal.cancel(a) is False
    assert cal.bookings("atlas") == [(1, 4, b)]
    assert cal.is_free("atlas", -7, 1) is True


@guarded
def test_failed_move_changes_nothing(new_calendar):
    cal = new_calendar()
    a = booked(cal, "atlas", 1, 3)
    b = booked(cal, "atlas", 5, 7)
    assert cal.move(a, 6, 9) is False
    assert cal.bookings("atlas") == [(1, 3, a), (5, 7, b)]
    assert cal.is_free("atlas", 1, 3) is False
    assert cal.is_free("atlas", 7, 9) is True
    assert cal.book("atlas", 2, 3) is None
    assert cal.move(a, 3, 5) is True
    assert cal.cancel(a) is True
    assert cal.bookings("atlas") == [(5, 7, b)]


@guarded
def test_rooms_are_separate(new_calendar):
    cal = new_calendar()
    rooms = ["atlas", "Atlas", "atlas ", " atlas", "atlas1", "a", "", "1", "a:1"]
    ids = {}
    for room in rooms:
        assert cal.is_free(room, 9, 11) is True
        ids[room] = booked(cal, room, 9, 11)
    assert len(set(ids.values())) == len(rooms)
    for room in rooms:
        assert cal.bookings(room) == [(9, 11, ids[room])]
    assert cal.move(ids["atlas"], 20, 21) is True
    assert cal.bookings("atlas") == [(20, 21, ids["atlas"])]
    assert cal.is_free("atlas", 9, 11) is True
    for room in rooms[1:]:
        assert cal.bookings(room) == [(9, 11, ids[room])]
        assert cal.is_free(room, 20, 21) is True
    other = booked(cal, "Atlas", 20, 21)
    assert cal.move(ids["atlas"], 9, 11) is True
    assert cal.move(other, 30, 31) is True
    assert cal.cancel(ids["a"]) is True
    assert cal.bookings("a") == []
    assert cal.bookings("atlas") == [(9, 11, ids["atlas"])]
    assert cal.bookings("Atlas") == [(9, 11, ids["Atlas"]), (30, 31, other)]


@guarded
def test_listing_is_ordered_by_start_and_is_a_copy(new_calendar):
    cal = new_calendar()
    starts = [100, 9, -1, 10, -10, 2, 1000, 0, 21, 3]
    ids = {}
    for start in starts:
        ids[start] = booked(cal, "atlas", start, start + 1)
    expected = [(s, s + 1, ids[s]) for s in sorted(starts)]
    listing = cal.bookings("atlas")
    assert listing == expected
    listing.reverse()
    listing.pop()
    listing.append((50, 60, "junk"))
    assert cal.bookings("atlas") == expected
    cal.bookings("atlas").clear()
    assert cal.bookings("atlas") == expected
    assert cal.is_free("atlas", 100, 101) is False
    assert cal.is_free("atlas", 50, 60) is True
    empty = cal.bookings("empty")
    empty.append((1, 2, "junk"))
    assert cal.bookings("empty") == []


@guarded
def test_extreme_times(new_calendar):
    for base in (10 ** 30, -(10 ** 30), 2 ** 53, 2 ** 63, 0, -5):
        cal = new_calendar()
        a = booked(cal, "atlas", base, base + 1)
        b = booked(cal, "atlas", base + 1, base + 2)
        assert cal.book("atlas", base, base + 2) is None
        assert cal.is_free("atlas", base + 2, base + 3) is True
        assert cal.is_free("atlas", base - 1, base) is True
        assert cal.bookings("atlas") == [(base, base + 1, a), (base + 1, base + 2, b)]
        assert cal.move(b, base + 2, base + 3) is True
        assert cal.is_free("atlas", base + 1, base + 2) is True


@guarded
def test_long_bookings(new_calendar):
    cal = new_calendar()
    a = booked(cal, "atlas", -1000000, 1000000)
    assert cal.book("atlas", 0, 1) is None
    assert cal.book("atlas", -2000000, 2000000) is None
    assert cal.is_free("atlas", 999999, 1000000) is False
    assert cal.is_free("atlas", 1000000, 1000001) is True
    assert cal.bookings("atlas") == [(-1000000, 1000000, a)]


@guarded
def test_ids_are_never_reused(new_calendar):
    cal = new_calendar()
    issued = []
    for round_number in range(60):
        a = booked(cal, "atlas", 1, 2)
        b = booked(cal, "borealis", 1, 2)
        assert cal.book("atlas", 1, 2) is None
        c = booked(cal, "atlas", 2, 3)
        issued.extend((a, b, c))
        assert len(set(issued)) == len(issued)
        assert cal.move(a, 0, 1) is True
        order = (c, a, b) if round_number % 2 else (a, b, c)
        for booking_id in order:
            assert cal.cancel(booking_id) is True
    for booking_id in issued:
        assert cal.cancel(booking_id) is False
        assert cal.move(booking_id, 5, 6) is False


@guarded
def test_many_bookings(new_calendar):
    cal = new_calendar()
    model = {}
    order = [(i * 137) % 600 for i in range(600)]
    for slot in order:
        key = booked(cal, "atlas", slot * 2, slot * 2 + 2)
        assert key not in model
        model[key] = ("atlas", slot * 2, slot * 2 + 2)
    assert cal.bookings("atlas") == expected_listing(model, "atlas")
    for key in list(model)[::2]:
        _, start, end = model.pop(key)
        assert cal.cancel(key) is True
        assert cal.is_free("atlas", start, end) is True
    assert cal.bookings("atlas") == expected_listing(model, "atlas")
    for key, (_, start, end) in list(model.items()):
        assert cal.is_free("atlas", start, end) is False
        assert cal.move(key, start + 5000, end + 5000) is True
        model[key] = ("atlas", start + 5000, end + 5000)
    assert cal.bookings("atlas") == expected_listing(model, "atlas")
    assert cal.is_free("atlas", -10, 5000) is True


@guarded
def test_random_operations_match_the_contract(new_calendar):
    rooms = ("a", "b", "A")
    for seed in range(1, 41):
        cal = new_calendar()
        state = seed * 7919

        def pick(limit):
            nonlocal state
            state = (state * 1103515245 + 12345) % 2147483648
            return (state >> 16) % limit

        model = {}
        dead = []
        issued = set()
        for _ in range(150):
            operation = pick(6)
            room = rooms[pick(3)]
            start = pick(30) - 5
            end = start + 1 + pick(7)
            known = list(model) + dead
            if operation in (3, 4) and known:
                if model and pick(4):
                    key = list(model)[pick(len(model))]
                else:
                    key = known[pick(len(known))]
            if operation <= 2:
                free = not any(
                    r == room and overlaps(start, end, s, e) for r, s, e in model.values())
                assert cal.is_free(room, start, end) is free
                result = cal.book(room, start, end)
                if free:
                    assert result is not None and result not in issued
                    issued.add(result)
                    model[result] = (room, start, end)
                else:
                    assert result is None
            elif operation == 3 and known:
                alive = key in model
                assert cal.cancel(key) is alive
                if alive:
                    del model[key]
                    dead.append(key)
            elif operation == 4 and known:
                allowed = key in model and not any(
                    other != key and r == model[key][0] and overlaps(start, end, s, e)
                    for other, (r, s, e) in model.items())
                assert cal.move(key, start, end) is allowed
                if allowed:
                    model[key] = (model[key][0], start, end)
            else:
                free = not any(
                    r == room and overlaps(start, end, s, e) for r, s, e in model.values())
                assert cal.is_free(room, start, end) is free
            for name in rooms:
                assert cal.bookings(name) == expected_listing(model, name)
