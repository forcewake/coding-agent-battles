"""Behavioural tests for the booking calendar contract.

Ids are treated as opaque: they are only compared for equality, stored in
dicts and passed back to the calendar.
"""
import functools


def checked(test):
    """Report an exception the contract does not allow as a failed assertion."""

    @functools.wraps(test)
    def run(new_calendar):
        try:
            test(new_calendar)
        except AssertionError:
            raise
        except Exception as error:
            raise AssertionError("the calendar raised an unexpected exception") from error

    return run


def raises_value_error(call, *args):
    try:
        call(*args)
    except ValueError:
        return True
    return False


INVALID = ((5, 5), (7, 3), (0, 0), (0, -1), (-2, -2), (-1, -5),
           (15, 15), (18, 12), (20, 10), (10, 10), (30, 29), (11, 10))


# ---------------------------------------------------------------- booking

@checked
def test_new_calendar_is_empty(new_calendar):
    cal = new_calendar()
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 10) is True
    assert cal.is_free("atlas", -5, 5) is True
    assert cal.bookings("atlas") == []


@checked
def test_book_records_the_interval(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 9, 10)
    assert first is not None
    assert cal.bookings("atlas") == [(9, 10, first)]
    assert cal.is_free("atlas", 9, 10) is False
    assert cal.is_free("atlas", 8, 9) is True
    assert cal.is_free("atlas", 10, 11) is True
    assert cal.bookings("atlas") == [(9, 10, first)]


@checked
def test_overlapping_requests_are_refused(new_calendar):
    blocked = ((10, 20), (5, 15), (15, 25), (12, 18), (5, 25), (10, 11),
               (19, 20), (9, 11), (19, 21), (10, 25), (5, 20), (-100, 100),
               (0, 11), (19, 1000), (14, 15))
    for start, end in blocked:
        cal = new_calendar()
        held = cal.book("atlas", 10, 20)
        assert held is not None
        assert cal.is_free("atlas", start, end) is False
        assert cal.book("atlas", start, end) is None
        assert cal.bookings("atlas") == [(10, 20, held)]
        assert cal.is_free("atlas", start, end) is False
        assert cal.cancel(held) is True
        assert cal.bookings("atlas") == []


@checked
def test_touching_and_disjoint_requests_are_accepted(new_calendar):
    allowed = ((0, 10), (20, 30), (9, 10), (20, 21), (-5, 10), (20, 1000),
               (-3, -1), (0, 1), (25, 26))
    for start, end in allowed:
        cal = new_calendar()
        held = cal.book("atlas", 10, 20)
        assert cal.is_free("atlas", start, end) is True
        other = cal.book("atlas", start, end)
        assert other is not None
        assert other != held
        expected = [(10, 20, held), (start, end, other)]
        if start < 10:
            expected.reverse()
        assert cal.bookings("atlas") == expected
        assert cal.is_free("atlas", start, end) is False
        assert cal.is_free("atlas", 10, 20) is False


@checked
def test_unit_bookings_pack_tightly(new_calendar):
    cal = new_calendar()
    middle = cal.book("atlas", 5, 6)
    assert middle is not None
    assert cal.book("atlas", 5, 6) is None
    left = cal.book("atlas", 4, 5)
    right = cal.book("atlas", 6, 7)
    assert left is not None
    assert right is not None
    assert cal.book("atlas", 4, 7) is None
    assert cal.book("atlas", 3, 5) is None
    assert cal.book("atlas", 6, 8) is None
    assert cal.is_free("atlas", 3, 4) is True
    assert cal.is_free("atlas", 7, 8) is True
    assert cal.is_free("atlas", 4, 5) is False
    assert cal.is_free("atlas", 6, 7) is False
    assert cal.bookings("atlas") == [(4, 5, left), (5, 6, middle), (6, 7, right)]


