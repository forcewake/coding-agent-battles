"""Behavioural tests for the booking calendar contract in task.md."""

from itertools import combinations, permutations


def checked(test):
    """Report an unexpected exception from a build as a failed assertion."""

    def run(new_calendar):
        try:
            test(new_calendar)
        except AssertionError:
            raise
        except Exception:
            raise AssertionError("the calendar raised or returned something unusable")

    return run


def raises_value_error(call, *args):
    try:
        call(*args)
    except ValueError:
        return True
    except Exception:
        return False
    return False


def must_book(cal, room, start, end):
    key = cal.book(room, start, end)
    assert key is not None, "a free interval was refused"
    return key


def overlap(a, b, c, d):
    return a < d and c < b


@checked
def test_empty_calendar(new_calendar):
    cal = new_calendar()
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 1)
    assert cal.bookings("atlas") == []
    key = must_book(cal, "atlas", 0, 1)
    assert cal.bookings("atlas") == [(0, 1, key)]
    assert cal.bookings("birch") == []


@checked
def test_every_small_interval_against_one_booking(new_calendar):
    for start, end in combinations(range(-1, 11), 2):
        clash = overlap(start, end, 3, 7)

        cal = new_calendar()
        first = must_book(cal, "atlas", 3, 7)
        assert bool(cal.is_free("atlas", start, end)) == (not clash)
        assert cal.is_free("birch", start, end)
        assert cal.bookings("atlas") == [(3, 7, first)]
        second = cal.book("atlas", start, end)
        assert (second is None) == clash
        expected = [(3, 7, first)]
        if not clash:
            assert second != first
            expected.append((start, end, second))
            expected.sort(key=lambda row: row[0])
        assert cal.bookings("atlas") == expected

        cal = new_calendar()
        first = must_book(cal, "atlas", 3, 7)
        other = must_book(cal, "atlas", 20, 22)
        assert cal.move(other, start, end) is (not clash)
        assert bool(cal.is_free("atlas", 20, 22)) == (not clash)
        expected = [(3, 7, first), (20, 22, other) if clash else (start, end, other)]
        expected.sort(key=lambda row: row[0])
        assert cal.bookings("atlas") == expected

        # The only booking never conflicts with itself.
        cal = new_calendar()
        only = must_book(cal, "atlas", 3, 7)
        assert cal.move(only, start, end) is True
        assert cal.bookings("atlas") == [(start, end, only)]


@checked
def test_every_small_interval_against_several_bookings(new_calendar):
    slots = [(2, 4), (4, 5), (7, 10)]
    for order in permutations(slots):
        cal = new_calendar()
        keys = {}
        for slot in order:
            keys[slot] = must_book(cal, "atlas", slot[0], slot[1])
        rows = [(s, e, keys[(s, e)]) for s, e in slots]
        assert cal.bookings("atlas") == rows
        for start, end in combinations(range(0, 13), 2):
            clash = any(overlap(start, end, s, e) for s, e in slots)
            assert bool(cal.is_free("atlas", start, end)) == (not clash)
            if clash:
                assert cal.book("atlas", start, end) is None
            else:
                extra = must_book(cal, "atlas", start, end)
                assert cal.cancel(extra) is True
            assert cal.bookings("atlas") == rows
            for slot in slots:
                rest = [other for other in slots if other != slot]
                blocked = any(overlap(start, end, s, e) for s, e in rest)
                assert cal.move(keys[slot], start, end) is (not blocked)
                if not blocked:
                    moved = [(s, e, keys[(s, e)]) for s, e in rest]
                    moved.append((start, end, keys[slot]))
                    moved.sort(key=lambda row: row[0])
                    assert cal.bookings("atlas") == moved
                    assert cal.move(keys[slot], slot[0], slot[1]) is True
                assert cal.bookings("atlas") == rows


@checked
def test_rooms_are_independent(new_calendar):
    cal = new_calendar()
    rooms = ["atlas", "Atlas", "atlas ", " atlas", "atla", "atlas2", "", "0", "\u00e9", "e"]
    keys = [must_book(cal, room, 5, 9) for room in rooms]
    assert len(set(keys)) == len(rooms)
    for room, key in zip(rooms, keys):
        assert cal.bookings(room) == [(5, 9, key)]
        assert not cal.is_free(room, 5, 9)
    # A different string object with equal text is still the same room.
    assert cal.book("".join(["at", "las"]), 6, 7) is None
    assert cal.move(keys[0], 6, 12) is True
    assert cal.bookings(rooms[1]) == [(5, 9, keys[1])]
    assert cal.cancel(keys[1]) is True
    assert cal.bookings(rooms[1]) == []
    assert cal.bookings(rooms[0]) == [(6, 12, keys[0])]
    for room, key in list(zip(rooms, keys))[2:]:
        assert cal.bookings(room) == [(5, 9, key)]


