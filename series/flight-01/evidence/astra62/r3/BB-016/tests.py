"""Exercise the booking contract with an independent interval model."""


def must_raise_value_error(operation, *args):
    try:
        operation(*args)
    except ValueError:
        return
    raise AssertionError("invalid interval accepted")


def exercise(cal):
    rooms = ("atlas", "Atlas", "")
    active = {}
    issued = set()

    def free(room, start, end, skip=None):
        return all(key == skip or other_room != room or end <= left or right <= start
                   for key, (other_room, left, right) in active.items())

    def book(room, start, end):
        available = free(room, start, end)
        key = cal.book(room, start, end)
        if available:
            assert key is not None and key not in issued
            issued.add(key)
            active[key] = (room, start, end)
        else:
            assert key is None
        return key

    def move(key, start, end):
        allowed = key in active and free(active[key][0], start, end, key)
        assert cal.move(key, start, end) is allowed
        if allowed:
            active[key] = (active[key][0], start, end)

    def cancel(key):
        assert cal.cancel(key) is (key in active)
        active.pop(key, None)

    def check():
        for room in rooms:
            expected = sorted((left, right, key)
                              for key, (r, left, right) in active.items() if r == room)
            listing = cal.bookings(room)
            assert listing == expected
            listing.append((0, 1, None))
            assert cal.bookings(room) == expected
            for left in range(-9, 15):
                for right in range(left + 1, 16):
                    assert cal.is_free(room, left, right) is free(room, left, right)

    check()
    a, b, empty = rooms
    middle = book(a, 2, 6)
    later = book(a, 8, 12)
    early = book(a, -5, 2)
    gap = book(a, 6, 8)
    twin = book(b, 2, 6)
    book(empty, 2, 6)
    check()

    for left, right in ((2, 6), (3, 5), (1, 4), (5, 7), (-6, 13), (-5, 12)):
        book(a, left, right)
        check()

    move(middle, 2, 6)
    cancel(gap)
    move(middle, 3, 8)
    check()
    move(middle, 1, 4)
    check()
    move(middle, 5, 9)
    check()
    move(middle, -6, 13)
    check()
    move(middle, 4, 5)
    move(middle, 2, 8)
    check()
    cancel(early)
    move(later, -8, -3)
    check()
    move(middle, -3, 0)
    book(a, 2, 8)
    cancel(twin)
    replacement = book(b, 2, 6)
    cancel(twin)
    move(twin, -2, 1)
    check()

    unknown = 0
    while unknown in issued:
        unknown += 1
    cancel(unknown)
    move(unknown, 20, 21)
    for left, right in ((2, 2), (6, 2), (-10, -11)):
        for operation, target in ((cal.book, a), (cal.is_free, b),
                                  (cal.move, replacement), (cal.move, twin),
                                  (cal.move, unknown)):
            must_raise_value_error(operation, target, left, right)
            check()

    for key in list(active):
        cancel(key)
        check()
    # Cancelling all bookings must not reset the id allocator.
    key = book(a, -(10 ** 20), 10 ** 20)
    book(a, 0, 1)
    move(key, 10 ** 20, 10 ** 20 + 1)
    book(a, 10 ** 20 - 1, 10 ** 20)
    check()


def test_calendar_contract(new_calendar):
    try:
        exercise(new_calendar())
    except AssertionError:
        raise
    except Exception as error:
        raise AssertionError("calendar operation raised an unexpected exception") from error