@checked
def test_requests_are_checked_against_every_booking(new_calendar):
    cal = new_calendar()
    late = cal.book("atlas", 40, 50)
    early = cal.book("atlas", 0, 10)
    mid = cal.book("atlas", 20, 30)
    assert late is not None and early is not None and mid is not None
    full = [(0, 10, early), (20, 30, mid), (40, 50, late)]
    assert cal.bookings("atlas") == full
    for start, end in ((5, 45), (-5, 55), (9, 21), (25, 26), (29, 41), (0, 50),
                       (10, 21), (19, 30), (3, 4), (45, 60), (-1, 1), (49, 50),
                       (15, 45), (5, 35), (10, 41), (9, 40)):
        assert cal.is_free("atlas", start, end) is False
        assert cal.book("atlas", start, end) is None
        assert cal.bookings("atlas") == full
    for start, end in ((10, 20), (30, 40), (50, 60), (-10, 0), (12, 18), (33, 34)):
        assert cal.is_free("atlas", start, end) is True
    gap = cal.book("atlas", 10, 20)
    assert gap is not None
    assert cal.bookings("atlas") == [(0, 10, early), (10, 20, gap), (20, 30, mid), (40, 50, late)]
    assert cal.is_free("atlas", 30, 40) is True
    assert cal.is_free("atlas", 10, 20) is False


@checked
def test_failed_book_changes_nothing(new_calendar):
    cal = new_calendar()
    held = cal.book("atlas", 10, 20)
    for _ in range(5):
        assert cal.book("atlas", 15, 30) is None
    assert cal.bookings("atlas") == [(10, 20, held)]
    assert cal.is_free("atlas", 20, 30) is True
    later = cal.book("atlas", 20, 30)
    assert later is not None
    assert later != held
    assert cal.bookings("atlas") == [(10, 20, held), (20, 30, later)]


@checked
def test_is_free_does_not_reserve(new_calendar):
    cal = new_calendar()
    for _ in range(3):
        assert cal.is_free("atlas", 1, 5) is True
    assert cal.bookings("atlas") == []
    held = cal.book("atlas", 1, 5)
    assert held is not None
    for _ in range(3):
        assert cal.is_free("atlas", 1, 5) is False
        assert cal.is_free("atlas", 5, 9) is True
    assert cal.bookings("atlas") == [(1, 5, held)]


# ------------------------------------------------------------------ rooms

@checked
def test_rooms_do_not_affect_each_other(new_calendar):
    cal = new_calendar()
    rooms = ("atlas", "Atlas", "atlas ", "atla", "atlas2", "boreal")
    held = {}
    for room in rooms:
        assert cal.is_free(room, 10, 20) is True
        bid = cal.book(room, 10, 20)
        assert bid is not None
        assert bid not in held.values()
        held[room] = bid
    for room in rooms:
        assert cal.bookings(room) == [(10, 20, held[room])]
        assert cal.is_free(room, 10, 20) is False
        assert cal.book(room, 15, 16) is None
    assert cal.bookings("unused") == []
    assert cal.is_free("unused", 10, 20) is True
    assert cal.cancel(held["atlas"]) is True
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 10, 20) is True
    for room in rooms[1:]:
        assert cal.bookings(room) == [(10, 20, held[room])]
        assert cal.is_free(room, 10, 20) is False
    assert cal.cancel(held["boreal"]) is True
    assert cal.bookings("boreal") == []
    assert cal.bookings("atlas2") == [(10, 20, held["atlas2"])]


@checked
def test_calendars_are_independent(new_calendar):
    one = new_calendar()
    two = new_calendar()
    first = one.book("atlas", 1, 5)
    assert first is not None
    assert two.bookings("atlas") == []
    assert two.is_free("atlas", 1, 5) is True
    second = two.book("atlas", 1, 5)
    assert second is not None
    assert one.bookings("atlas") == [(1, 5, first)]
    assert two.bookings("atlas") == [(1, 5, second)]
    assert one.cancel(first) is True
    assert one.bookings("atlas") == []
    assert two.bookings("atlas") == [(1, 5, second)]
    assert two.is_free("atlas", 1, 5) is False
    three = new_calendar()
    assert three.bookings("atlas") == []
    assert three.is_free("atlas", 1, 5) is True


# ----------------------------------------------------------------- cancel