@checked
def test_cancel_only_once_and_frees_the_slot(new_calendar):
    cal = new_calendar()
    left = must_book(cal, "atlas", 0, 5)
    mid = must_book(cal, "atlas", 5, 10)
    right = must_book(cal, "atlas", 10, 15)
    assert cal.cancel(mid) is True
    assert cal.cancel(mid) is False
    assert cal.bookings("atlas") == [(0, 5, left), (10, 15, right)]
    assert cal.is_free("atlas", 5, 10)
    assert not cal.is_free("atlas", 4, 10)
    assert not cal.is_free("atlas", 5, 11)
    again = must_book(cal, "atlas", 5, 10)
    assert again not in (left, mid, right)
    # The stale id must not reach the replacement booking.
    assert cal.cancel(mid) is False
    assert cal.move(mid, 20, 25) is False
    assert cal.bookings("atlas") == [(0, 5, left), (5, 10, again), (10, 15, right)]


@checked
def test_cancelled_booking_cannot_move(new_calendar):
    cal = new_calendar()
    key = must_book(cal, "atlas", 1, 4)
    assert cal.cancel(key) is True
    assert cal.move(key, 1, 4) is False
    assert cal.move(key, 6, 8) is False
    assert cal.bookings("atlas") == []
    assert cal.is_free("atlas", 0, 10)
    assert cal.cancel(key) is False


@checked
def test_unissued_id_is_not_active(new_calendar):
    cal, donor = new_calendar(), new_calendar()
    own = [must_book(cal, "atlas", 1, 4)]
    # Ids are opaque, so borrow one of the right kind from another calendar.
    donated = [must_book(donor, "atlas", n, n + 1) for n in range(5)]
    for key in donated:
        if key in own:
            continue
        assert cal.cancel(key) is False
        assert cal.move(key, 10, 12) is False
        assert raises_value_error(cal.move, key, 12, 10)
    assert cal.bookings("atlas") == [(1, 4, own[0])]


@checked
def test_calendars_do_not_share_state(new_calendar):
    one, two = new_calendar(), new_calendar()
    key = must_book(one, "atlas", 1, 4)
    assert two.bookings("atlas") == []
    assert two.is_free("atlas", 1, 4)
    other = must_book(two, "atlas", 2, 6)
    assert two.cancel(other) is True
    assert one.bookings("atlas") == [(1, 4, key)]


@checked
def test_ids_are_never_reused(new_calendar):
    cal = new_calendar()
    seen = set()

    def fresh(room, start, end):
        key = must_book(cal, room, start, end)
        assert key not in seen, "an id was reused"
        seen.add(key)
        return key

    # Rebooking the same slot, with the calendar emptied each time.
    for _ in range(5):
        assert cal.cancel(fresh("atlas", 1, 2)) is True
    # Cancel the oldest, a middle and the newest booking.
    for victim in range(3):
        keys = [fresh("birch", n, n + 1) for n in range(3)]
        assert cal.cancel(keys[victim]) is True
        fresh("birch", victim, victim + 1)
        fresh("cedar", victim, victim + 1)
        for row in list(cal.bookings("birch")):
            assert cal.cancel(row[2]) is True
    # Rebook a slot which its first owner has moved away from.
    mover = fresh("dune", 1, 2)
    assert cal.move(mover, 5, 6) is True
    fresh("dune", 1, 2)
    # Refused and invalid requests do not disturb the ids either.
    assert cal.book("dune", 1, 2) is None
    assert raises_value_error(cal.book, "dune", 2, 1)
    fresh("dune", 2, 3)


@checked
def test_move_frees_old_and_claims_new_interval(new_calendar):
    cal = new_calendar()
    key = must_book(cal, "atlas", 10, 20)
    assert cal.move(key, 30, 40) is True
    assert cal.is_free("atlas", 10, 20)
    assert not cal.is_free("atlas", 39, 41)
    assert cal.book("atlas", 35, 36) is None
    second = must_book(cal, "atlas", 10, 20)
    assert second != key
    assert cal.bookings("atlas") == [(10, 20, second), (30, 40, key)]
    assert cal.move(key, 0, 10) is True
    assert cal.bookings("atlas") == [(0, 10, key), (10, 20, second)]
    assert cal.cancel(key) is True
    assert cal.is_free("atlas", 0, 10)
    assert cal.is_free("atlas", 30, 40)
    assert cal.bookings("atlas") == [(10, 20, second)]


