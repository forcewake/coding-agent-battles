"""Exercise the calendar through its public API. Only compare returned IDs."""


def checked(scenario, new_calendar):
    try:
        scenario(new_calendar())
    except AssertionError:
        raise
    except Exception as error:
        raise AssertionError("Unexpected calendar exception") from error


def invalid(operation, *args):
    try:
        operation(*args)
    except ValueError:
        return
    raise AssertionError("Expected ValueError")


def boundaries(cal):
    for room in ("atlas", "Atlas", ""):
        assert cal.bookings(room) == []
        assert cal.is_free(room, -10, 10)
    middle = cal.book("atlas", -3, 4)
    assert middle is not None
    for start, end in [(-3, 4), (-2, 1), (-5, 6), (-4, -2), (3, 5),
                       (-3, -2), (3, 4), (-3, 5), (-4, 4)]:
        assert not cal.is_free("atlas", start, end)
        assert cal.book("atlas", start, end) is None
        assert cal.bookings("atlas") == [(-3, 4, middle)]
        assert cal.is_free("Atlas", start, end)
    assert cal.is_free("atlas", 4, 5)
    assert cal.is_free("atlas", -4, -3)
    right = cal.book("atlas", 4, 5)
    left = cal.book("atlas", -4, -3)
    other = cal.book("Atlas", -3, 4)
    keys = {middle, left, right, other}
    assert None not in keys and len(keys) == 4
    assert cal.bookings("atlas") == [(-4, -3, left), (-3, 4, middle), (4, 5, right)]
    assert cal.bookings("Atlas") == [(-3, 4, other)]
    assert cal.cancel(middle) is True
    assert cal.is_free("atlas", -3, 4)
    assert not cal.is_free("Atlas", -3, 4)
    assert not cal.is_free("atlas", -4, 5)


def test_half_open_and_rooms(new_calendar):
    checked(boundaries, new_calendar)


def validation(cal):
    unknown = ("unissued", 0)
    assert cal.cancel(unknown) is False
    assert cal.move(unknown, 1, 2) is False
    for bounds in [(1, 1), (10, -1)]:
        invalid(cal.move, unknown, *bounds)
        invalid(cal.book, "empty", *bounds)
        invalid(cal.is_free, "empty", *bounds)
        assert cal.bookings("empty") == []
    active = cal.book("a", 0, 10)
    gone = cal.book("a", 20, 30)
    assert active is not None and gone is not None and active != gone
    assert cal.cancel(gone) is True
    for bounds in [(5, 5), (9, 2), (20, 20), (30, 20)]:
        for operation, first in [(cal.move, active), (cal.move, gone),
                                 (cal.book, "a"), (cal.is_free, "a")]:
            invalid(operation, first, *bounds)
            assert cal.bookings("a") == [(0, 10, active)]
            assert not cal.is_free("a", 0, 10)
            assert cal.is_free("a", 10, 31)
    assert cal.cancel(active) is True
    assert cal.bookings("a") == []


def test_invalid_intervals_are_atomic_and_checked_first(new_calendar):
    checked(validation, new_calendar)


def snapshots(cal):
    first = cal.book("a", 10, 20)
    assert first is not None
    saved = cal.bookings("a")
    copy = cal.bookings("a")
    assert saved is not copy and saved == copy == [(10, 20, first)]
    copy.clear()
    assert cal.bookings("a") == [(10, 20, first)]
    assert not cal.is_free("a", 10, 20)
    second = cal.book("a", 1, 3)
    assert second is not None and first != second
    assert cal.move(first, -10, 0) is True
    assert cal.bookings("a") == [(-10, 0, first), (1, 3, second)]
    assert cal.cancel(first) is True
    assert saved == [(10, 20, first)]
    assert cal.bookings("a") == [(1, 3, second)]
    blank = cal.bookings("b")
    assert blank == [] and blank is not cal.bookings("b")
    blank.append((1, 3, second))
    assert cal.bookings("b") == []


def test_bookings_are_sorted_independent_lists(new_calendar):
    checked(snapshots, new_calendar)


def lifecycle(cal):
    issued = set()
    active = {}
    rooms = ("a", "b", "c")

    def free(room, start, end, ignore=None):
        return all(key == ignore or room != r or end <= lo or start >= hi
                   for key, (r, lo, hi) in active.items())

    def check():
        for room in rooms:
            expected = sorted((lo, hi, key) for key, (r, lo, hi) in active.items()
                              if room == r)
            assert cal.bookings(room) == expected
            for start in range(-5, 14):
                for end in (start + 1, start + 3, start + 10):
                    assert cal.is_free(room, start, end) == free(room, start, end)

    def book(room, start, end):
        key = cal.book(room, start, end)
        if free(room, start, end):
            assert key is not None and key not in issued
            issued.add(key)
            active[key] = (room, start, end)
        else:
            assert key is None
        check()
        return key

    def move(key, start, end):
        allowed = key in active and free(active[key][0], start, end, key)
        assert cal.move(key, start, end) is allowed
        if allowed:
            active[key] = (active[key][0], start, end)
        check()

    def cancel(key):
        assert cal.cancel(key) is (key in active)
        active.pop(key, None)
        check()

    x = book("a", 4, 7)
    y = book("a", 9, 12)
    z = book("a", 0, 2)
    peer = book("b", 4, 7)
    book("b", 7, 9)
    book("c", 1, 13)
    for bounds in [(4, 7), (3, 6), (5, 8), (2, 9), (4, 5), (7, 9)]:
        move(x, *bounds)
    for bounds in [(1, 4), (8, 10), (9, 12), (10, 11), (-1, 13), (0, 3)]:
        move(x, *bounds)
        book("a", *bounds)
    move(x, -4, 0)
    book("a", 7, 9)
    move(z, 2, 7)
    cancel(x)
    cancel(x)
    move(x, 0, 1)
    replacement = book("a", -4, 0)
    cancel(x)
    move(x, 12, 13)
    cancel(y)
    move(z, 9, 12)
    cancel(peer)
    book("b", 4, 7)
    cancel(replacement)
    for key in list(active):
        cancel(key)
    for _ in range(5):
        key = book("a", 0, 1)
        cancel(key)
        move(key, 1, 2)


def test_moves_conflicts_cancellations_and_id_lifetime(new_calendar):
    checked(lifecycle, new_calendar)