@checked
def test_cancel_frees_the_slot_once(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 10, 20)
    second = cal.book("atlas", 20, 30)
    assert cal.cancel(first) is True
    assert cal.bookings("atlas") == [(20, 30, second)]
    assert cal.is_free("atlas", 10, 20) is True
    assert cal.is_free("atlas", 10, 21) is False
    assert cal.cancel(first) is False
    assert cal.bookings("atlas") == [(20, 30, second)]
    third = cal.book("atlas", 5, 20)
    assert third is not None
    assert third != first and third != second
    assert cal.bookings("atlas") == [(5, 20, third), (20, 30, second)]
    assert cal.cancel(first) is False
    assert cal.bookings("atlas") == [(5, 20, third), (20, 30, second)]
    assert cal.cancel(second) is True
    assert cal.cancel(third) is True
    assert cal.cancel(second) is False
    assert cal.cancel(third) is False
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 100) is True


@checked
def test_stale_id_stays_dead_after_slot_is_rebooked(new_calendar):
    cal = new_calendar()
    old = cal.book("atlas", 1, 2)
    assert cal.cancel(old) is True
    new = cal.book("atlas", 1, 2)
    assert new is not None
    assert new != old
    assert cal.cancel(old) is False
    assert cal.move(old, 5, 6) is False
    assert cal.move(old, 1, 2) is False
    assert cal.bookings("atlas") == [(1, 2, new)]
    assert cal.is_free("atlas", 5, 6) is True
    assert cal.is_free("atlas", 1, 2) is False
    assert cal.cancel(new) is True
    assert cal.cancel(new) is False
    assert cal.bookings("atlas") == []


@checked
def test_id_from_another_calendar_is_not_active_here(new_calendar):
    other = new_calendar()
    foreign = other.book("atlas", 1, 2)
    assert foreign is not None
    cal = new_calendar()
    assert cal.cancel(foreign) is False
    assert cal.move(foreign, 3, 4) is False
    assert raises_value_error(cal.move, foreign, 4, 4)
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 10) is True
    assert other.bookings("atlas") == [(1, 2, foreign)]


@checked
def test_ids_are_never_reused(new_calendar):
    cal = new_calendar()
    seen = []

    def issue(room, start, end):
        bid = cal.book(room, start, end)
        assert bid is not None
        assert bid not in seen
        seen.append(bid)
        return bid

    first = issue("atlas", 0, 1)
    second = issue("atlas", 1, 2)
    third = issue("boreal", 0, 1)
    # cancel the newest booking, then take the very same slot again
    assert cal.cancel(third) is True
    fourth = issue("boreal", 0, 1)
    # cancel the oldest booking while others stay active
    assert cal.cancel(first) is True
    fifth = issue("atlas", 5, 6)
    sixth = issue("atlas", 0, 1)
    # a refused request must not disturb later ids
    assert cal.book("atlas", 0, 2) is None
    seventh = issue("cedar", 0, 1)
    # empty the calendar completely and start again
    for bid in (second, fourth, fifth, sixth, seventh):
        assert cal.cancel(bid) is True
    for room in ("atlas", "boreal", "cedar"):
        assert cal.bookings(room) == []
    for _ in range(12):
        again = issue("atlas", 0, 1)
        assert cal.cancel(again) is True
    for index in range(6):
        issue("atlas", index, index + 1)
        issue("boreal", index, index + 1)
    assert len(set(seen)) == len(seen)
    assert len({bid: True for bid in seen}) == len(seen)
    for bid in (first, second, third, fourth, fifth, sixth, seventh):
        assert cal.cancel(bid) is False
    assert len(cal.bookings("atlas")) == 6
    assert len(cal.bookings("boreal")) == 6


# ------------------------------------------------------------------- move