@checked
def test_move_overlapping_itself_and_a_neighbour(new_calendar):
    for first_mover in (True, False):
        for near, target in (((20, 30), (15, 21)), ((0, 10), (9, 15)), ((20, 30), (5, 40))):
            cal = new_calendar()
            if first_mover:
                mover = must_book(cal, "atlas", 10, 20)
                other = must_book(cal, "atlas", near[0], near[1])
            else:
                other = must_book(cal, "atlas", near[0], near[1])
                mover = must_book(cal, "atlas", 10, 20)
            before = cal.bookings("atlas")
            assert cal.move(mover, target[0], target[1]) is False
            assert cal.bookings("atlas") == before
            assert not cal.is_free("atlas", 10, 20)
            assert cal.move(mover, 12, 18) is True
            assert cal.move(mover, 10, 20) is True
            assert cal.move(mover, 10, 20) is True
            assert cal.bookings("atlas") == before
            assert cal.cancel(other) is True
            assert cal.move(mover, target[0], target[1]) is True
            assert cal.bookings("atlas") == [(target[0], target[1], mover)]


@checked
def test_move_stays_in_its_room(new_calendar):
    cal = new_calendar()
    a = must_book(cal, "atlas", 0, 5)
    b = must_book(cal, "birch", 10, 15)
    c = must_book(cal, "cedar", 0, 5)
    assert cal.move(a, 10, 15) is True
    assert cal.bookings("atlas") == [(10, 15, a)]
    assert cal.bookings("birch") == [(10, 15, b)]
    assert cal.bookings("cedar") == [(0, 5, c)]


@checked
def test_invalid_intervals_raise_and_change_nothing(new_calendar):
    cal = new_calendar()
    key = must_book(cal, "atlas", 3, 8)
    gone = must_book(cal, "atlas", 20, 25)
    assert cal.cancel(gone) is True
    rows = [(3, 8, key)]
    for start, end in ((5, 5), (6, 5), (3, 3), (8, 8), (8, 3), (50, 50), (51, 50),
                       (0, 0), (0, -1), (-4, -4), (-4, -5), (100, 0), (1000, 1000)):
        for room in ("atlas", "birch"):
            assert raises_value_error(cal.book, room, start, end)
            assert raises_value_error(cal.is_free, room, start, end)
        assert raises_value_error(cal.move, key, start, end)
        assert raises_value_error(cal.move, gone, start, end)
        assert cal.bookings("atlas") == rows
        assert cal.bookings("birch") == []
    assert not cal.is_free("atlas", 3, 8)
    assert cal.is_free("atlas", 8, 60)
    assert cal.is_free("birch", -10, 60)
    assert cal.cancel(key) is True


@checked
def test_bookings_returns_an_independent_list(new_calendar):
    cal = new_calendar()
    b = must_book(cal, "atlas", 5, 6)
    a = must_book(cal, "atlas", 1, 2)
    rows = [(1, 2, a), (5, 6, b)]
    old = cal.bookings("atlas")
    c = must_book(cal, "atlas", 3, 4)
    assert old == rows
    assert cal.cancel(c) is True
    assert old == rows
    old.clear()
    assert cal.bookings("atlas") == rows
    cal.bookings("atlas").append((8, 9, a))
    assert cal.bookings("atlas") == rows
    cal.bookings("atlas").reverse()
    assert cal.bookings("atlas") == rows
    assert cal.is_free("atlas", 8, 9)
    assert not cal.is_free("atlas", 1, 2)
    empty = cal.bookings("birch")
    empty.append((1, 2, a))
    assert cal.bookings("birch") == []
    assert cal.is_free("birch", 1, 2)


@checked
def test_order_is_numeric_by_start(new_calendar):
    cal = new_calendar()
    starts = [100, 9, -20, 0, 20, -3, 1000, 10, 2, -100]
    keys = {}
    for start in starts:
        keys[start] = must_book(cal, "atlas", start, start + 1)
    assert cal.bookings("atlas") == [(s, s + 1, keys[s]) for s in sorted(starts)]
    assert cal.move(keys[-100], 5000, 5001) is True
    assert cal.move(keys[1000], -500, -499) is True
    rows = [(s, s + 1, keys[s]) for s in sorted(starts) if s not in (-100, 1000)]
    rows = [(-500, -499, keys[1000])] + rows + [(5000, 5001, keys[-100])]
    assert cal.bookings("atlas") == rows