@checked
def test_move_updates_interval_and_keeps_id(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 10, 20)
    second = cal.book("atlas", 30, 40)
    assert cal.move(first, 50, 60) is True
    assert cal.bookings("atlas") == [(30, 40, second), (50, 60, first)]
    assert cal.is_free("atlas", 10, 20) is True
    assert cal.is_free("atlas", 50, 60) is False
    assert cal.is_free("atlas", 55, 56) is False
    third = cal.book("atlas", 10, 20)
    assert third is not None
    assert third != first and third != second
    assert cal.bookings("atlas") == [(10, 20, third), (30, 40, second), (50, 60, first)]
    assert cal.move(first, 0, 10) is True
    assert cal.bookings("atlas") == [(0, 10, first), (10, 20, third), (30, 40, second)]
    assert cal.is_free("atlas", 50, 60) is True
    assert cal.move(first, 20, 30) is True
    assert cal.bookings("atlas") == [(10, 20, third), (20, 30, first), (30, 40, second)]
    assert cal.is_free("atlas", 0, 10) is True
    assert cal.book("atlas", 25, 26) is None
    assert cal.cancel(first) is True
    assert cal.bookings("atlas") == [(10, 20, third), (30, 40, second)]
    for start, end in ((20, 30), (0, 10), (50, 60)):
        assert cal.is_free("atlas", start, end) is True
    assert cal.cancel(first) is False


@checked
def test_move_never_conflicts_with_itself(new_calendar):
    cal = new_calendar()
    lone = cal.book("atlas", 10, 20)
    for start, end in ((10, 20), (15, 25), (12, 18), (5, 30), (4, 6), (5, 6), (0, 100), (50, 51)):
        assert cal.move(lone, start, end) is True
        assert cal.bookings("atlas") == [(start, end, lone)]
        assert cal.is_free("atlas", start, end) is False

    cal = new_calendar()
    left = cal.book("atlas", 0, 10)
    mine = cal.book("atlas", 10, 20)
    right = cal.book("atlas", 30, 40)
    for start, end in ((10, 20), (12, 18), (10, 30), (15, 30), (11, 29), (10, 11), (29, 30), (10, 20)):
        assert cal.move(mine, start, end) is True
        assert cal.bookings("atlas") == [(0, 10, left), (start, end, mine), (30, 40, right)]
    assert cal.is_free("atlas", 20, 30) is True


@checked
def test_refused_move_changes_nothing(new_calendar):
    cal = new_calendar()
    mine = cal.book("atlas", 10, 20)
    near = cal.book("atlas", 20, 30)
    far = cal.book("atlas", 40, 50)
    original = [(10, 20, mine), (20, 30, near), (40, 50, far)]
    for start, end in ((15, 25), (20, 30), (19, 21), (10, 21), (25, 45), (0, 100),
                       (41, 42), (35, 41), (5, 45), (20, 21), (29, 30), (49, 60),
                       (40, 50), (0, 41), (22, 28)):
        assert cal.move(mine, start, end) is False
        assert cal.bookings("atlas") == original
        assert cal.is_free("atlas", 10, 20) is False
        assert cal.is_free("atlas", 30, 40) is True
    assert cal.is_free("atlas", 0, 10) is True
    assert cal.move(mine, 30, 40) is True
    assert cal.bookings("atlas") == [(20, 30, near), (30, 40, mine), (40, 50, far)]
    assert cal.is_free("atlas", 10, 20) is True
    assert cal.move(far, 10, 21) is False
    assert cal.move(far, 10, 20) is True
    assert cal.bookings("atlas") == [(10, 20, far), (20, 30, near), (30, 40, mine)]


@checked
def test_move_of_inactive_booking_is_refused(new_calendar):
    cal = new_calendar()
    gone = cal.book("atlas", 10, 20)
    assert cal.cancel(gone) is True
    assert cal.move(gone, 10, 20) is False
    assert cal.move(gone, 30, 40) is False
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 10, 20) is True
    assert cal.is_free("atlas", 30, 40) is True
    assert cal.cancel(gone) is False
    fresh = cal.book("atlas", 10, 20)
    assert fresh is not None
    assert fresh != gone
    assert cal.move(gone, 50, 60) is False
    assert cal.move(gone, 12, 18) is False
    assert cal.bookings("atlas") == [(10, 20, fresh)]
    assert cal.is_free("atlas", 50, 60) is True
    assert cal.move(fresh, 50, 60) is True
    assert cal.bookings("atlas") == [(50, 60, fresh)]


@checked
def test_move_stays_in_its_room(new_calendar):
    cal = new_calendar()
    mine = cal.book("atlas", 1, 5)
    other = cal.book("boreal", 10, 20)
    assert cal.move(mine, 10, 20) is True
    assert cal.bookings("atlas") == [(10, 20, mine)]
    assert cal.bookings("boreal") == [(10, 20, other)]
    assert cal.is_free("atlas", 1, 5) is True
    assert cal.is_free("boreal", 1, 5) is True
    assert cal.move(other, 12, 30) is True
    assert cal.bookings("boreal") == [(12, 30, other)]
    assert cal.bookings("atlas") == [(10, 20, mine)]
    assert cal.is_free("boreal", 10, 12) is True
    assert cal.book("atlas", 12, 30) is None
    extra = cal.book("atlas", 20, 30)
    assert extra is not None
    assert cal.move(other, 20, 30) is True
    assert cal.move(extra, 15, 30) is False
    assert cal.bookings("atlas") == [(10, 20, mine), (20, 30, extra)]
    assert cal.bookings("boreal") == [(20, 30, other)]


@checked
def test_move_then_cancel_leaves_nothing_behind(new_calendar):
    cal = new_calendar()
    mine = cal.book("atlas", 10, 20)
    assert cal.move(mine, 30, 40) is True
    assert cal.move(mine, 35, 45) is True
    assert cal.cancel(mine) is True
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 100) is True
    assert cal.move(mine, 10, 20) is False
    whole = cal.book("atlas", 0, 100)
    assert whole is not None
    assert whole != mine
    assert cal.bookings("atlas") == [(0, 100, whole)]


# ------------------------------------------------------------- validation

@checked
def test_book_rejects_empty_and_reversed_intervals(new_calendar):
    empty = new_calendar()
    for start, end in INVALID:
        assert raises_value_error(empty.book, "atlas", start, end)
    assert empty.bookings("atlas") == []
    assert empty.is_free("atlas", -10, 40) is True

    cal = new_calendar()
    held = cal.book("atlas", 10, 20)
    for start, end in INVALID:
        assert raises_value_error(cal.book, "atlas", start, end)
        assert raises_value_error(cal.book, "boreal", start, end)
        assert cal.bookings("atlas") == [(10, 20, held)]
        assert cal.bookings("boreal") == []
    assert cal.is_free("boreal", -10, 40) is True
    assert cal.is_free("atlas", 20, 40) is True
    assert cal.is_free("atlas", -10, 10) is True
    later = cal.book("atlas", 20, 30)
    assert later is not None
    assert later != held
    assert cal.bookings("atlas") == [(10, 20, held), (20, 30, later)]


@checked
def test_is_free_rejects_empty_and_reversed_intervals(new_calendar):
    empty = new_calendar()
    for start, end in INVALID:
        assert raises_value_error(empty.is_free, "atlas", start, end)
    cal = new_calendar()
    held = cal.book("atlas", 10, 20)
    for start, end in INVALID:
        assert raises_value_error(cal.is_free, "atlas", start, end)
        assert raises_value_error(cal.is_free, "boreal", start, end)
    assert cal.bookings("atlas") == [(10, 20, held)]
    assert cal.bookings("boreal") == []
    assert cal.is_free("atlas", 10, 20) is False
    assert cal.is_free("atlas", 20, 21) is True


@checked
def test_move_rejects_empty_and_reversed_intervals_first(new_calendar):
    cal = new_calendar()
    mine = cal.book("atlas", 10, 20)
    other = cal.book("atlas", 20, 30)
    gone = cal.book("atlas", 40, 50)
    assert cal.cancel(gone) is True
    original = [(10, 20, mine), (20, 30, other)]
    for start, end in INVALID + ((25, 25), (28, 22), (45, 45), (50, 40)):
        assert raises_value_error(cal.move, mine, start, end)
        assert cal.bookings("atlas") == original
        assert raises_value_error(cal.move, gone, start, end)
        assert cal.bookings("atlas") == original
    assert cal.is_free("atlas", 40, 50) is True
    assert cal.is_free("atlas", 10, 20) is False
    assert cal.move(gone, 40, 50) is False
    assert cal.move(mine, 10, 20) is True
    assert cal.move(mine, 5, 15) is True
    assert cal.bookings("atlas") == [(5, 15, mine), (20, 30, other)]
    assert cal.cancel(mine) is True
    assert cal.cancel(gone) is False
    assert cal.bookings("atlas") == [(20, 30, other)]