@checked
def test_large_negative_and_long_intervals(new_calendar):
    for base in (2 ** 60, -(2 ** 60), 10 ** 6, -7):
        cal = new_calendar()
        a = must_book(cal, "atlas", base, base + 1)
        b = must_book(cal, "atlas", base + 1, base + 2)
        assert cal.book("atlas", base, base + 1) is None
        assert cal.is_free("atlas", base - 1, base)
        assert cal.is_free("atlas", base + 2, base + 3)
        assert not cal.is_free("atlas", base + 1, base + 3)
        assert cal.bookings("atlas") == [(base, base + 1, a), (base + 1, base + 2, b)]
    cal = new_calendar()
    long = must_book(cal, "atlas", -5000, 5000)
    for start in (-5000, -1, 0, 1, 2500, 4999):
        assert not cal.is_free("atlas", start, start + 1)
        assert cal.book("atlas", start, start + 1) is None
    after = must_book(cal, "atlas", 5000, 5001)
    assert cal.bookings("atlas") == [(-5000, 5000, long), (5000, 5001, after)]


@checked
def test_many_bookings(new_calendar):
    cal = new_calendar()
    count = 400
    keys = {}
    for n in range(count):
        slot = n * 149 % count
        keys[slot] = must_book(cal, "atlas", slot * 2, slot * 2 + 2)
    assert len(set(keys.values())) == count
    assert cal.bookings("atlas") == [(s * 2, s * 2 + 2, keys[s]) for s in range(count)]
    for slot in range(0, count, 7):
        assert cal.book("atlas", slot * 2 + 1, slot * 2 + 2) is None
    for slot in range(0, count, 2):
        assert cal.cancel(keys[slot]) is True
    left = [(s * 2, s * 2 + 2, keys[s]) for s in range(1, count, 2)]
    assert cal.bookings("atlas") == left
    issued = set(keys.values())
    for slot in range(0, count, 2):
        assert cal.is_free("atlas", slot * 2, slot * 2 + 2)
        key = must_book(cal, "atlas", slot * 2, slot * 2 + 2)
        assert key not in issued
        issued.add(key)


def compare_with_model(cal, seed, steps, low, span, longest):
    """Drive a calendar and a plain dictionary with the same operations."""
    state = seed

    def pick(n):
        nonlocal state
        state = (state * 1103515245 + 12345) % 2 ** 31
        return (state >> 12) % n

    rooms = ["atlas", "birch", "Atlas"]
    active, issued = {}, []

    def clashes(room, start, end, skip=None):
        return any(
            r == room and overlap(start, end, s, e)
            for n, (r, s, e) in active.items() if n != skip
        )

    for _ in range(steps):
        op = pick(12)
        room = rooms[pick(3)]
        start = low + pick(span)
        end = start + 1 + pick(longest)
        if pick(15) == 0:
            end = start - pick(3)
        valid = start < end
        if op < 5:
            if not valid:
                assert raises_value_error(cal.book, room, start, end)
            else:
                key = cal.book(room, start, end)
                assert (key is None) == clashes(room, start, end)
                if key is not None:
                    assert key not in issued, "an id was reused"
                    active[len(issued)] = (room, start, end)
                    issued.append(key)
        elif op < 9 and issued:
            live = list(active)
            n = live[pick(len(live))] if live and pick(5) else pick(len(issued))
            if not valid:
                assert raises_value_error(cal.move, issued[n], start, end)
            else:
                ok = n in active and not clashes(active[n][0], start, end, n)
                assert cal.move(issued[n], start, end) is ok
                if ok:
                    active[n] = (active[n][0], start, end)
        elif op < 11 and issued:
            n = pick(len(issued))
            assert cal.cancel(issued[n]) is (n in active)
            active.pop(n, None)
        elif not valid:
            assert raises_value_error(cal.is_free, room, start, end)
        else:
            assert bool(cal.is_free(room, start, end)) == (not clashes(room, start, end))
        for name in rooms:
            rows = [(s, e, issued[n]) for n, (r, s, e) in active.items() if r == name]
            rows.sort(key=lambda row: row[0])
            assert cal.bookings(name) == rows


@checked
def test_mixed_operations_dense(new_calendar):
    for seed in range(1, 13):
        compare_with_model(new_calendar(), seed * 7919, 250, -4, 24, 6)


@checked
def test_mixed_operations_sparse(new_calendar):
    for seed in range(1, 7):
        compare_with_model(new_calendar(), seed * 104729, 250, -300, 1500, 90)