# --------------------------------------------------------------- bookings

@checked
def test_bookings_are_ordered_by_start(new_calendar):
    cal = new_calendar()
    spans = [(100, 110), (9, 10), (-20, -10), (10, 11), (2, 3), (0, 1),
             (-5, 0), (1000, 2000), (11, 100)]
    held = {}
    for start, end in spans:
        bid = cal.book("atlas", start, end)
        assert bid is not None
        assert bid not in held.values()
        held[(start, end)] = bid
    ordered = sorted(spans)
    assert cal.bookings("atlas") == [(s, e, held[(s, e)]) for s, e in ordered]

    assert cal.cancel(held[(10, 11)]) is True
    ordered.remove((10, 11))
    assert cal.bookings("atlas") == [(s, e, held[(s, e)]) for s, e in ordered]

    moved = held[(2, 3)]
    assert cal.move(moved, 500, 600) is True
    ordered.remove((2, 3))
    expected = [(s, e, held[(s, e)]) for s, e in ordered]
    expected.insert(len(expected) - 1, (500, 600, moved))
    assert cal.bookings("atlas") == expected

    assert cal.move(moved, -300, -200) is True
    expected.remove((500, 600, moved))
    expected.insert(0, (-300, -200, moved))
    assert cal.bookings("atlas") == expected
    assert cal.bookings("boreal") == []


@checked
def test_bookings_returns_a_new_list(new_calendar):
    cal = new_calendar()
    first = cal.book("atlas", 1, 2)
    second = cal.book("atlas", 5, 9)
    expected = [(1, 2, first), (5, 9, second)]
    listed = cal.bookings("atlas")
    assert listed == expected
    listed.clear()
    assert cal.bookings("atlas") == expected
    listed = cal.bookings("atlas")
    listed.append((20, 30, first))
    listed.reverse()
    assert cal.bookings("atlas") == expected
    assert cal.is_free("atlas", 20, 30) is True
    assert cal.is_free("atlas", 1, 2) is False
    assert cal.is_free("atlas", 5, 9) is False
    listed = cal.bookings("atlas")
    listed.pop()
    assert cal.bookings("atlas") == expected
    assert cal.book("atlas", 6, 7) is None

    nothing = cal.bookings("boreal")
    assert nothing == []
    nothing.append((1, 2, first))
    assert cal.bookings("boreal") == []
    assert cal.is_free("boreal", 1, 2) is True
    assert cal.bookings("atlas") == expected


@checked
def test_far_apart_times(new_calendar):
    cal = new_calendar()
    base = 10 ** 12
    high = cal.book("atlas", base, base + 5)
    next_high = cal.book("atlas", base + 5, base + 6)
    low = cal.book("atlas", -base - 3, -base)
    zero = cal.book("atlas", -1, 1)
    assert None not in (high, next_high, low, zero)
    assert cal.book("atlas", base + 4, base + 7) is None
    assert cal.book("atlas", -base - 1, -base + 1) is None
    assert cal.book("atlas", 0, 1) is None
    assert cal.is_free("atlas", base + 6, base + 9) is True
    assert cal.is_free("atlas", -base, -base + 2) is True
    assert cal.bookings("atlas") == [
        (-base - 3, -base, low), (-1, 1, zero),
        (base, base + 5, high), (base + 5, base + 6, next_high),
    ]
    assert cal.move(low, base + 6, base + 8) is True
    assert cal.move(zero, base + 7, base + 9) is False
    assert cal.bookings("atlas") == [
        (-1, 1, zero), (base, base + 5, high),
        (base + 5, base + 6, next_high), (base + 6, base + 8, low),
    ]


# ------------------------------------------------- comparison with a model

def make_rand(seed):
    state = [seed]

    def rand(limit):
        state[0] = (state[0] * 6364136223846793005 + 1442695040888963407) % 18446744073709551616
        return (state[0] >> 33) % limit

    return rand


def run_against_model(new_calendar, seed, steps, rooms, times):
    """Drive a calendar with a fixed pseudo-random script and check every answer."""
    rand = make_rand(seed)
    cal = new_calendar()
    active = {}    # booking id -> (room, start, end)
    retired = []   # cancelled ids
    issued = {}    # every id ever returned
    last = len(times) - 1

    def pick_interval():
        kind = rand(12)
        low = rand(len(times))
        if kind == 0:
            return times[low], times[rand(low + 1)]
        span = 1 + rand(3) if kind < 9 else 1 + rand(last)
        if low == last:
            low = last - 1
        return times[low], times[min(low + span, last)]

    def free(room, start, end, skip):
        for bid, (held_room, held_start, held_end) in active.items():
            if held_room == room and start < held_end and held_start < end:
                if not (skip and bid == skip[0]):
                    return False
        return True

    def listing(room):
        rows = [(start, end, bid) for bid, (held_room, start, end) in active.items()
                if held_room == room]
        rows.sort(key=lambda row: row[0])
        return rows

    def verify(room):
        for name in rooms:
            assert cal.bookings(name) == listing(name)
        for low in range(last):
            for high in range(low + 1, last + 1):
                start, end = times[low], times[high]
                assert cal.is_free(room, start, end) is free(room, start, end, ())

    for _ in range(steps):
        action = rand(100)
        room = rooms[rand(len(rooms))]
        start, end = pick_interval()
        if action < 40:
            if start >= end:
                assert raises_value_error(cal.book, room, start, end)
            else:
                expected = free(room, start, end, ())
                bid = cal.book(room, start, end)
                if expected:
                    assert bid is not None
                    assert bid not in issued
                    issued[bid] = True
                    active[bid] = (room, start, end)
                else:
                    assert bid is None
        elif action < 55:
            if active and (not retired or rand(4)):
                keys = list(active)
                bid = keys[rand(len(keys))]
                room = active[bid][0]
                assert cal.cancel(bid) is True
                del active[bid]
                retired.append(bid)
            elif retired:
                assert cal.cancel(retired[rand(len(retired))]) is False
        elif action < 85:
            if active and (not retired or rand(5)):
                keys = list(active)
                bid = keys[rand(len(keys))]
                room = active[bid][0]
                if start >= end:
                    assert raises_value_error(cal.move, bid, start, end)
                else:
                    expected = free(room, start, end, (bid,))
                    assert cal.move(bid, start, end) is expected
                    if expected:
                        active[bid] = (room, start, end)
            elif retired:
                bid = retired[rand(len(retired))]
                if start >= end:
                    assert raises_value_error(cal.move, bid, start, end)
                else:
                    assert cal.move(bid, start, end) is False
        else:
            if start >= end:
                assert raises_value_error(cal.is_free, room, start, end)
            else:
                assert cal.is_free(room, start, end) is free(room, start, end, ())
        verify(room)

    for bid in list(active):
        room = active[bid][0]
        assert cal.cancel(bid) is True
        del active[bid]
        retired.append(bid)
        verify(room)
    for name in rooms:
        assert cal.bookings(name) == []
        assert cal.is_free(name, times[0], times[last]) is True
    for bid in retired:
        assert cal.cancel(bid) is False
        assert cal.move(bid, times[0], times[last]) is False
    for name in rooms:
        assert cal.bookings(name) == []
    assert len(issued) == len(retired)


@checked
def test_model_dense_single_room(new_calendar):
    run_against_model(new_calendar, 11, 350, ("atlas",), list(range(0, 10)))


@checked
def test_model_three_rooms_around_zero(new_calendar):
    run_against_model(new_calendar, 2024, 350, ("atlas", "boreal", "atlas2"), list(range(-4, 9)))


@checked
def test_model_mixed_magnitudes(new_calendar):
    times = [-120, -90, -7, 0, 3, 8, 9, 10, 11, 95, 100, 101, 250]
    run_against_model(new_calendar, 77, 300, ("boreal", "atlas"), times)


@checked
def test_model_second_script(new_calendar):
    run_against_model(new_calendar, 987654321, 350, ("a", "b"), list(range(-3, 8)))
